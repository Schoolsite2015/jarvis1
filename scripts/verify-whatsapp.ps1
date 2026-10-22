<#
.SYNOPSIS
    JARVIS WhatsApp Self-Chat Verification Script (Phase 10B)
.DESCRIPTION
    Safely tests the desktop WhatsApp URI protocol flow against your own phone
    number ("Message yourself" chat) without sending unsolicited messages.
    Per Section 4.3 of JARVIS_DESKTOP_OPERATOR.md, WhatsApp automation is marked
    "implemented, unverified on real WhatsApp" until you run this script.
.PARAMETER PhoneNumber
    Your phone number in E.164 format (e.g. +919876543210).
#>

[CmdletBinding()]
param (
    [Parameter(Mandatory = $false, HelpMessage = "Your phone number in E.164 format (e.g. +919876543210)")]
    [string]$PhoneNumber
)

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "     JARVIS DESKTOP OPERATOR: WHATSAPP SELF-CHAT TEST     " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Notice: WhatsApp desktop automation is strictly for approved individual" -ForegroundColor Yellow
Write-Host "messages from your PC. No scraping, no mass messaging." -ForegroundColor Yellow
Write-Host ""

if (-not $PhoneNumber) {
    $PhoneNumber = Read-Host "Enter your own phone number in E.164 format (e.g. +919876543210)"
}

if (-not $PhoneNumber -or -not ($PhoneNumber -match "^\+?[0-9]{10,15}$")) {
    Write-Error "Invalid phone number format. Must be 10-15 digits with optional '+' prefix."
    exit 1
}

$testMessage = "JARVIS Self-Chat Verification Test at $(Get-Date -Format 'HH:mm:ss')"
Write-Host "[1/4] Generating WhatsApp protocol URI for self-chat..." -ForegroundColor Cyan

$pyScript = @"
import urllib.parse
clean_phone = '$PhoneNumber'.strip().replace(' ', '').replace('-', '').lstrip('+')
msg = '$testMessage'
uri = f'whatsapp://send?phone={clean_phone}&text={urllib.parse.quote(msg)}'
print(uri)
"@

$uri = (& $venvPython -c $pyScript).Trim()
Write-Host "  URI: $uri" -ForegroundColor Gray

Write-Host "[2/4] Testing rate limit status via local backend..." -ForegroundColor Cyan
try {
    $token = (& $venvPython -c "from backend.security.auth import get_or_create_session_token; print(get_or_create_session_token())").Trim()
    $headers = @{ "Authorization" = "Bearer $token" }
    $limits = Invoke-RestMethod -Uri "http://127.0.0.1:8000/operator/whatsapp/limits" -Headers $headers -ErrorAction SilentlyContinue
    if ($limits) {
        Write-Host "  Rate limit: $($limits.hourly_count)/$($limits.hourly_limit) hourly, $($limits.daily_count)/$($limits.daily_limit) daily. Can send: $($limits.can_send)" -ForegroundColor Green
    }
} catch {
    Write-Host "  Backend offline or check skipped. Protocol test will proceed directly." -ForegroundColor Yellow
}

Write-Host "[3/4] Launching Windows WhatsApp desktop URI..." -ForegroundColor Cyan
Start-Process $uri

Write-Host "[4/4] Verification Instructions:" -ForegroundColor Green
Write-Host "  1. Look at your desktop WhatsApp app." -ForegroundColor White
Write-Host "  2. Confirm that your chat opened with the prefilled message:" -ForegroundColor White
Write-Host "     '$testMessage'" -ForegroundColor Cyan
Write-Host "  3. Per safety rules, review the text before pressing Enter/Send." -ForegroundColor White
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Status: Implemented. Please report your test outcome." -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Cyan
