# Launch F.R.I.D.A.Y. AI Desktop Assistant in your interactive Windows 11 desktop session
$ErrorActionPreference = "Stop"

Write-Host "Starting F.R.I.D.A.Y. AI Desktop Assistant..." -ForegroundColor White

# Stop any stale background uvicorn occupying port 8000 so FRIDAY runs on your live desktop
Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | ForEach-Object {
    Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue
}

$BackendJob = Start-Job -ScriptBlock {
    Set-Location "d:\jarvis\FRIDAY\backend"
    & "d:\jarvis\FRIDAY\backend\venv\Scripts\python.exe" -u -m uvicorn app.main:app --host 127.0.0.1 --port 8000
}

Start-Sleep -Seconds 3
Start-Process "http://localhost:5173"

Set-Location "d:\jarvis\FRIDAY\frontend"
try {
    npm run dev -- --port 5173
} finally {
    Stop-Job $BackendJob -ErrorAction SilentlyContinue
    Remove-Job $BackendJob -ErrorAction SilentlyContinue
}
