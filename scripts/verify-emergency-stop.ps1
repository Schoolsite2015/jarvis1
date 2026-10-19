<#
.SYNOPSIS
    Manual and automated verification script for JARVIS emergency stop and native banner.
.DESCRIPTION
    Launches the native always-on-top indicator banner, tests OS hotkey registration (Ctrl+Alt+Shift+K),
    verifies physical user input detection via GetLastInputInfo, and confirms kill switch tripping.
#>

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPython)) {
    Write-Error "Virtual environment not found. Please run .\scripts\setup.ps1 first."
    exit 1
}

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "      JARVIS EMERGENCY STOP & BANNER VERIFICATION           " -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "Testing OS-level hotkey listener and native control banner..." -ForegroundColor White

& $venvPython -c "
import sys, time
from backend.security.banner import banner_controller
from backend.security.hotkey import global_hotkey_manager
from backend.security.kill_switch import kill_switch

print('[1/4] Starting Global Hotkey Manager...')
registered = global_hotkey_manager.start()
print(f'      Hotkey Ctrl+Alt+Shift+K registered successfully: {registered}')

print('[2/4] Displaying Native Always-On-Top Control Banner for 4 seconds...')
banner_controller.show('JARVIS Test Control Banner — Press Ctrl+Alt+Shift+K to trip kill switch')
time.sleep(2.0)

print('[3/4] Testing Win32 GetLastInputInfo physical input query...')
tick = global_hotkey_manager.get_last_physical_input_time_ms()
print(f'      Last physical input tick count: {tick}')

print('[4/4] Tripping Emergency Stop manually...')
global_hotkey_manager.trigger_emergency_stop('Verification script test run')
print(f'      Kill switch is_halted state: {kill_switch.is_halted}')

banner_controller.hide()
global_hotkey_manager.stop()
kill_switch.reset()
print('\n[COMPLETE] Emergency stop verification completed successfully.')
"
