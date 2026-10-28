param([switch]$Offline, [string]$WifiHost = '', [string]$WifiPin = '')
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$savedJava = $env:JAVA_HOME
$savedSdk = $env:ANDROID_HOME
try {
    if (!$env:JAVA_HOME) { $env:JAVA_HOME = 'C:\Program Files\Java\jdk-17' }
    if (!$env:ANDROID_HOME) { $env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA 'Android\Sdk' }
    if (!(Test-Path -LiteralPath (Join-Path $env:JAVA_HOME 'bin\java.exe'))) { throw 'JDK 17 required. Set JAVA_HOME.' }
    if (!(Test-Path -LiteralPath (Join-Path $env:ANDROID_HOME 'platforms\android-36\android.jar'))) { throw 'Android SDK platform 36 required.' }
    & (Join-Path $taskRoot '.venv\Scripts\python.exe') (Join-Path $taskRoot 'scripts\test_android_sim.py')
    if ($LASTEXITCODE -ne 0) { throw 'Android SIM control tests failed.' }
    & (Join-Path $taskRoot '.venv\Scripts\python.exe') (Join-Path $taskRoot 'scripts\test_android_control.py')
    if ($LASTEXITCODE -ne 0) { throw 'Android timed-control policy tests failed.' }
    & (Join-Path $taskRoot '.venv\Scripts\python.exe') (Join-Path $taskRoot 'scripts\test_android_transport.py')
    if ($LASTEXITCODE -ne 0) { throw 'Android pinned transport/cache tests failed.' }
    $taskArgs = @('-p', (Join-Path $taskRoot 'android'), '--no-daemon', 'assembleDebug', 'testDebugUnitTest', 'lintDebug')
    if ($WifiHost -or $WifiPin) {
        if ($WifiHost -notmatch '^(10\.|172\.(1[6-9]|2[0-9]|3[01])\.|192\.168\.)' -or $WifiPin -notmatch '^[a-fA-F0-9]{64}$') { throw 'A private Wi-Fi address and complete SHA-256 certificate fingerprint are required.' }
        $taskArgs += @(
            ('-PjarvisWifiHost=' + $WifiHost),
            ('-PjarvisWifiPin=' + $WifiPin)
        )
    }
    if ($Offline) { $taskArgs += '--offline' }
    & (Join-Path $taskRoot 'android\gradlew.bat') @taskArgs
    if ($LASTEXITCODE -ne 0) { throw 'Android build or lint failed.' }
    $taskApk = Join-Path $taskRoot 'android\app\build\outputs\apk\debug\app-debug.apk'
    $taskTools = Join-Path $env:ANDROID_HOME 'build-tools\36.0.0'
    $taskResourceDump = & (Join-Path $taskTools 'aapt2.exe') dump resources $taskApk
    if ($LASTEXITCODE -ne 0) { throw 'APK resource inspection failed.' }
    if ($WifiHost -or $WifiPin) {
        $taskHostValue = $taskResourceDump | Select-String -Pattern 'string/jarvis_wifi_host' -Context 0,1
        $taskPinValue = $taskResourceDump | Select-String -Pattern 'string/jarvis_wifi_pin' -Context 0,1
        if ($taskHostValue.Count -ne 1 -or $taskPinValue.Count -ne 1 -or
            $taskHostValue.Context.PostContext[0].Trim() -ne ('() "' + $WifiHost + '"') -or
            $taskPinValue.Context.PostContext[0].Trim() -ne ('() "' + $WifiPin + '"')) {
            throw 'Bundled Wi-Fi configuration differs from the reviewed host or certificate fingerprint.'
        }
        Write-Output ('PASS final APK Wi-Fi configuration: host=' + $WifiHost + '; exact certificate SHA256 verified')
    }
    & (Join-Path $taskTools 'apksigner.bat') verify --print-certs $taskApk
    if ($LASTEXITCODE -ne 0) { throw 'APK signature validation failed.' }
    $taskBadging = & (Join-Path $taskTools 'aapt2.exe') dump badging $taskApk
    if ($LASTEXITCODE -ne 0) { throw 'APK manifest validation failed.' }
    $taskBadging | Select-String -Pattern '^package:|^sdkVersion:|^targetSdkVersion:|^uses-permission:|^launchable-activity:'
    $taskPermissions = @($taskBadging | Select-String -Pattern '^uses-permission:')
    $taskExpectedPermissions = @('android.permission.INTERNET', 'android.permission.POST_NOTIFICATIONS', 'android.permission.USE_FULL_SCREEN_INTENT')
    $taskActualPermissions = @($taskPermissions | ForEach-Object { [regex]::Match($_.ToString(), "name='([^']+)'").Groups[1].Value })
    if (@(Compare-Object $taskExpectedPermissions $taskActualPermissions).Count -ne 0) { throw 'Unexpected APK permissions; review before installation.' }
    $taskHash = (Get-FileHash -LiteralPath $taskApk -Algorithm SHA256).Hash.ToLowerInvariant()
    $taskReleaseDir = Join-Path $env:LOCALAPPDATA 'JARVIS\releases\android'
    New-Item -ItemType Directory -Path $taskReleaseDir -Force | Out-Null
    $taskVersion = [regex]::Match(($taskBadging -join "`n"), "versionName='([^']+)'").Groups[1].Value
    if ($taskVersion -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid APK version.' }
    $taskRelease = Join-Path $taskReleaseDir ('jarvis-mobile-' + $taskVersion + '-' + $taskHash.Substring(0,12) + '.apk')
    if (!(Test-Path -LiteralPath $taskRelease)) { Copy-Item -LiteralPath $taskApk -Destination $taskRelease }
    if ((Get-FileHash -LiteralPath $taskRelease -Algorithm SHA256).Hash.ToLowerInvariant() -ne $taskHash) { throw 'Release copy hash mismatch.' }
    Write-Output ('PASS signed Android APK; exact INTERNET/notifications/full-screen-call-alert permissions; SHA256=' + $taskHash)
    Write-Output ('APK: ' + $taskRelease)
    Write-Output 'Not installed. Device installation requires explicit user approval.'
} finally {
    $env:JAVA_HOME = $savedJava
    $env:ANDROID_HOME = $savedSdk
}
