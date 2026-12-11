# Build F.R.I.D.A.Y. into a standalone Windows 11 Desktop Application (FRIDAY.exe)
$ErrorActionPreference = "Stop"

Write-Host "1/3 Building React + SiriWave frontend..." -ForegroundColor White
Set-Location "d:\jarvis\FRIDAY\frontend"
npm run build

Write-Host "2/3 Packaging FRIDAY.exe with PyInstaller..." -ForegroundColor White
Set-Location "d:\jarvis\FRIDAY"
& "d:\jarvis\FRIDAY\backend\venv\Scripts\pyinstaller.exe" friday.spec --noconfirm

Write-Host "3/3 Copying .env configuration next to FRIDAY.exe..." -ForegroundColor White
if (Test-Path "d:\jarvis\FRIDAY\backend\.env") {
    Copy-Item "d:\jarvis\FRIDAY\backend\.env" "d:\jarvis\FRIDAY\dist\FRIDAY\.env" -Force
}

Write-Host "Done! Launch desktop app at: d:\jarvis\FRIDAY\dist\FRIDAY\FRIDAY.exe" -ForegroundColor Green
