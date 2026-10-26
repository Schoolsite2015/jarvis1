param([switch]$CreateDesktopShortcut)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$applicationDir = Join-Path $env:LOCALAPPDATA 'JARVIS\application'
$buildDir = Join-Path $env:LOCALAPPDATA 'JARVIS\development-build'
New-Item -ItemType Directory -Path $applicationDir,$buildDir -Force | Out-Null
Push-Location $projectRoot
try {
    & '.\.venv\Scripts\python.exe' scripts/build_desktop_icon.py $applicationDir
    if ($LASTEXITCODE -ne 0) { throw 'Windows icon export failed.' }
    & '.\.venv\Scripts\python.exe' -m PyInstaller --noconfirm --clean --onefile --windowed --name JARVIS --icon (Join-Path $applicationDir 'jarvis.ico') --distpath $applicationDir --workpath (Join-Path $buildDir 'work') --specpath $buildDir scripts/desktop_launcher.py
    if ($LASTEXITCODE -ne 0) { throw 'Executable packaging failed.' }
    @{project_root=$projectRoot; version='0.2.0'; runtime='project-backed WebView2'} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $applicationDir 'installation.json') -Encoding utf8
    if ($CreateDesktopShortcut) {
        $desktopDir = [Environment]::GetFolderPath('Desktop')
        $shortcutPath = Join-Path $desktopDir 'JARVIS.lnk'
        if (Test-Path -LiteralPath $shortcutPath) { throw 'JARVIS.lnk already exists; existing shortcut was preserved.' }
        $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcutPath)
        $shortcut.TargetPath = Join-Path $applicationDir 'JARVIS.exe'
        $shortcut.WorkingDirectory = $projectRoot
        $shortcut.Description = 'JARVIS personal operating assistant'
        $shortcut.Save()
        Write-Output "Desktop shortcut: $shortcutPath"
    }
    Write-Output "Native launcher: $(Join-Path $applicationDir 'JARVIS.exe')"
    Write-Output 'This local package uses this checkout and its .venv. No sign-in startup entry is enabled.'
} finally { Pop-Location }
