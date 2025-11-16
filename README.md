# Ausencias / Absentismo App

Herramienta interna para analizar y controlar el absentismo laboral a partir de los CSV generados desde los partes diarios. Incluye:

- Un **CLI** que normaliza los datos, rellena huecos laborales, clasifica incidencias y genera resúmenes, métricas y ficheros Excel.
- Una **UI** (Tkinter + ttkbootstrap) pensada para visualizaciones rápidas y para empaquetar con PyInstaller.
- Scripts auxiliares y artefactos (reports, notas de empaquetado) organizados en carpetas específicas.

## Estructura de carpetas

```
Ausencias/
├── data/          → CSV/Excel de entrada (no versionar información sensible)
├── docs/          → Documentación interna (p.ej. docs/pasos.md para PyInstaller)
├── reports/       → Salidas generadas por el CLI (logs y Excel)
├── src/
│   └── absentismo_app/
│       ├── cli.py, main.py, methods.py, ui.py
│       └── assets/  → Iconos e imágenes usadas por la UI
├── requirements.txt
└── README.md
```

## Requisitos previos

- Python 3.10+ (se ha desarrollado/testeado con 3.10).
- `pip` para instalar dependencias listadas en `requirements.txt`.
- (Opcional) `virtualenv`/`venv` para aislar el entorno.

## Configuración rápida

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Añadir la carpeta src al PYTHONPATH (imprescindible para ejecutar los módulos)
export PYTHONPATH=$(pwd)/src      # Windows (cmd): set PYTHONPATH=%cd%\src
```

> La UI y el CLI utilizan imports relativos, por lo que es necesario exponer `src/` en `PYTHONPATH` (o instalar el paquete con `pip install -e .` si se añade más adelante un `pyproject`).

## Uso del CLI

```bash
PYTHONPATH=src python -m absentismo_app.cli \
  --csv data/data.csv \
  --desde 2025-06-01 \
  --hasta 2025-06-30 \
  --sanity \
  --explain_dia 2025-06-11
```

Parámetros principales:

- `--csv`: ruta al CSV normalizado (obligatorio).
- `--desde / --hasta`: recorta el rango de fechas procesado (YYYY-MM-DD).
- `--sanity`: calcula horas teóricas esperadas para el rango.
- `--debug_dia`: imprime la clasificación detallada de incidencias en una fecha concreta.
- `--explain_dia`: desglosa las filas que aportan permisos y excesos ese día.

El comando imprime los resúmenes en consola y escribe dos ficheros en `reports/`:

- `log_<desde>_<hasta>.txt`: detalle por persona y día.
- `absentismo_<desde>_<hasta>.xlsx`: libro Excel con resúmenes diarios, totales y métricas adicionales.

## Uso de la UI

```bash
PYTHONPATH=src python -m absentismo_app.ui
```

Desde la interfaz gráfica se puede:

- Cargar un CSV desde el botón de la barra lateral.
- Aplicar filtros de fecha para recalcular resúmenes.
- Visualizar tarjetas, tablas y gráficos rápidos.
- Exportar el resumen visible a Excel.

Para generar un ejecutable standalone con PyInstaller sigue los pasos descritos en `docs/pasos.md`.

## Datos de entrada

Coloca los CSV (o los Excel originales) en la carpeta `data/`. El parser (`methods.parse_csv`) espera:

- Columnas meta: `Nombre completo`, `DNI`, `Empresa`, `Departamento`.
- Columnas por día en formato `YYYY-MM-DD`, con sufijos `.1`, `.2` para incidencias/horas.

El script filtra nombres excluidos (`EXCLUDE_NAME_CONTAINS`), completa días laborables que falten y normaliza incidencias (enfermedad, accidente, permisos, bolsa, etc.).

## Reportes y trazabilidad

- Toda salida se guarda en `reports/`, que ya está versionado para facilitar el seguimiento interno.
- Si necesitas limpiar la carpeta, hazlo tras respaldar los Excel/TXT que quieras conservar.
- Las instrucciones para empaquetar la UI y crear un `.exe` están documentadas en `docs/pasos.md`.

## Próximos pasos sugeridos

- Añadir un `pyproject.toml`/`setup.cfg` para instalar el paquete en editable y simplificar `PYTHONPATH`.
- Automatizar tests simples (por ejemplo, validar que un CSV de muestra genera un informe sin errores).
- Integrar validaciones adicionales en `methods.parse_csv` para detectar columnas inesperadas.
