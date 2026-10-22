<#
.SYNOPSIS
    JARVIS Development Runner
.DESCRIPTION
    Starts the FastAPI backend (127.0.0.1:8000) and the Vite frontend (127.0.0.1:5173)
    with authenticated per-install session token injection.
#>

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$frontendDir = Join-Path $root "frontend"

# Ensure Python can resolve backend package regardless of invocation directory
Push-Location $root
$env:PYTHONPATH = $root

if (-not (Test-Path $venvPython)) {
    Pop-Location
    Write-Error "Virtual environment not found. Please run .\scripts\setup.ps1 first."
    exit 1
}

# Resolve or generate per-install session token outside repo
$token = (& $venvPython -c "from backend.security.auth import get_or_create_session_token; print(get_or_create_session_token())").Trim()
if (-not $token -or $token.Length -lt 32) {
    Write-Error "Failed to generate or retrieve valid session token."
    exit 1
}

$env:JARVIS_SESSION_TOKEN = $token
$env:VITE_JARVIS_SESSION_TOKEN = $token

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "         STARTING JARVIS DEV ENVIRONMENT " -ForegroundColor Cyan
Write-Host "  Backend:   http://127.0.0.1:8000       " -ForegroundColor Cyan
Write-Host "  Frontend:  http://127.0.0.1:5173       " -ForegroundColor Cyan
Write-Host "  Auth:      Per-install token active    " -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Cyan

# Start Backend Process with token environment
$backendProcess = Start-Process -FilePath $venvPython -ArgumentList "-m uvicorn backend.api.app:app --host 127.0.0.1 --port 8000 --reload" -WorkingDirectory $root -PassThru -Environment @{ "JARVIS_SESSION_TOKEN" = $token }

# Start Frontend Process with Vite token environment
$frontendProcess = Start-Process -FilePath "npm" -ArgumentList "run dev" -WorkingDirectory $frontendDir -PassThru -Environment @{ "VITE_JARVIS_SESSION_TOKEN" = $token }

Write-Host "Backend running with PID $($backendProcess.Id)" -ForegroundColor Green
Write-Host "Frontend running with PID $($frontendProcess.Id)" -ForegroundColor Green
Write-Host "Press Ctrl+C or stop processes to exit." -ForegroundColor Yellow

try {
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
    Pop-Location
}
