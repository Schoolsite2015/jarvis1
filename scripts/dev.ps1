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
# Security rule: Never write session tokens into OneDrive or cloud-synced folders.
# If repo is on OneDrive, keep token strictly in memory / process environment.
if ($root -match "OneDrive") {
    Write-Host "[SECURITY] Repo is inside OneDrive path; session token maintained strictly in process environment." -ForegroundColor DarkGray
} else {
    # If outside OneDrive, ensure no plain-text token files are written unless explicitly configured
}

# Helper to test local TCP port connectivity quickly without DNS/ping overhead
function Test-PortOpen([string]$ip, [int]$port) {
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient
        $tcp.ReceiveTimeout = 500
        $tcp.SendTimeout = 500
        $ar = $tcp.BeginConnect($ip, $port, $null, $null)
        $wh = $ar.AsyncWaitHandle
        try {
            if (-not $wh.WaitOne(500, $false)) {
                $tcp.Close()
                return $false
            }
            $tcp.EndConnect($ar)
            $tcp.Close()
            return $true
        } finally {
            $wh.Close()
        }
    } catch {
        return $false
    }
}

# Auto-detect or start local Ollama daemon
$ollamaStartedByScript = $false
$ollamaProcess = $null
$ollamaUp = Test-PortOpen "127.0.0.1" 11434

if (-not $ollamaUp) {
    $ollamaExe = (Get-Command "ollama.exe" -ErrorAction SilentlyContinue).Source
    if (-not $ollamaExe -and (Test-Path "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe")) {
        $ollamaExe = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
    }
    if ($ollamaExe) {
        Write-Host "Starting local Ollama daemon (ollama serve)..." -ForegroundColor Yellow
        $ollamaProcess = Start-Process -FilePath $ollamaExe -ArgumentList "serve" -PassThru -WindowStyle Hidden
        $ollamaStartedByScript = $true
        for ($i = 0; $i -lt 10; $i++) {
            Start-Sleep -Milliseconds 500
            if (Test-PortOpen "127.0.0.1" 11434) {
                $ollamaUp = $true
                break
            }
        }
    }
}

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "         STARTING JARVIS DEV ENVIRONMENT " -ForegroundColor Cyan
Write-Host "  Backend:   http://127.0.0.1:8000       " -ForegroundColor Cyan
Write-Host "  Frontend:  http://127.0.0.1:5173       " -ForegroundColor Cyan
if ($ollamaUp) {
    Write-Host "  Brain:     http://127.0.0.1:11434 [Active]" -ForegroundColor Green
} else {
    Write-Host "  Brain:     Ollama Offline (run 'ollama serve')" -ForegroundColor Yellow
}
Write-Host "  Auth:      Per-install token active    " -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Cyan

# Pre-flight: Detect whether ports 8000 or 5173 are already in use without killing anything
$busyPorts = @()
foreach ($p in @(8000, 5173)) {
    $conns = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue
    if ($conns) {
        foreach ($conn in $conns) {
            $procId = $conn.OwningProcess
            if ($procId -gt 4) {
                $pInfo = Get-Process -Id $procId -ErrorAction SilentlyContinue
                $cmdLine = (Get-CimInstance Win32_Process -Filter "ProcessId = $procId" -ErrorAction SilentlyContinue).CommandLine
                Write-Host "`n[PORT CONFLICT] Port $p is currently occupied by process PID $procId ($($pInfo.ProcessName))" -ForegroundColor Red
                if ($cmdLine) {
                    Write-Host "  Command Line: $cmdLine" -ForegroundColor Yellow
                }
                Write-Host "  To stop this process manually, execute: Stop-Process -Id $procId -Force`n" -ForegroundColor Cyan
                $busyPorts += $p
            }
        }
    }
}
if ($busyPorts.Count -gt 0) {
    Write-Error "Cannot start JARVIS dev services: required port(s) are already occupied. Terminate the conflicting process(es) above and re-run dev.ps1."
    exit 1
}

# Start Backend Process
$backendProcess = Start-Process -FilePath $venvPython -ArgumentList "-m uvicorn backend.api.app:app --host 127.0.0.1 --port 8000 --reload" -WorkingDirectory $root -PassThru

# Start Frontend Process via cmd.exe to ensure proper lifecycle monitoring and process-tree termination
$frontendProcess = Start-Process -FilePath "cmd.exe" -ArgumentList "/c npm run dev" -WorkingDirectory $frontendDir -PassThru

Write-Host "Backend running with PID $($backendProcess.Id)" -ForegroundColor Green
Write-Host "Frontend running with PID $($frontendProcess.Id)" -ForegroundColor Green
Write-Host "Press Ctrl+C or stop processes to exit." -ForegroundColor Yellow

try {
    while ($true) {
        Start-Sleep -Seconds 2
        if ($backendProcess.HasExited) {
            Write-Warning "Backend service (PID $($backendProcess.Id)) terminated unexpectedly (exit code: $($backendProcess.ExitCode))."
            break
        }
        if ($frontendProcess.HasExited) {
            Write-Warning "Frontend service (PID $($frontendProcess.Id)) terminated unexpectedly (exit code: $($frontendProcess.ExitCode))."
            break
        }
    }
} finally {
    Write-Host "Shutting down JARVIS dev processes..." -ForegroundColor Yellow
    if ($backendProcess -and -not $backendProcess.HasExited) {
        taskkill /F /T /PID $backendProcess.Id 2>$null | Out-Null
        Stop-Process -Id $backendProcess.Id -Force -ErrorAction SilentlyContinue
    }
    if ($frontendProcess -and -not $frontendProcess.HasExited) {
        taskkill /F /T /PID $frontendProcess.Id 2>$null | Out-Null
        Stop-Process -Id $frontendProcess.Id -Force -ErrorAction SilentlyContinue
    }
    if ($ollamaStartedByScript -and $ollamaProcess -and -not $ollamaProcess.HasExited) {
        taskkill /F /T /PID $ollamaProcess.Id 2>$null | Out-Null
        Stop-Process -Id $ollamaProcess.Id -Force -ErrorAction SilentlyContinue
    }
    Write-Host "All processes stopped." -ForegroundColor Green
    Pop-Location
}
