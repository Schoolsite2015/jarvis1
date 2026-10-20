<#
.SYNOPSIS
    Record 10 voice test phrases (5 English, 3 Hinglish, 2 Hindi) for STT benchmarking.
.DESCRIPTION
    Prompts the user to speak 10 reference phrases into the default microphone, saves WAV files
    to data/voice_phrases/, and writes reference transcripts to data/voice_test_phrases.json.
#>

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$outputDir = Join-Path $root "data\voice_phrases"
$metaFile = Join-Path $root "data\voice_test_phrases.json"

if (!(Test-Path $outputDir)) {
    New-Item -ItemType Directory -Path $outputDir -Force | Out-Null
}

$phrases = @(
    @{ id = "en_1"; lang = "en"; text = "Open Notepad and create a new document on my desktop." },
    @{ id = "en_2"; lang = "en"; text = "What is the current CPU usage and memory consumption?" },
    @{ id = "en_3"; lang = "en"; text = "Search the web for the latest artificial intelligence research papers." },
    @{ id = "en_4"; lang = "en"; text = "Take a screenshot of the active window and save it to documents." },
    @{ id = "en_5"; lang = "en"; text = "Set the system volume to fifty percent and mute all notifications." },
    @{ id = "hinglish_1"; lang = "hinglish"; text = "Notepad kholo aur desktop par ek file bana do." },
    @{ id = "hinglish_2"; lang = "hinglish"; text = "Mera CPU kitna use ho raha hai check karo." },
    @{ id = "hinglish_3"; lang = "hinglish"; text = "Volume thoda kam kar do aur meeting ke liye reminder lagao." },
    @{ id = "hi_1"; lang = "hi"; text = "कंप्यूटर पर आज का मौसम क्या है?" },
    @{ id = "hi_2"; lang = "hi"; text = "सभी जरूरी फाइलों का बैकअप ले लो।" }
)

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "     JARVIS VOICE BENCHMARK: 10 PHRASE RECORDER           " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "This script will guide you through recording 10 phrases:"
Write-Host "  - 5 English phrases"
Write-Host "  - 3 Hinglish phrases"
Write-Host "  - 2 Hindi phrases"
Write-Host "Audio files will be stored in: $outputDir" -ForegroundColor Gray
Write-Host "Reference text saved in: $metaFile`n" -ForegroundColor Gray

# Write metadata JSON
$phrases | ConvertTo-Json -Depth 3 | Set-Content -Path $metaFile -Encoding UTF8

$venvPython = Join-Path $root ".venv\Scripts\python.exe"

for ($i = 0; $i -lt $phrases.Count; $i++) {
    $item = $phrases[$i]
    $wavPath = Join-Path $outputDir "$($item.id).wav"

    Write-Host "`n----------------------------------------------------------" -ForegroundColor Yellow
    Write-Host "[$($i + 1)/10] Target Language : $($item.lang.ToUpper())" -ForegroundColor Green
    Write-Host "Speak this phrase clearly:" -ForegroundColor White
    Write-Host ">>> `"$($item.text)`"" -ForegroundColor Cyan
    Write-Host "----------------------------------------------------------" -ForegroundColor Yellow
    Write-Host "Press [ENTER] when ready to start 5-second recording..."
    $null = Read-Host

    Write-Host "RECORDING NOW (5 seconds)..." -ForegroundColor Red
    
    # Record via Python sounddevice
    $recScript = @"
import sounddevice as sd
from scipy.io.wavfile import write
fs = 16000
duration = 5.0
audio = sd.rec(int(duration * fs), samplerate=fs, channels=1, dtype='int16')
sd.wait()
write(r'$wavPath', fs, audio)
print('SAVED')
"@
    & $venvPython -c $recScript
    Write-Host "[DONE] Saved to $wavPath" -ForegroundColor Green
}

Write-Host "`n==========================================================" -ForegroundColor Cyan
Write-Host "All 10 voice samples successfully recorded!" -ForegroundColor Green
Write-Host "Run .\scripts\benchmark-stt.ps1 to measure accuracy and RTF." -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
