<#
.SYNOPSIS
    JARVIS Complete Verification Test Suite Runner
.DESCRIPTION
    Verifies Python version (strictly 3.11.x), package manifests, detect-secrets gate,
    Ruff linter, Mypy type-checker, Pytest test suite, and Frontend TypeScript/Vitest suites.
#>

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$venvPytest = Join-Path $root ".venv\Scripts\pytest.exe"
$venvRuff = Join-Path $root ".venv\Scripts\ruff.exe"
$venvMypy = Join-Path $root ".venv\Scripts\mypy.exe"
$venvDetectSecrets = Join-Path $root ".venv\Scripts\detect-secrets.exe"
$frontendDir = Join-Path $root "frontend"

$overallSuccess = $true

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "         RUNNING JARVIS TEST SUITE       " -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan

# 0. Python Environment & Version Verification Gate
if (!(Test-Path $venvPython)) {
    Write-Error "Virtual environment Python not found at: $venvPython"
    exit 1
}

$pyVersion = & $venvPython -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')"
Write-Host "Interpreter Path : $venvPython" -ForegroundColor Gray
Write-Host "Python Version   : $pyVersion" -ForegroundColor Gray

if ($pyVersion -notlike "3.11.*") {
    Write-Error "FATAL: Python 3.11.x is strictly required by project baseline. Detected: $pyVersion"
    exit 1
}

Write-Host "`nInstalled Package Manifest:" -ForegroundColor Gray
& $venvPython -m pip list | Select-String -Pattern "pytest|fastapi|uvicorn|pydantic|httpx|pywinauto|playwright|detect-secrets|ruff|mypy"

# 1. Detect-Secrets Baseline Gate
Write-Host "`n[1/6] Running detect-secrets security gate..." -ForegroundColor Cyan
& $venvDetectSecrets scan --baseline (Join-Path $root ".secrets.baseline")
if ($LASTEXITCODE -ne 0) {
    Write-Error "Secrets scan failed or uncommitted secrets detected."
    $overallSuccess = $false
} else {
    Write-Host "[PASS] detect-secrets baseline clean." -ForegroundColor Green
}

# 2. Backend Ruff Linter
Write-Host "`n[2/6] Checking Python linting with Ruff..." -ForegroundColor Cyan
& $venvRuff check (Join-Path $root "backend")
if ($LASTEXITCODE -ne 0) {
    Write-Error "Ruff lint checks failed."
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Ruff linter passed." -ForegroundColor Green
}

# 3. Backend Mypy Type Checker
Write-Host "`n[3/6] Checking Python types with Mypy..." -ForegroundColor Cyan
& $venvMypy (Join-Path $root "backend")
if ($LASTEXITCODE -ne 0) {
    Write-Error "Mypy type checking failed."
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Mypy type checker passed." -ForegroundColor Green
}

# 4. Backend Pytest Suite
Write-Host "`n[4/6] Running Pytest suite..." -ForegroundColor Cyan
Push-Location $root
& $venvPytest -v backend\tests
if ($LASTEXITCODE -ne 0) {
    Write-Error "Pytest suite failed."
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Pytest suite passed." -ForegroundColor Green
}
Pop-Location

# 5. Frontend TypeScript Check
Write-Host "`n[5/6] Checking Frontend TypeScript types & production build..." -ForegroundColor Cyan
Push-Location $frontendDir
npm run build
if ($LASTEXITCODE -ne 0) {
    Write-Error "Frontend TypeScript compilation failed."
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Frontend TypeScript build passed." -ForegroundColor Green
}
Pop-Location

# 6. Frontend Vitest Suite
Write-Host "`n[6/6] Running Frontend Vitest suite..." -ForegroundColor Cyan
Push-Location $frontendDir
npm test -- --run
if ($LASTEXITCODE -ne 0) {
    Write-Error "Frontend Vitest tests failed."
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Frontend Vitest suite passed." -ForegroundColor Green
}
Pop-Location

Write-Host "`n=========================================" -ForegroundColor Cyan
if ($overallSuccess) {
    Write-Host "  ALL JARVIS TEST SUITES PASSED CLEANLY   " -ForegroundColor Green
    Write-Host "=========================================" -ForegroundColor Cyan
    exit 0
} else {
    Write-Host "  SOME TEST SUITES FAILED - SEE ABOVE     " -ForegroundColor Red
    Write-Host "=========================================" -ForegroundColor Cyan
    exit 1
}
