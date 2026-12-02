@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================================================
echo  Sistema de Gestion de Incapacidades y Licencias con IA (UTP)
echo ============================================================================

python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] No se encontro Python instalado. Instala Python 3.11+ desde https://www.python.org/
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creando entorno virtual .venv...
    python -m venv .venv
    echo [2/3] Instalando dependencias de requirements.txt...
    .venv\Scripts\pip.exe install -r requirements.txt
) else (
    echo [OK] Entorno virtual .venv detectado.
)

if not exist "ml_models\modelo_rechazo_eps.pkl" (
    echo [3/3] Entrenando modelo de IA...
    .venv\Scripts\python.exe ml_models\train_model.py
)

echo.
echo Iniciando aplicacion web en: http://127.0.0.1:8080
echo (Presiona Ctrl+C en esta ventana para detener el servidor)
echo.
start "" http://127.0.0.1:8080
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8080 --reload
pause
