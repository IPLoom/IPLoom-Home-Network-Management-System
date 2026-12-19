# Local development launcher for IPLoom (Backend + UI)
# Usage: .\dev.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path $root "backend"
$uiDir = Join-Path $root "ui"

$env:APP_ENV = "development"

Write-Host "Starting IPLoom Backend (http://localhost:8000) and UI (http://localhost:5173)..." -ForegroundColor Cyan

$backend = Start-Process -FilePath "python" `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "app" `
    -WorkingDirectory $backendDir -PassThru -NoNewWindow

try {
    Push-Location $uiDir
    npm.cmd run dev
} finally {
    Pop-Location
    if ($backend -and -not $backend.HasExited) {
        Write-Host "Stopping backend..." -ForegroundColor Yellow
        Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
    }
}
