@echo off
setlocal
title Golden Hour Plus - Full System Launcher
cd /d "%~dp0"

echo =====================================================
echo    GOLDEN HOUR PLUS - FULL SYSTEM LAUNCHER
echo =====================================================
echo.

if not exist "backend\main.py" (
    echo ERROR: backend\main.py was not found.
    pause
    exit /b 1
)

echo [1/3] Freeing port 8000 and COM3 from previous sessions...
powershell -ExecutionPolicy Bypass -File "%~dp0stop_server.ps1"

echo.
echo [2/3] Starting FastAPI backend on 0.0.0.0:8000...
start "Golden Hour Plus - Backend" "%~dp0start_server.bat"

echo Waiting for backend startup...
ping 127.0.0.1 -n 4 > nul

echo.
echo [3/3] Starting IoT Bridge (auto-detect USB serial port -> FastAPI)...
start "Golden Hour Plus - IoT Bridge" "%~dp0start_bridge.bat"

echo.
echo =====================================================
echo Backend (0.0.0.0:8000) and IoT Bridge have been started!
echo.
echo  - Backend health/docs: http://127.0.0.1:8000/docs
echo  - Desktop Live Monitor: Double-click start_dashboard.bat
echo  - Mobile Expo App:      Double-click start_expo.bat
echo.
echo NOTE:
echo Before uploading Arduino code in Arduino IDE, run stop_all.bat
echo or close the IoT Bridge window so the COM port is free.
echo =====================================================
echo.
pause
