@echo off
cd /d "%~dp0"
py -3.15 -m rem %*
if errorlevel 1 pause
