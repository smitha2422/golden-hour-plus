@echo off
title Golden Hour Plus - Upload to Arduino Uno (COM3)
cd /d "%~dp0"
echo ==========================================================
echo    Golden Hour+ 1-Click Arduino Flasher (COM3)
echo ==========================================================
echo.

echo [1/2] Freeing COM3 from previous serial sessions...
powershell -ExecutionPolicy Bypass -File "%~dp0stop_server.ps1"

echo.
echo [2/2] Flashing calibrated cardiac firmware to Arduino Uno on COM3...
if not exist "%~dp0arduino\build\pulse_plotter.ino.hex" (
    echo ERROR: Compiled hex file not found in arduino\build!
    pause
    exit /b 1
)

"C:\Program Files (x86)\Arduino\hardware\tools\avr\bin\avrdude.exe" -C "C:\Program Files (x86)\Arduino\hardware\tools\avr\etc\avrdude.conf" -v -p atmega328p -c arduino -P COM3 -b 115200 -D "-Uflash:w:%~dp0arduino\build\pulse_plotter.ino.hex:i"

if %ERRORLEVEL% equ 0 (
    echo.
    echo ==========================================================
    echo   SUCCESS: Calibrated code uploaded to Arduino board!
    echo ==========================================================
    echo.
    echo You can now double-click start_all.bat to start monitoring.
    echo.
) else (
    echo.
    echo [ERROR] Upload failed. Ensure:
    echo   1. The Arduino USB cable is plugged firmly into your PC.
    echo   2. Arduino IDE Serial Monitor / Plotter is closed.
    echo   3. Unplug USB, wait 3 seconds, replug, and try again.
    echo.
)
pause

