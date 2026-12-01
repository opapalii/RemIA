@echo off
setlocal
set "REMIA_SETUP=%~dp0windows\instalador.py"
py -3 -B -c "import tkinter; import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 (
    py -3 -B "%REMIA_SETUP%" %*
    exit /b
)
python3.15 -B -c "import tkinter; import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 (
    python3.15 -B "%REMIA_SETUP%" %*
    exit /b
)
python -B -c "import tkinter; import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if not errorlevel 1 (
    python -B "%REMIA_SETUP%" %*
    exit /b
)
echo RemIA requiere Python 3.10 o posterior con Tkinter.
exit /b 1
