<#
.SYNOPSIS
    JARVIS Environment Setup Script
.DESCRIPTION
    Installs and verifies all dependencies for backend (Python 3.11+) and frontend (Node/npm).
#>

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "       JARVIS CORE & HUD SETUP           " -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan

# 1. Check Git
try {
    $gitVersion = git --version
    Write-Host "[OK] Git: $gitVersion" -ForegroundColor Green
} catch {
    Write-Error "Git is required but not found in PATH."
    exit 1
}

# 2. Check Python (prefer 3.11)
$pythonCmd = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    $pyCheck = py -3.11 --version 2>&1
    if ($pyCheck -match "Python 3\.11") {
        $pythonCmd = "py -3.11"
        Write-Host "[OK] Python 3.11 found via py launcher ($pyCheck)" -ForegroundColor Green
    }
}

if (-not $pythonCmd) {
    if (Get-Command python -ErrorAction SilentlyContinue) {
        $ver = python --version 2>&1
        Write-Host "[INFO] System python: $ver" -ForegroundColor Yellow
        $pythonCmd = "python"
    } else {
        Write-Error "Python 3.11+ is required. Install via: winget install Python.Python.3.11"
        exit 1
    }
}

# 3. Check Node.js and npm
try {
    $nodeVer = node --version
    $npmVer = npm --version
    Write-Host "[OK] Node.js: $nodeVer | npm: $npmVer" -ForegroundColor Green
} catch {
    Write-Error "Node.js LTS is required. Install via: winget install OpenJS.NodeJS.LTS"
    exit 1
}

# 4. Check Ollama (advisory for Phase 0)
if (Get-Command ollama -ErrorAction SilentlyContinue) {
    Write-Host "[OK] Ollama is installed." -ForegroundColor Green
} else {
    Write-Host "[NOTICE] Ollama not found. Required in Phase 2. Install via: winget install Ollama.Ollama" -ForegroundColor Yellow
}

# 5. Setup Python Virtual Environment
$venvPath = Join-Path $PSScriptRoot "..\.venv"
if (-not (Test-Path $venvPath)) {
    Write-Host "Creating Python virtual environment at .venv..." -ForegroundColor Cyan
    Invoke-Expression "$pythonCmd -m venv `"$venvPath`""
} else {
    Write-Host "[OK] Python virtual environment exists." -ForegroundColor Green
}

$venvPython = Join-Path $venvPath "Scripts\python.exe"

# 6. Install Backend Dependencies
Write-Host "Installing backend dependencies..." -ForegroundColor Cyan
& $venvPython -m pip install --upgrade pip --quiet
& $venvPython -m pip install -r (Join-Path $PSScriptRoot "..\backend\requirements-dev.txt") --quiet
& $venvPython -m pip install types-psutil --quiet
Write-Host "[OK] Backend dependencies installed." -ForegroundColor Green

# 7. Install Frontend Dependencies
$frontendDir = Join-Path $PSScriptRoot "..\frontend"
Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
Push-Location $frontendDir
npm install --silent
Pop-Location
Write-Host "[OK] Frontend dependencies installed." -ForegroundColor Green

# 8. Setup .env file
$envFile = Join-Path $PSScriptRoot "..\.env"
$envExample = Join-Path $PSScriptRoot "..\.env.example"
if (-not (Test-Path $envFile)) {
    Write-Host "Creating .env from .env.example..." -ForegroundColor Cyan
    Copy-Item $envExample $envFile
    Write-Host "[OK] .env created." -ForegroundColor Green
} else {
    Write-Host "[OK] .env exists." -ForegroundColor Green
}

Write-Host "=========================================" -ForegroundColor Green
Write-Host "   JARVIS SETUP COMPLETED SUCCESSFULLY   " -ForegroundColor Green
Write-Host "   Run .\scripts\dev.ps1 to start HUD    " -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Green
