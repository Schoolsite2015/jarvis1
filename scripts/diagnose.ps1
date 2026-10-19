<#
.SYNOPSIS
    JARVIS Environment Diagnostics
.DESCRIPTION
    Inspects hardware, prerequisites, local ports, and environment status with secret redaction.
#>

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "       JARVIS SYSTEM DIAGNOSTICS         " -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan

# 1. Operating System
$os = Get-CimInstance Win32_OperatingSystem
Write-Host "OS:          $($os.Caption) ($($os.OSArchitecture), Build $($os.Version))"

# 2. CPU
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
Write-Host "CPU:         $($cpu.Name) ($($cpu.NumberOfCores) Cores, $($cpu.NumberOfLogicalProcessors) Threads)"

# 3. RAM
$ramSum = (Get-CimInstance Win32_PhysicalMemory | Measure-Object -Property Capacity -Sum).Sum
$ramGB = [math]::Round($ramSum / 1GB, 2)
Write-Host "RAM:         $ramGB GB Total"

# 4. GPU & Inference Reality
$gpus = Get-CimInstance Win32_VideoController
foreach ($gpu in $gpus) {
    $vramMB = [math]::Round($gpu.AdapterRAM / 1MB, 2)
    Write-Host "GPU:         $($gpu.Name) (Driver: $($gpu.DriverVersion), VRAM: $vramMB MB)"
    if ($gpu.Name -match "GT 610|NVS|Intel HD") {
        Write-Host "             -> [Inference Note] Legacy/Low-spec GPU detected. Inference MUST remain CPU-only." -ForegroundColor Yellow
    }
}

# 5. Software Prerequisites
Write-Host "`nSoftware Prerequisites:" -ForegroundColor Cyan

# Python
if (Get-Command py -ErrorAction SilentlyContinue) {
    $pyVer = py -3.11 --version 2>&1
    Write-Host "Python:      $pyVer (via py launcher)"
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $pyVer = python --version 2>&1
    Write-Host "Python:      $pyVer"
} else {
    Write-Host "Python:      NOT FOUND" -ForegroundColor Red
}

# Node & npm
try {
    $nodeVer = node --version
    $npmVer = npm --version
    Write-Host "Node.js:     $nodeVer | npm: $npmVer"
} catch {
    Write-Host "Node.js/npm: NOT FOUND" -ForegroundColor Red
}

# Git
try {
    $gitVer = git --version
    Write-Host "Git:         $gitVer"
} catch {
    Write-Host "Git:         NOT FOUND" -ForegroundColor Red
}

# Ollama
if (Get-Command ollama -ErrorAction SilentlyContinue) {
    $ollamaVer = ollama --version 2>&1 | Out-String
    $ollamaVer = $ollamaVer.Trim()
    Write-Host "Ollama:      Installed ($ollamaVer)"
    try {
        $ollamaStatus = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/version" -TimeoutSec 1 -ErrorAction Stop
        Write-Host "             -> Daemon Status: RUNNING (Version: $($ollamaStatus.version))" -ForegroundColor Green
    } catch {
        Write-Host "             -> Daemon Status: STOPPED (Start with 'ollama serve')" -ForegroundColor Yellow
    }
} else {
    Write-Host "Ollama:      NOT FOUND (winget install Ollama.Ollama)" -ForegroundColor Yellow
}

# 6. Local Port Check
Write-Host "`nPort Status:" -ForegroundColor Cyan
foreach ($port in @(8000, 5173)) {
    $conn = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
    if ($conn) {
        Write-Host "Port ${port}:   IN USE (Process ID: $($conn.OwningProcess))" -ForegroundColor Yellow
    } else {
        Write-Host "Port ${port}:   AVAILABLE" -ForegroundColor Green
    }
}

# 7. Virtualenv Status
Write-Host "`nVirtual Environment:" -ForegroundColor Cyan
$venvPath = Join-Path $PSScriptRoot "..\.venv"
if (Test-Path $venvPath) {
    Write-Host "Virtualenv:  READY at $venvPath" -ForegroundColor Green
} else {
    Write-Host "Virtualenv:  NOT FOUND (Run .\scripts\setup.ps1)" -ForegroundColor Red
}

Write-Host "=========================================" -ForegroundColor Cyan
