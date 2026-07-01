@echo off
setlocal
cd /d "%~dp0"

set "BUNDLED_PYTHON=C:\Users\usero\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist "%BUNDLED_PYTHON%" (
    set "PYTHON_EXE=%BUNDLED_PYTHON%"
) else (
    set "PYTHON_EXE=python"
)

"%PYTHON_EXE%" app.py --host 127.0.0.1 --port 8000 --open
pause
