# start_all.ps1 - Launch Golden Hour Plus Backend & IoT Bridge from PowerShell
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "   GOLDEN HOUR PLUS - FULL SYSTEM LAUNCHER (PowerShell)" -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host ""

$rootDir = $PSScriptRoot
Set-Location $rootDir

# 1. Clean previous sessions
Write-Host "[1/3] Freeing port 8000 and COM3 from previous sessions..." -ForegroundColor Yellow
& powershell -ExecutionPolicy Bypass -File (Join-Path $rootDir "stop_server.ps1")

# 2. Start Backend
Write-Host ""
Write-Host "[2/3] Starting FastAPI backend on 0.0.0.0:8000..." -ForegroundColor Green
$serverBat = Join-Path $rootDir "start_server.bat"
Start-Process -FilePath $serverBat -WorkingDirectory $rootDir

Write-Host "Waiting for backend startup..." -ForegroundColor Gray
Start-Sleep -Seconds 3

# 3. Start IoT Bridge
Write-Host ""
Write-Host "[3/3] Starting IoT Bridge (auto-detect USB serial port -> FastAPI)..." -ForegroundColor Green
$bridgeBat = Join-Path $rootDir "start_bridge.bat"
Start-Process -FilePath $bridgeBat -WorkingDirectory $rootDir

Write-Host ""
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "Backend (0.0.0.0:8000) and IoT Bridge are running!" -ForegroundColor Green
Write-Host ""
Write-Host "  - Backend health/docs: http://127.0.0.1:8000/docs" -ForegroundColor White
Write-Host "  - Mobile Expo App:      .\start_expo.ps1  or  .\start_expo.bat" -ForegroundColor White
Write-Host "  - Desktop Live Monitor: .\start_dashboard.bat" -ForegroundColor White
Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host ""
