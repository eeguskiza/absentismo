import pandas as pd
import re, unicodedata
import datetime

# --- Config ---
EXCLUDE_NAME_CONTAINS = ["TOTAL", "(prácticas)", "Belen Herrera", "Jesus Sanchez", "Antonio Manuel Rodriguez"]
SPECIAL_HOURS = {"AITOR RODRIGUEZ OLIDEN": 5}  # jornadas especiales por nombre (horas/día)

# --- Normalización de texto ---
def _strip_accents(s: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')

def normalize_absence(s: str) -> str:
    if not isinstance(s, str):
        return ""
    s = s.strip()
    s = re.sub(r"^\s*ausencias?\s*-\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*-\s*20\d{2}\s*$", "", s, flags=re.IGNORECASE)  # " - 2025"
    s = re.sub(r"\s+", " ", s)
    s = _strip_accents(s).upper()
    return s

# --- Horas trabajadas → redondeo a 30 min ---
def parse_horas(hstr: str) -> float:
    try:
        h, m = str(hstr).split(":")
        minutos = int(h) * 60 + int(m)
    except Exception:
        minutos = 0
    bloques = round(minutos / 30)   # múltiplos de 30'
    return bloques * 0.5            # horas en saltos de 0.5h

# --- Clasificación por bucket (unidad) ---
def map_bucket_unit(text: str) -> str:
    t = normalize_absence(text)

    # enfermedad
    if re.search(r"\b(ENF(\.| )?COMUN|ENFERMEDAD|BAJA.*ENF)\b", t):
        return "enfermedad"

    # accidente
    if re.search(r"\b(ACCIDENTE|AT)\b", t):
        return "accidente"

    # vacaciones o festivo
    if re.search(r"\bVACACIONES?\b", t):
        return "vacaciones"
    if re.search(r"\bFESTIVO\b", t):
        return "vacaciones"

    # exceso / ausencia privada
    if re.search(r"\bAUSENCIA\s+PRIVADA\b", t) or re.search(r"\bEXCESO\s+DE\s+JORNADA\b", t):
        return "exceso"

    # bolsa
    if re.search(r"\bBOLSA\s+DE?\s+HORAS\b", t):
        return "bolsa"
    if re.search(r"\bPERMISO\s+RETRIBUIDO(\s+\d+\s*HORAS)?(\s+ART\s*36.*)?\b", t):
        return "bolsa"

    # si no es nada de lo anterior pero no está vacío -> permiso
    if t and t not in {"", "-"}:
        return "permiso"

    # vacío o guiones -> otros
    return "otros"

def breakdown_permiso_dia(df: pd.DataFrame, date_str: str) -> pd.DataFrame:
    target = pd.to_datetime(date_str).date()
    tmp = df.copy()
    tmp["fecha_clean"] = pd.to_datetime(tmp["fecha"].apply(lambda x: str(x).split(".")[0]), errors="coerce")
    tmp = tmp[tmp["fecha_clean"].dt.date == target].copy()

    rows = []
    for _, r in tmp.iterrows():
        bucket = choose_bucket(r.get("inc1",""), r.get("inc2",""))
        if bucket not in {"permiso", "exceso"}:
            continue
        teo = r.get("teoricas")
        if pd.isna(teo):
            teo = hours_theoretical(r)
        trab = parse_horas(r.get("trabajadas", "0:00"))
        inc_raw = f"{r.get('inc1','')} {r.get('inc2','')}"
        rows.append({
            "dni": r.get("dni",""),
            "nombre": r.get("nombre",""),
            "bucket": bucket,
            "teoricas": teo,
            "trabajadas(h)": trab,
            "faltante_permiso": max(teo - trab, 0) if bucket == "permiso" else 0,
            "incidencia": normalize_absence(inc_raw),
        })

    if not rows:
        return pd.DataFrame(columns=[
            "dni","nombre","bucket","teoricas","trabajadas(h)","faltante_permiso","incidencia"
        ])

    return pd.DataFrame(rows).sort_values(["bucket","nombre"]).reset_index(drop=True)



# prioridad entre dos posibles incidencias del mismo día
_BUCKET_PRIORITY = ["enfermedad", "accidente", "exceso", "bolsa", "permiso", "vacaciones", "otros"]


def choose_bucket(inc1: str, inc2: str) -> str:
    b1 = map_bucket_unit(inc1 or "")
    b2 = map_bucket_unit(inc2 or "")
    # elige el de mayor prioridad según la lista
    for b in _BUCKET_PRIORITY:
        if b1 == b or b2 == b:
            return b
    return "otros"

# --- Parser robusto de CSV ---
def parse_csv(path: str) -> pd.DataFrame:
    """
    Normaliza el CSV a formato largo con columnas:
    ['dni','nombre','empresa','departamento','fecha','inc1','inc2','trabajadas']
    Maneja pares y tríos por día agrupando por el nombre base de la fecha (YYYY-MM-DD).
    """
    df = pd.read_csv(path)
    df.columns = [str(c).strip() for c in df.columns]

    # Excluir filas por nombre
    mask = pd.Series(True, index=df.index)
    for bad in EXCLUDE_NAME_CONTAINS:
        mask &= ~df["Nombre completo"].str.contains(bad, case=False, na=False, regex=False)
    df = df.loc[mask]

    meta_cols = ["Nombre completo", "DNI", "Empresa", "Departamento", "Rol"]

    # columnas candidatas de días (aceptamos formato yyyy-mm-dd con posible sufijo .1, .2, ...)
    def is_date_col(c):
        base = str(c).split(".")[0]
        return re.match(r"^\d{4}-\d{2}-\d{2}$", base) is not None

    day_cols = [c for c in df.columns if c not in meta_cols and is_date_col(c)]

    # agrupar por base de fecha preservando orden
    from collections import OrderedDict, defaultdict
    grouped_cols = OrderedDict()
    for c in day_cols:
        base = c.split(".")[0]
        grouped_cols.setdefault(base, []).append(c)

    records = []
    for _, row in df.iterrows():
        base_meta = {
            "dni": row["DNI"],
            "nombre": row["Nombre completo"],
            "empresa": row["Empresa"],
            "departamento": row["Departamento"],
        }
        for base_date, cols in grouped_cols.items():
            vals = [row[c] for c in cols if pd.notna(row[c])]
            incs = []
            horas = None
            for v in vals:
                s = str(v).strip()
                # detectar horas tipo H:MM
                if re.match(r"^\d{1,2}:\d{2}$", s):
                    horas = s
                else:
                    if s and s != "-":
                        incs.append(s)
            inc1 = incs[0] if len(incs) >= 1 else "-"
            inc2 = incs[1] if len(incs) >= 2 else ""
            if horas is None:
                horas = "0:00"

            records.append({
                **base_meta,
                "fecha": base_date,
                "inc1": inc1,
                "inc2": inc2,
                "trabajadas": horas
            })

    tidy = pd.DataFrame(records)
    return tidy

# --- Completar huecos de días laborables ---
def completar_fechas(df: pd.DataFrame) -> pd.DataFrame:
    df["fecha_clean"] = pd.to_datetime(df["fecha"].apply(lambda x: str(x).split(".")[0]), errors="coerce")
    desde = df["fecha_clean"].min().date()
    hasta = df["fecha_clean"].max().date()
    todas = pd.date_range(start=desde, end=hasta, freq="D")

    nuevos = []
    for dni, g in df.groupby("dni"):
        nombre = g["nombre"].iloc[0]; empresa = g["empresa"].iloc[0]; depto = g["departamento"].iloc[0]
        existentes = set(g["fecha_clean"].dt.date)
        for f in todas:
            if f.weekday() < 5 and f.date() not in existentes:
                nuevos.append({
                    "dni": dni, "nombre": nombre, "empresa": empresa, "departamento": depto,
                    "fecha": f.strftime("%Y-%m-%d"), "inc1": "-", "inc2": "", "trabajadas": "0:00"
                })
    if nuevos:
        df = pd.concat([df, pd.DataFrame(nuevos)], ignore_index=True)

    return df.sort_values(["dni", "fecha_clean"]).reset_index(drop=True)

# --- Horas teóricas por fila ---
def hours_theoretical(row: pd.Series) -> int:
    """
    Horas teóricas por día:
    - L-V: 8h por defecto (o SPECIAL_HOURS por persona).
    - Vacaciones: cuentan como día normal (8h o especial).
    - Sábados/Domingos: 0h.
    """
    # Parse fecha (puede venir con sufijo .1)
    fecha_raw = str(row["fecha"]).split(".")[0]
    try:
        fecha = datetime.datetime.strptime(fecha_raw, "%Y-%m-%d").date()
    except Exception:
        return 0

    # Fines de semana -> 0
    if fecha.weekday() >= 5:
        return 0

    # Jornada especial por persona
    nombre = str(row["nombre"]).upper()
    for special_name, special_hours in SPECIAL_HOURS.items():
        if special_name.upper() in nombre:
            return special_hours

    # Por defecto 8h (incluye vacaciones y bolsa como "normal")
    return 8


# --- Resumen por día + totales ---
def resumen_global(df: pd.DataFrame, rango: tuple[str, str], log_path: str = None, debug_dia: str = None) -> dict:
    desde, hasta = rango
    df["fecha_clean"] = pd.to_datetime(df["fecha"].apply(lambda x: str(x).split(".")[0]), errors="coerce")

    # ❌ Eliminar sábados y domingos directamente
    df = df[df["fecha_clean"].dt.weekday < 5]

    dfr = df[(df["fecha_clean"] >= pd.to_datetime(desde)) & (df["fecha_clean"] <= pd.to_datetime(hasta))].copy()


    resumen_dias = {}
    for fecha, grupo in dfr.groupby("fecha_clean"):
        enf = acc = bolsa = permisos = 0.0

        for _, r in grupo.iterrows():
            bucket = choose_bucket(r.get("inc1",""), r.get("inc2",""))
            teo = float(r.get("teoricas", 0))
            trab = parse_horas(r.get("trabajadas", "0:00"))

            if bucket == "enfermedad":
                enf += teo                        # computa como teórica completa
            elif bucket == "accidente":
                acc += teo
            elif bucket == "bolsa":
                bolsa -= max(teo - trab, 0)      # resta el faltante
            elif bucket == "permiso":
                permisos += max(teo - trab, 0)   # suma el faltante
            # vacaciones/otros no suman

            if debug_dia and str(fecha.date()) == debug_dia:
                raw = f"{r.get('inc1','')} {r.get('inc2','')}"
                print("DBG", fecha.date(), normalize_absence(raw), "->", bucket,
                      "| teo:", teo, "| trab:", trab)

        resumen_dias[str(fecha.date())] = {
            "enfermedad": round(enf, 2),
            "accidente": round(acc, 2),
            "bolsa": round(bolsa, 2),
            "permisos": round(permisos, 2),
        }

    enfermedad = sum(v["enfermedad"] for v in resumen_dias.values())
    accidente  = sum(v["accidente"]  for v in resumen_dias.values())
    bolsa_tot  = sum(v["bolsa"]      for v in resumen_dias.values())
    permisos_t = sum(v["permisos"]   for v in resumen_dias.values())
    horas_teoricas = float(dfr["teoricas"].sum())
    teoricas_neto  = horas_teoricas + bolsa_tot  # bolsa ya es negativa

    totales = {
        "horas_teoricas": round(horas_teoricas, 2),
        "bolsa": round(bolsa_tot, 2),
        "horas_neto": round(teoricas_neto, 2),
        "enfermedad": round(enfermedad, 2),
        "accidente": round(accidente, 2),
        "permisos": round(permisos_t, 2),
        "porcentajes": {
            "enfermedad_pct": round((enfermedad/teoricas_neto*100), 2) if teoricas_neto else 0.0,
            "accidente_pct":  round((accidente /teoricas_neto*100), 2) if teoricas_neto else 0.0,
            "permisos_pct":   round((permisos_t/teoricas_neto*100), 2) if teoricas_neto else 0.0,
        }
    }

    # Log opcional por trabajador
    if log_path:
        with open(log_path, "w", encoding="utf-8") as f:
            for dni, g in dfr.groupby("dni"):
                total_teo = float(g["teoricas"].sum())
                f.write(f"\nTrabajador {dni}\n")
                for _, r2 in g.sort_values("fecha_clean").iterrows():
                    raw = f"{r2.get('inc1','')} {r2.get('inc2','')}"
                    f.write(
                        f"  {r2['fecha_clean'].date()} -> "
                        f"teoricas={r2['teoricas']}h, "
                        f"trabajadas={r2['trabajadas']} | "
                        f"{normalize_absence(raw)}\n"
                    )
                f.write(f"  TOTAL TEORICAS: {total_teo}h\n")


    return {"desde": desde, "hasta": hasta, "resumen_dias": resumen_dias, "totales": totales}


def sanity_expected_teoricas(df: pd.DataFrame, desde: str, hasta: str) -> dict:
    # número de días laborables en el rango
    dias = pd.date_range(start=desde, end=hasta, freq="B")  # Business days (L-V)
    n_laborables = len(dias)

    # personas únicas por DNI
    personas = df.groupby("dni")["nombre"].first().reset_index()

    normales = 0
    especiales = []  # horas/día
    for _, r in personas.iterrows():
        nombre = str(r["nombre"]).upper()
        horas = 8
        for special_name, h in SPECIAL_HOURS.items():
            if special_name.upper() in nombre:
                horas = h
                break
        if horas == 8:
            normales += 1
        else:
            especiales.append(horas)

    total = normales * 8 * n_laborables + sum(h * n_laborables for h in especiales)

    return {
        "trabajadores_total": len(personas),
        "dias_laborables": n_laborables,
        "normales_8h": normales,
        "especiales": especiales,
        "esperado_teoricas": float(total),
    }

def extra_metrics(df: pd.DataFrame, resumen: dict, top_n: int = 5) -> dict:
    """
    Calcula métricas adicionales de absentismo para RRHH.
    """

    # --- recrear efectivas si no existe ---
    if "efectivas" not in df.columns:
        def worked_effective_inline(row):
            bucket = choose_bucket(row.get("inc1",""), row.get("inc2",""))
            teo = row.get("teoricas", 0)
            trab = parse_horas(row.get("trabajadas", "0:00"))

            if bucket in ["enfermedad", "accidente"]:
                return teo
            if bucket in ["vacaciones", "exceso"]:
                return 0
            return trab  # normal/permiso/otros → lo trabajado real

        df = df.copy()
        df["efectivas"] = df.apply(worked_effective_inline, axis=1)

    # Calcular faltante
    df["faltante"] = df["teoricas"] - df["efectivas"]

    horas_teoricas = resumen["totales"]["horas_teoricas"]
    enfermedad = resumen["totales"]["enfermedad"]
    accidente  = resumen["totales"]["accidente"]
    permisos   = resumen["totales"]["permisos"]
    bolsa      = abs(resumen["totales"]["bolsa"])  # magnitud de bolsa

    total_absentismo = enfermedad + accidente + permisos + bolsa

    # 1. Tasa absentismo global
    tasa_global = (total_absentismo / horas_teoricas * 100) if horas_teoricas > 0 else 0.0

    # 2. Desglose por categoría
    desglose = {
        "enfermedad_pct": round(enfermedad / horas_teoricas * 100, 2) if horas_teoricas else 0,
        "accidente_pct":  round(accidente  / horas_teoricas * 100, 2) if horas_teoricas else 0,
        "permisos_pct":   round(permisos   / horas_teoricas * 100, 2) if horas_teoricas else 0,
        "bolsa_pct":      round(bolsa      / horas_teoricas * 100, 2) if horas_teoricas else 0,
    }

    # 3. Ranking top-N de absentismo por trabajador
    ranking_abs = (
        df.groupby(["dni", "nombre"])["faltante"]
        .sum()
        .reset_index()
        .sort_values("faltante", ascending=False)
        .head(top_n)
        .to_dict(orient="records")
    )

    # 4. Distribución semanal (solo L-V)
    dias_orden = ["Monday","Tuesday","Wednesday","Thursday","Friday"]
    df["weekday"] = df["fecha_clean"].dt.day_name()
    dist_semana = (
        df.groupby("weekday")["faltante"].sum()
        .reindex(dias_orden)
        .fillna(0)
        .to_dict()
    )

    # 5. Promedio absentismo por trabajador
    trabajadores = df["dni"].nunique()
    promedio_abs = total_absentismo / trabajadores if trabajadores > 0 else 0.0

    return {
        "tasa_global": round(tasa_global, 2),
        "desglose": desglose,
        "ranking_trabajadores": ranking_abs,
        "dist_semana": dist_semana,
        "promedio_abs_trabajador": round(promedio_abs, 2),
    }

def export_to_excel(resumen: dict, extra: dict, out_path: str, dbg_permisos: pd.DataFrame = None):
    """
    Exporta los resultados a un Excel con varias hojas:
    - Resumen diario
    - Totales del rango
    - Métricas adicionales
    - Detalle permisos (si existe)
    """
    with pd.ExcelWriter(out_path, engine="xlsxwriter") as writer:
        # Resumen diario
        pd.DataFrame.from_dict(resumen["resumen_dias"], orient="index").to_excel(writer, sheet_name="Resumen diario")

        # Totales
        pd.DataFrame([resumen["totales"]]).to_excel(writer, sheet_name="Totales", index=False)

        # Métricas adicionales
        df_extra = pd.DataFrame([
            {"Métrica": "Tasa absentismo global", "Valor": f"{extra['tasa_global']} %"},
            {"Métrica": "Promedio absentismo por trabajador", "Valor": f"{extra['promedio_abs_trabajador']} h"},
        ])
        df_extra.to_excel(writer, sheet_name="Métricas adicionales", index=False)

        # Desglose categorías %
        pd.DataFrame([extra["desglose"]]).to_excel(writer, sheet_name="Desglose categorías", index=False)

        # Ranking trabajadores
        pd.DataFrame(extra["ranking_trabajadores"]).to_excel(writer, sheet_name="Ranking trabajadores", index=False)

        # Distribución semanal
        pd.DataFrame(list(extra["dist_semana"].items()), columns=["Día", "Horas absentismo"]).to_excel(
            writer, sheet_name="Distribución semanal", index=False
        )

        # Detalle permisos (si se pasó)
        if dbg_permisos is not None and not dbg_permisos.empty:
            dbg_permisos.to_excel(writer, sheet_name="Detalle permisos", index=False)

    return out_path



