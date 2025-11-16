import argparse
import os

from . import PROJECT_ROOT
from .methods import (
    breakdown_permiso_dia,
    completar_fechas,
    export_to_excel,
    extra_metrics,
    hours_theoretical,
    parse_csv,
    resumen_global,
    sanity_expected_teoricas,
)

REPORTS_DIR = PROJECT_ROOT / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

def run():
    parser = argparse.ArgumentParser(description="App de absentismo (CLI)")
    parser.add_argument("--csv", type=str, required=True, help="Ruta al CSV")
    parser.add_argument("--desde", type=str, default=None, help="Fecha inicio (YYYY-MM-DD)")
    parser.add_argument("--hasta", type=str, default=None, help="Fecha fin (YYYY-MM-DD)")
    parser.add_argument("--debug_dia", type=str, default=None, help="Fecha (YYYY-MM-DD) para ver detalle de clasificación")
    parser.add_argument("--sanity", action="store_true", help="Muestra control de horas teóricas esperadas")
    parser.add_argument("--explain_dia", type=str, default=None, help="YYYY-MM-DD: desglose de filas que aportan a permisos (y posibles 'exceso')")
    args = parser.parse_args()

    path = args.csv
    if not os.path.exists(path):
        print(f"No se encuentra el fichero: {path}")
        return

    print(f"Leyendo CSV: {path}")
    df = parse_csv(path)

    # Completar días laborables que falten
    df = completar_fechas(df)

    # Horas teóricas por fila
    df["teoricas"] = df.apply(hours_theoretical, axis=1)

    # Rango (permitimos recorte por CLI)
    fechas_clean = df["fecha"].apply(lambda x: str(x).split(".")[0])
    desde = args.desde or str(fechas_clean.min())
    hasta = args.hasta or str(fechas_clean.max())

    # Resumen + log
    log_file = REPORTS_DIR / f"log_{desde}_{hasta}.txt"
    res = resumen_global(df, (desde, hasta), log_path=str(log_file), debug_dia=args.debug_dia)

    # Resumen diario
    print("\nResumen diario (enfermedad, accidente, bolsa, permisos):\n")
    for fecha in sorted(res["resumen_dias"].keys()):
        v = res["resumen_dias"][fecha]
        print(
            f"{fecha} -> enfermedad={v['enfermedad']}h, "
            f"accidente={v['accidente']}h, "
            f"bolsa={v['bolsa']}h, "
            f"permisos={v['permisos']}h"
        )

    # Totales del rango
    print("\nTotales del rango:\n")
    t = res["totales"]
    print(f"horas_teoricas: {t['horas_teoricas']}")
    print(f"bolsa: {t['bolsa']}")
    print(f"horas_neto: {t['horas_neto']}")
    print(f"enfermedad: {t['enfermedad']}")
    print(f"accidente: {t['accidente']}")
    print(f"permisos: {t['permisos']}")
    print(f"porcentajes: {t['porcentajes']}")

    print(f"\nLog generado en: {log_file}")

    # Sanity check opcional
    if args.sanity:
        chk = sanity_expected_teoricas(df, desde, hasta)
        print("\nSanity check:")
        print(f"- Trabajadores: {chk['trabajadores_total']}")
        print(f"- Días laborables: {chk['dias_laborables']}")
        print(f"- Normales 8h: {chk['normales_8h']}")
        print(f"- Especiales (horas/día): {chk['especiales']}")
        print(f"- Teóricas esperadas: {chk['esperado_teoricas']}")

        personas = df.groupby("dni")["nombre"].first().reset_index()
        print("\n👀 Lista de trabajadores detectados:")
        for _, r in personas.iterrows():
            print(f"- {r['dni']}: {r['nombre']}")

    # Desglose permisos en un día concreto
    if args.explain_dia:
        print(f"\nDesglose permisos en {args.explain_dia}:")
        dbg = breakdown_permiso_dia(df, args.explain_dia)
        if dbg.empty:
            print("  (sin filas de permiso/exceso ese día)")
        else:
            total_perm = dbg["faltante_permiso"].sum()
            for _, r in dbg.iterrows():
                print(f"  {r['dni']} | {r['nombre']} | {r['bucket']} "
                      f"| teo={r['teoricas']} | trab={r['trabajadas(h)']} "
                      f"| +perm={r['faltante_permiso']} | {r['incidencia']}")
            print(f"  ==> TOTAL permisos día: {total_perm}")

    # Métricas adicionales SIEMPRE al final
    print("\nMétricas adicionales:\n")
    extra = extra_metrics(df, res, top_n=5)
    print(f"- Tasa absentismo global: {extra['tasa_global']} %")
    print(f"- Promedio absentismo por trabajador: {extra['promedio_abs_trabajador']} h")
    print("- Desglose por categoría (%):")
    for cat, pct in extra["desglose"].items():
        print(f"   {cat}: {pct} %")
    print(f"- Ranking top 5 trabajadores con más absentismo:")
    for r in extra["ranking_trabajadores"]:
        print(f"   {r['dni']} | {r['nombre']} | {r['faltante']} h")
    print(f"- Distribución por día de la semana:")
    for dia, horas in extra["dist_semana"].items():
        print(f"   {dia}: {horas} h")

        # Exportar a Excel
    out_xlsx = REPORTS_DIR / f"absentismo_{desde}_{hasta}.xlsx"
    export_to_excel(res, extra, str(out_xlsx), dbg if args.explain_dia else None)
    print(f"\n📊 Resultados exportados a Excel: {out_xlsx}")


if __name__ == "__main__":
    run()
