@echo off
cd /d "%~dp0"
python -m rem %*
if errorlevel 1 pause
