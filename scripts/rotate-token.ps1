<#
.SYNOPSIS
    Rotates the JARVIS per-install session token.
.DESCRIPTION
    Generates a fresh 32-byte cryptographically secure session token, updates
    %LOCALAPPDATA%\JARVIS\secrets\session_token.txt with user-only ACLs, and invalidates
    prior tokens.
#>

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPython)) {
    Write-Error "Virtual environment not found. Please run .\scripts\setup.ps1 first."
    exit 1
}

Write-Host "Rotating JARVIS session token..." -ForegroundColor Cyan

$res = & $venvPython -c "
from backend.security.auth import rotate_session_token, get_default_secrets_path
new_tok = rotate_session_token()
print('ROTATED_SUCCESS:' + str(get_default_secrets_path()))
"

if ($res -like "*ROTATED_SUCCESS*") {
    $path = $res.Split(":")[-1]
    Write-Host "[SUCCESS] Rotated session token written to $path" -ForegroundColor Green
    Write-Host "[NOTE] If JARVIS dev server or backend is running, please restart it using .\scripts\dev.ps1." -ForegroundColor Yellow
} else {
    Write-Error "Failed to rotate session token: $res"
}
