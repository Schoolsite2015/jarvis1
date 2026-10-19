<#
.SYNOPSIS
    JARVIS Hardware Model Benchmark Tool
.DESCRIPTION
    Benchmarks local Ollama candidate models for TTFT, tokens/sec, RAM use, and quality on this CPU.
.PARAMETER Model
    Optional model name to benchmark. If omitted, benchmarks all installed models.
#>

param (
    [string]$Model = ""
)

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPython)) {
    Write-Error "Virtual environment not found. Please run .\scripts\setup.ps1 first."
    exit 1
}

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "    JARVIS HARDWARE MODEL BENCHMARK      " -ForegroundColor Cyan
Write-Host "    Platform: Intel Core i5-12400F (CPU) " -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan

# Check Ollama status
try {
    $ver = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/version" -TimeoutSec 2 -ErrorAction Stop
    Write-Host "[OK] Ollama running on 127.0.0.1:11434 (v$($ver.version))`n" -ForegroundColor Green
} catch {
    Write-Host "[NOTICE] Ollama daemon is not responding on 127.0.0.1:11434." -ForegroundColor Yellow
    Write-Host "Starting Ollama service..." -ForegroundColor Cyan
    Start-Process "ollama" -ArgumentList "serve" -WindowStyle Hidden
    Start-Sleep -Seconds 3
}

Push-Location $root
if ($Model) {
    & $venvPython -m backend.brain.cli_benchmark $Model
} else {
    & $venvPython -m backend.brain.cli_benchmark
}
Pop-Location
