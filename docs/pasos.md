# Pasos para empacar la UI (opcional)

```bash
# 1. (opcional) crear entorno virtual
python -m venv .venv
source .venv/bin/activate      # Linux/Mac
# .venv\Scripts\activate       # Windows

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Exponer el paquete
export PYTHONPATH=$(pwd)/src        # en Windows: set PYTHONPATH=%cd%\src

# 4. Generar el ejecutable con PyInstaller
pyinstaller --onefile --noconsole \
  --icon src/absentismo_app/assets/icono.ico \
  src/absentismo_app/ui.py
```
