@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0.venv\live2d_web\PySide6\QtWebEngineQuick.pyd" (
    set "PYTHONPATH=%~dp0.venv\live2d_web;%PYTHONPATH%"
)
py -3.15 -c "import sys" >nul 2>&1
if errorlevel 1 (
    python3.15 -m rem.grafica
) else (
    py -3.15 -m rem.grafica
)
if errorlevel 1 pause
