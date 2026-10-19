<#
.SYNOPSIS
    JARVIS Development Runner
.DESCRIPTION
    Starts the FastAPI backend (127.0.0.1:8000) and the Vite frontend (127.0.0.1:5173).
#>

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$frontendDir = Join-Path $root "frontend"

if (-not (Test-Path $venvPython)) {
    Write-Error "Virtual environment not found. Please run .\scripts\setup.ps1 first."
    exit 1
}

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "         STARTING JARVIS DEV ENVIRONMENT " -ForegroundColor Cyan
Write-Host "  Backend:  http://127.0.0.1:8000        " -ForegroundColor Cyan
Write-Host "  Frontend: http://127.0.0.1:5173        " -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan

# Start Backend Process
$backendProcess = Start-Process -FilePath $venvPython -ArgumentList "-m uvicorn backend.api.app:app --host 127.0.0.1 --port 8000 --reload" -WorkingDirectory $root -PassThru

# Start Frontend Process
$frontendProcess = Start-Process -FilePath "npm" -ArgumentList "run dev" -WorkingDirectory $frontendDir -PassThru

Write-Host "Backend running with PID $($backendProcess.Id)" -ForegroundColor Green
Write-Host "Frontend running with PID $($frontendProcess.Id)" -ForegroundColor Green
Write-Host "Press Ctrl+C or stop processes to exit." -ForegroundColor Yellow

try {
    # Keep script open and monitor children
    while ($true) {
        Start-Sleep -Seconds 2
        if ($backendProcess.HasExited -or $frontendProcess.HasExited) {
            Write-Warning "One of the services terminated unexpectedly."
            break
        }
    }
} finally {
    Write-Host "Shutting down JARVIS dev processes..." -ForegroundColor Yellow
    if ($backendProcess -and -not $backendProcess.HasExited) {
        Stop-Process -Id $backendProcess.Id -Force -ErrorAction SilentlyContinue
    }
    if ($frontendProcess -and -not $frontendProcess.HasExited) {
        Stop-Process -Id $frontendProcess.Id -Force -ErrorAction SilentlyContinue
    }
    Write-Host "All processes stopped." -ForegroundColor Green
}
