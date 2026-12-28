@echo off
title Golden Hour Plus - IoT Serial Bridge
cd /d "%~dp0"
echo ==========================================================
echo    Golden Hour+ IoT Cardiac Serial Bridge (COM3 / Auto)
echo ==========================================================
echo.

set "PYTHONPATH=%~dp0backend;%PYTHONPATH%"
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0backend\iot_bridge.py" --port auto
) else (
    set "PYTHONPATH=%~dp0.venv\Lib\site-packages;%PYTHONPATH%"
    python "%~dp0backend\iot_bridge.py" --port auto
)
pause

