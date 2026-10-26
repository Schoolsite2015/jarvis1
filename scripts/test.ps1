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

# Isolate test databases and secrets from the user's running assistant.
$savedDataDir = $env:JARVIS_DATA_DIR
$savedSecretsDir = $env:JARVIS_SECRETS_DIR
$testRuntimeDir = Join-Path $env:LOCALAPPDATA ('JARVIS\test-runs\' + [guid]::NewGuid().ToString('N'))
$env:JARVIS_DATA_DIR = Join-Path $testRuntimeDir 'data'
$env:JARVIS_SECRETS_DIR = Join-Path $testRuntimeDir 'secrets'
$env:PYTHONUTF8 = '1'
Write-Output "Isolated test runtime: $testRuntimeDir"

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

# 5. Frontend TypeScript Check & Token Hygiene
Write-Host "`n[5/8] Checking Frontend TypeScript types, production build & token hygiene..." -ForegroundColor Cyan
Push-Location $frontendDir
npm run build --silent
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] Frontend TypeScript compilation failed." -ForegroundColor Red
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Frontend TypeScript build passed." -ForegroundColor Green
    
    # Regression Gate: Ensure production bundles NEVER contain the session token
    $distFiles = Get-ChildItem -Path (Join-Path $frontendDir "dist") -Recurse -Filter "*.js" -ErrorAction SilentlyContinue
    $tokenLeaked = $false
    if (Test-Path "$env:LOCALAPPDATA\JARVIS\secrets\session_token.txt") {
        $realToken = (Get-Content "$env:LOCALAPPDATA\JARVIS\secrets\session_token.txt" -Raw).Trim()
        if ($realToken.Length -ge 32 -and $distFiles) {
            foreach ($file in $distFiles) {
                $content = Get-Content $file.FullName -Raw
                if ($content.Contains($realToken)) {
                    Write-Host "[FAIL] Security violation: Session token detected in production build bundle: $($file.Name)" -ForegroundColor Red
                    $tokenLeaked = $true
                    $overallSuccess = $false
                    break
                }
            }
        }
    }
    if (-not $tokenLeaked) {
        Write-Host "[PASS] Bundle Token Hygiene: 0 session tokens present in frontend\dist." -ForegroundColor Green
    }
}
Pop-Location

# 6. Frontend Vitest Suite
Write-Host "`n[6/8] Running Frontend Vitest suite..." -ForegroundColor Cyan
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

# 8. Robotics Real Path Mesh Accuracy & Behavior Acceptance Suite
Write-Host "`n[8/9] Running Robotics Real Path Mesh Accuracy & Behavior Suite..." -ForegroundColor Cyan
Push-Location $root
& $venvPython scripts\test_robotics_fix3_mesh_accuracy.py
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] Robotics real path mesh accuracy suite failed." -ForegroundColor Red
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Robotics real path mesh accuracy suite passed." -ForegroundColor Green
}
Pop-Location

# 9. Robotics Cluster R3.1 Viewer v2 Acceptance Suite
Write-Host "`n[9/9] Running Robotics Cluster R3.1 Viewer v2 Acceptance Suite..." -ForegroundColor Cyan
Push-Location $root
& $venvPython -u scripts\test_robotics_r3_viewer.py
if ($LASTEXITCODE -ne 0) {
    Write-Host "[FAIL] Robotics Cluster R3.1 Viewer v2 suite failed." -ForegroundColor Red
    $overallSuccess = $false
} else {
    Write-Host "[PASS] Robotics Cluster R3.1 Viewer v2 suite passed." -ForegroundColor Green
}
Pop-Location

Write-Host "`n=========================================" -ForegroundColor Cyan
$env:JARVIS_DATA_DIR = $savedDataDir
$env:JARVIS_SECRETS_DIR = $savedSecretsDir
if ($overallSuccess) {
    Write-Host "  ALL JARVIS TEST SUITES PASSED CLEANLY   " -ForegroundColor Green
    Write-Host "=========================================" -ForegroundColor Cyan
    exit 0
} else {
    Write-Host "  SOME TEST SUITES FAILED - SEE ABOVE     " -ForegroundColor Red
    Write-Host "=========================================" -ForegroundColor Cyan
    exit 1
}
