@echo off
title Golden Hour Plus - Backend Server
cd /d "%~dp0"
echo ==========================================================
echo    Golden Hour+ Backend ^& Real-time Cardiac IoT Server
echo ==========================================================
echo.

set "PYTHONPATH=%~dp0.venv\Lib\site-packages;%~dp0backend;%PYTHONPATH%"
python "%~dp0backend\run_server.py"
pause
