@echo off
title Golden Hour Plus - Expo Mobile App (SDK 58)
cd /d "%~dp0app"
echo =====================================================
echo Starting Golden Hour Plus Mobile App (Expo SDK 58)...
echo Connect your phone to the same Wi-Fi network.
echo =====================================================
echo.
npx expo start --lan --clear
pause
