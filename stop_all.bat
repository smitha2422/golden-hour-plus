@echo off
title Golden Hour Plus - Stop All & Free COM3
cd /d "%~dp0"
powershell -ExecutionPolicy Bypass -File "%~dp0stop_server.ps1"
echo.
echo Press any key to exit...
pause > nul

