@echo off
title Free COM3 - Golden Hour Plus
cd /d "%~dp0"
powershell -ExecutionPolicy Bypass -File "%~dp0stop_server.ps1"
echo.
echo Press any key to exit...
pause > nul

