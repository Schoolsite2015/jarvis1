<#
.SYNOPSIS
    JARVIS Test Runner
.DESCRIPTION
    Runs backend unit/integration tests, linter, type-checker, and frontend tests.
#>

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$venvPytest = Join-Path $root ".venv\Scripts\pytest.exe"
$venvRuff = Join-Path $root ".venv\Scripts\ruff.exe"
$venvMypy = Join-Path $root ".venv\Scripts\mypy.exe"
$frontendDir = Join-Path $root "frontend"

$overallSuccess = $true

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "         RUNNING JARVIS TEST SUITE       " -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan

# 1. Backend Ruff Linter
Write-Host "`n[1/5] Checking Python linting with Ruff..." -ForegroundColor Cyan
& $venvRuff check (Join-Path $root "backend")
if ($LASTEXITCODE -ne 0) {
    Write-Error "Ruff lint checks failed."
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Ruff linter passed." -ForegroundColor Green
}

# 2. Backend Mypy Type Checker
Write-Host "`n[2/5] Checking Python types with Mypy..." -ForegroundColor Cyan
& $venvMypy (Join-Path $root "backend")
if ($LASTEXITCODE -ne 0) {
    Write-Error "Mypy type checking failed."
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Mypy type checker passed." -ForegroundColor Green
}

# 3. Backend Pytest Suite
Write-Host "`n[3/5] Running Pytest suite..." -ForegroundColor Cyan
Push-Location $root
& $venvPytest -v
if ($LASTEXITCODE -ne 0) {
    Write-Error "Pytest suite failed."
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Pytest suite passed." -ForegroundColor Green
}
Pop-Location

# 4. Frontend TypeScript Check
Write-Host "`n[4/5] Checking Frontend TypeScript types..." -ForegroundColor Cyan
Push-Location $frontendDir
npm run build
if ($LASTEXITCODE -ne 0) {
    Write-Error "Frontend TypeScript compilation failed."
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Frontend TypeScript build passed." -ForegroundColor Green
}
Pop-Location

# 5. Frontend Vitest Suite
Write-Host "`n[5/5] Running Frontend Vitest suite..." -ForegroundColor Cyan
Push-Location $frontendDir
npm test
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
