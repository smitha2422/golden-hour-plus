@echo off
title Golden Hour Plus - Cardiac Pulse Dashboard (API Mode)
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    set "PYEXE=%~dp0.venv\Scripts\python.exe"
) else (
    set "PYEXE=python"
)
echo Connecting to Golden Hour+ live backend...
"%PYEXE%" "%~dp0pulse_dashboard.py" --api
pause

