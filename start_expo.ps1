# start_expo.ps1 - Launch Expo for Golden Hour Plus (SDK 58)
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host " Starting Golden Hour Plus Mobile App (Expo SDK 58)..." -ForegroundColor Cyan
Write-Host " Connect your phone to the same Wi-Fi network." -ForegroundColor Yellow
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host ""

Set-Location (Join-Path $PSScriptRoot "app")
npx expo start --lan --clear

