$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $projectRoot
try {
    & '.\.venv\Scripts\python.exe' -c 'import webview, pystray; print("Desktop dependencies ready")'
    if ($LASTEXITCODE -ne 0) { throw 'Install backend/requirements-desktop.txt in .venv first.' }
    Push-Location frontend
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) { throw 'Dashboard build failed.' }
    } finally { Pop-Location }
    Write-Output 'Desktop build ready. Double-click Launch JARVIS.vbs.'
} finally { Pop-Location }
