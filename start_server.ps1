# start_server.ps1 - Cleanly starts Golden Hour+ Uvicorn server with COM3 Serial Monitor
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   Golden Hour+ Backend & Real-time Cardiac IoT Server    " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Clean up port 8000 if occupied
$conns = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue
if ($conns) {
    foreach ($c in $conns) {
        if ($c.OwningProcess -gt 0) {
            Write-Host "Freeing occupied port 8000 (PID: $($c.OwningProcess))..." -ForegroundColor Yellow
            Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
        }
    }
}

# 2. Activate virtualenv
$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    $venvPython = "python"
}

Write-Host "Starting Uvicorn server on http://0.0.0.0:8000..." -ForegroundColor Green
Write-Host "NOTE: If you ever need to upload Arduino sketch in Arduino IDE," -ForegroundColor Yellow
Write-Host "press Ctrl+C here first to release COM3, upload in Arduino IDE, then restart!" -ForegroundColor Yellow
Write-Host ""

& $venvPython -m uvicorn main:app --app-dir (Join-Path $PSScriptRoot "backend") --host 0.0.0.0 --port 8000
