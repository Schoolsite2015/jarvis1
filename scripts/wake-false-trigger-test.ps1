<#
.SYNOPSIS
    Test Wake Word False Trigger Rate over 30 minutes.
.DESCRIPTION
    Listens to microphone in normal background ambient room noise and logs any false triggers.
#>

param(
    [int]$DurationMinutes = 30
)

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$logFile = Join-Path $root "docs\evidence\wake-word-false-triggers.log"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "       JARVIS WAKE WORD FALSE TRIGGER LISTENER            " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Test Duration : $DurationMinutes minutes" -ForegroundColor White
Write-Host "Output Log    : $logFile" -ForegroundColor Gray
Write-Host "Do NOT speak the wake phrase 'Hey JARVIS' during this test." -ForegroundColor Yellow
Write-Host "Keep normal ambient environment (typing, background audio, speaking other words).`n"

$testScript = @"
import time
import datetime
from pathlib import Path
from backend.voice.wake_word import WakeWordDetector

log_path = Path(r'$logFile')
log_path.parent.mkdir(parents=True, exist_ok=True)

detector = WakeWordDetector(sensitivity=0.5)
detector.enable()

start_time = time.time()
end_time = start_time + ($DurationMinutes * 60)
false_triggers = 0

with open(log_path, 'a', encoding='utf-8') as f:
    f.write(f"\n--- Wake Word False Trigger Test Started at {datetime.datetime.now().isoformat()} (Duration: {$DurationMinutes}m) ---\n")

print(f"Listening for {$DurationMinutes} minutes... Press Ctrl+C to cancel early.\n")

try:
    import sounddevice as sd
    import numpy as np

    def callback(indata, frames, time_info, status):
        global false_triggers
        pcm_bytes = (indata * 32767).astype(np.int16).tobytes()
        if detector.process_pcm_frame(pcm_bytes):
            false_triggers += 1
            ts = datetime.datetime.now().isoformat()
            msg = f"[{ts}] FALSE TRIGGER DETECTED! (Count: {false_triggers})"
            print(msg)
            with open(log_path, 'a', encoding='utf-8') as f:
                f.write(msg + '\n')

    with sd.InputStream(samplerate=16000, channels=1, callback=callback, blocksize=1280):
        while time.time() < end_time:
            remaining = int(end_time - time.time())
            mins, secs = divmod(remaining, 60)
            print(f"\rTime remaining: {mins:02d}:{secs:02d} | False Triggers: {false_triggers}", end="", flush=True)
            time.sleep(1)

except KeyboardInterrupt:
    print("\nTest cancelled by user.")

with open(log_path, 'a', encoding='utf-8') as f:
    f.write(f"--- Test Finished. Total False Triggers: {false_triggers} ---\n")

print(f"\n\nTest completed. Total False Triggers: {false_triggers}. Results appended to {log_path}")
"@

& $venvPython -c $testScript
