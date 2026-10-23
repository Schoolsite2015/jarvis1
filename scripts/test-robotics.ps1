<#
.SYNOPSIS
    JARVIS Robotics Platform Test Suite Runner
.DESCRIPTION
    Executes the MuJoCo/Gymnasium robotics test suite using the isolated robotics virtual environment,
    and captures raw command evidence into docs/evidence/robotics_milestone1_evidence.txt.
#>

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$roboticsVenv = "C:\Users\pc\JARVIS\robotics\.venv\Scripts\python.exe"
$evidenceDir = Join-Path $root "docs\evidence"
$evidenceFile = Join-Path $evidenceDir "robotics_milestone1_evidence.txt"

if (-not (Test-Path $evidenceDir)) {
    New-Item -ItemType Directory -Path $evidenceDir -Force | Out-Null
}

if (-not (Test-Path $roboticsVenv)) {
    Write-Host "[FAIL] Robotics Python venv not found at: $roboticsVenv" -ForegroundColor Red
    exit 1
}

Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "   RUNNING JARVIS ROBOTICS TEST SUITE   " -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "Robotics Python : $roboticsVenv" -ForegroundColor Gray
Write-Host "Evidence Target : $evidenceFile" -ForegroundColor Gray

$env:PYTHONPATH = $root

$output = & $roboticsVenv -m unittest discover -s (Join-Path $root "robotics\tests") -v 2>&1
$output | Out-File -FilePath $evidenceFile -Encoding utf8
$output | ForEach-Object { Write-Host $_ }
$exitCode = $LASTEXITCODE

if ($exitCode -eq 0) {
    Write-Host "`n[PASS] All robotics unit and simulation tests passed." -ForegroundColor Green
} else {
    Write-Host "`n[FAIL] Robotics tests encountered failures (exit code: $exitCode)." -ForegroundColor Red
    exit $exitCode
}
