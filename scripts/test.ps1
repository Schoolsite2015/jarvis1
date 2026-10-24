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
$backendConfig = Join-Path $root "backend\pyproject.toml"
$frontendDir = Join-Path $root "frontend"

$overallSuccess = $true

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "         RUNNING JARVIS TEST SUITE       " -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "Single Config Path : $backendConfig" -ForegroundColor Gray
Write-Host "Ruff Config File   : $backendConfig" -ForegroundColor Gray
Write-Host "Mypy Config File   : $backendConfig" -ForegroundColor Gray
Write-Host "Pytest Config File : $backendConfig" -ForegroundColor Gray

# 0. Python Environment & Version Verification Gate
if (!(Test-Path $venvPython)) {
    Write-Host "[FAIL] Virtual environment Python not found at: $venvPython" -ForegroundColor Red
    exit 1
}

$pyVersion = & $venvPython -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')"
Write-Host "Interpreter Path : $venvPython" -ForegroundColor Gray
Write-Host "Python Version   : $pyVersion" -ForegroundColor Gray

if ($pyVersion -notlike "3.11.*") {
    Write-Host "[FAIL] FATAL: Python 3.11.x is strictly required by project baseline. Detected: $pyVersion" -ForegroundColor Red
    exit 1
}

Write-Host "`nInstalled Package Manifest:" -ForegroundColor Gray
& $venvPython -m pip list | Select-String -Pattern "pytest|fastapi|uvicorn|pydantic|httpx|pywinauto|playwright|detect-secrets|ruff|mypy"

# 1. Detect-Secrets Baseline Gate
Write-Host "`n[1/7] Running detect-secrets security gate..." -ForegroundColor Cyan
Push-Location $root
& $venvDetectSecrets scan --baseline .secrets.baseline
$secExit = $LASTEXITCODE
Pop-Location
if ($secExit -ne 0) {
    Write-Host "[FAIL] Secrets scan failed or uncommitted secrets detected." -ForegroundColor Red
    $overallSuccess = $false
} else {
    Write-Host "[PASS] detect-secrets baseline clean." -ForegroundColor Green
}

# 2. Backend Ruff Linter
Write-Host "`n[2/7] Checking Python linting with Ruff..." -ForegroundColor Cyan
Write-Host "Executing: $venvRuff check backend --config $backendConfig" -ForegroundColor Gray
& $venvRuff check (Join-Path $root "backend") --config $backendConfig
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] Ruff lint checks failed." -ForegroundColor Red
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Ruff linter passed." -ForegroundColor Green
}

# 3. Backend Mypy Type Checker
Write-Host "`n[3/7] Checking Python types with Mypy..." -ForegroundColor Cyan
Write-Host "Executing: $venvMypy backend --config-file $backendConfig" -ForegroundColor Gray
& $venvMypy (Join-Path $root "backend") --config-file $backendConfig
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] Mypy type checking failed." -ForegroundColor Red
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Mypy type checker passed." -ForegroundColor Green
}

# 4. Backend Pytest Suite
Write-Host "`n[4/7] Running Pytest suite..." -ForegroundColor Cyan
Write-Host "Executing: $venvPytest -v -c $backendConfig backend\tests" -ForegroundColor Gray
Push-Location $root
& $venvPytest -v -c $backendConfig backend\tests
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] Pytest suite failed." -ForegroundColor Red
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Pytest suite passed." -ForegroundColor Green
}
Pop-Location

# 5. Frontend TypeScript Check
Write-Host "`n[5/7] Checking Frontend TypeScript types & production build..." -ForegroundColor Cyan
Push-Location $frontendDir
npm run build --silent
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] Frontend TypeScript compilation failed." -ForegroundColor Red
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Frontend TypeScript build passed." -ForegroundColor Green
}
Pop-Location

# 6. Frontend Vitest Suite
Write-Host "`n[6/7] Running Frontend Vitest suite..." -ForegroundColor Cyan
Push-Location $frontendDir
$vitestBin = Join-Path $frontendDir "node_modules\.bin\vitest.cmd"
$viteConfig = Join-Path $frontendDir "vite.config.ts"
if (Test-Path $vitestBin) {
    & $vitestBin run --config $viteConfig
} else {
    npm test -- --run --config $viteConfig
}
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] Frontend Vitest tests failed." -ForegroundColor Red
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Frontend Vitest suite passed." -ForegroundColor Green
}
Pop-Location

# 7. Robotics Unittest Suite
Write-Host "`n[7/8] Running Isolated Robotics Python test suite..." -ForegroundColor Cyan
$roboticsPython = "C:\Users\pc\JARVIS\robotics\.venv\Scripts\python.exe"
if (!(Test-Path $roboticsPython)) {
    $roboticsPython = $venvPython
}
Push-Location $root
$env:PYTHONPATH = $root
& $roboticsPython -m unittest discover -s "robotics\tests" -v
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] Robotics unittest suite failed." -ForegroundColor Red
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Robotics unittest suite passed." -ForegroundColor Green
}
Pop-Location

# 8. Real User Path Robotics Studio Smoke Test
Write-Host "`n[8/8] Running Real User Path Robotics Studio Smoke Test..." -ForegroundColor Cyan
Push-Location $root
& $venvPython scripts\reproduce_real_user_path.py
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] Real user path smoke test failed." -ForegroundColor Red
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Real user path smoke test passed." -ForegroundColor Green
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
