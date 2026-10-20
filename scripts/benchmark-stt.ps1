<#
.SYNOPSIS
    Benchmark STT Accuracy (Word Error Rate), Latency, and Real-Time Factor (RTF) across models.
.DESCRIPTION
    Tests faster-whisper models (e.g. base, small, tiny.en) against reference phrases.
#>

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$phrasesDir = Join-Path $root "data\voice_phrases"
$metaFile = Join-Path $root "data\voice_test_phrases.json"
$benchPy = Join-Path $root "scripts\benchmark_stt.py"

if (!(Test-Path $phrasesDir)) {
    New-Item -ItemType Directory -Path $phrasesDir -Force | Out-Null
}

# If no voice recordings exist, generate synthetic English audio samples via SAPI
if (!(Test-Path $metaFile)) {
    Write-Host "[NOTICE] No human voice recordings found. Generating synthetic English test audio via SAPI..." -ForegroundColor Yellow
    $synthPhrases = @(
        @{ id = "synth_1"; lang = "en"; text = "What time is it right now?" },
        @{ id = "synth_2"; lang = "en"; text = "Check system CPU and memory usage." },
        @{ id = "synth_3"; lang = "en"; text = "Open the project folder on desktop." }
    )
    $synthPhrases | ConvertTo-Json | Set-Content -Path $metaFile -Encoding utf8

    Add-Type -AssemblyName System.Speech
    $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
    foreach ($p in $synthPhrases) {
        $wavPath = Join-Path $phrasesDir "$($p.id).wav"
        $synth.SetOutputToWaveFile($wavPath)
        $synth.Speak($p.text)
        $synth.SetOutputToNull()
    }
    Write-Host "[OK] Synthetic English audio samples generated successfully.`n" -ForegroundColor Green
}

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "           JARVIS SPEECH-TO-TEXT BENCHMARK                " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

& $venvPython $benchPy
