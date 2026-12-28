# stop_server.ps1 - Free port 8000 and COM3 cleanly
Write-Host "=========================================================" -ForegroundColor Cyan
Write-Host "   Golden Hour+ System Stopper & COM3 Port Releaser       " -ForegroundColor Cyan
Write-Host "=========================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Kill process on Port 8000 via Get-NetTCPConnection
try {
    $connections = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue
    if ($connections) {
        foreach ($conn in $connections) {
            $procId = $conn.OwningProcess
            if ($procId -gt 0) {
                Write-Host "Terminating process on port 8000 (PID: $procId)..." -ForegroundColor Yellow
                Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
                taskkill /F /T /PID $procId 2>$null
            }
        }
    }
} catch {}

# Secondary netstat sweep for port 8000
try {
    $netstatOut = netstat -ano -p tcp | Select-String ":8000\s"
    foreach ($line in $netstatOut) {
        $parts = ($line.ToString().Trim() -split '\s+')
        if ($parts.Count -ge 5) {
            $pidToKill = $parts[-1]
            if ($pidToKill -as [int] -and [int]$pidToKill -gt 0) {
                Write-Host "Force-terminating port 8000 listener (PID: $pidToKill)..." -ForegroundColor Yellow
                taskkill /F /T /PID $pidToKill 2>$null
            }
        }
    }
} catch {}

# 2. Terminate IoT Bridge / Python processes by command line
try {
    Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.CommandLine -match "iot_bridge|pulse_dashboard|test_raw_sensor|uvicorn|run_server") {
            Write-Host "Terminating Python script (PID: $($_.ProcessId))..." -ForegroundColor Yellow
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
            taskkill /F /T /PID $_.ProcessId 2>$null
        }
    }
} catch {}

# Fallback: Close old server/bridge windows (excluding the launcher itself)
try {
    Get-Process | Where-Object { 
        $_.Id -ne $PID -and 
        $_.MainWindowTitle -match "Backend Server|IoT Serial Bridge|Cardiac Pulse Dashboard" -and 
        $_.MainWindowTitle -notmatch "Launcher" 
    } | ForEach-Object {
        Write-Host "Closing window: $($_.MainWindowTitle) (PID: $($_.Id))..." -ForegroundColor Yellow
        Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
    }
} catch {}

# 3. Terminate any orphan avrdude or arduino_debug
$orphans = Get-Process avrdude, arduino_debug -ErrorAction SilentlyContinue
if ($orphans) {
    Write-Host "Terminating hung Arduino upload processes (avrdude)..." -ForegroundColor Yellow
    $orphans | Stop-Process -Force -ErrorAction SilentlyContinue
}

Start-Sleep -Seconds 1

# 4. Verify COM3 Status
Write-Host ""
Write-Host "Verifying COM3 status..." -ForegroundColor Cyan
try {
    $port = New-Object System.IO.Ports.SerialPort "COM3", 115200
    $port.Open()
    $port.Close()
    $port.Dispose()
    [System.GC]::Collect()
    [System.GC]::WaitForPendingFinalizers()
    Write-Host "=========================================================" -ForegroundColor Green
    Write-Host "  SUCCESS: COM3 is verified FREE and ready for upload!" -ForegroundColor Green
    Write-Host "=========================================================" -ForegroundColor Green
} catch {
    Write-Host "=========================================================" -ForegroundColor Yellow
    Write-Host "  NOTICE: COM3 is currently in use or not connected." -ForegroundColor Yellow
    Write-Host "=========================================================" -ForegroundColor Yellow
    Write-Host "Checks:" -ForegroundColor Yellow
    Write-Host "  1. Close Arduino Serial Monitor / Serial Plotter inside the IDE." -ForegroundColor White
    Write-Host "  2. Look for any open CMD window running python and close it." -ForegroundColor White
    Write-Host "  3. If still busy, unplug the Arduino USB cable, wait 5s, and replug." -ForegroundColor White
}
Write-Host ""
