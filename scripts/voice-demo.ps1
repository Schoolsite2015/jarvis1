<#
.SYNOPSIS
    Real Microphone Round-Trip Voice Demo (Hold-to-talk -> Transcribe -> LLM -> Speak)
.DESCRIPTION
    Runs an interactive full voice dialog demonstration on the local terminal.
#>

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "           JARVIS LOCAL VOICE INTERACTION DEMO            " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "This demo demonstrates the full local voice loop on this PC:"
Write-Host "  1. Microphone recording (5 seconds)"
Write-Host "  2. Local faster-whisper speech-to-text"
Write-Host "  3. Local Ollama LLM query"
Write-Host "  4. Local Windows SAPI voice response playback`n"

$demoScript = @"
import asyncio
import tempfile
import time
from pathlib import Path
import sounddevice as sd
from scipy.io.wavfile import write
import httpx

from backend.voice.stt import FasterWhisperSTT
from backend.voice.tts import WindowsSpeechTTS
from backend.core.config import get_settings

async def main():
    print('Initializing local speech engines...')
    stt = FasterWhisperSTT(model_size='base')
    tts = WindowsSpeechTTS()
    
    print('\nReady! Press Enter to begin recording a 5-second question/directive...')
    input()
    
    fs = 16000
    duration = 5.0
    print('RECORDING (5s)... Speak clearly into your microphone!')
    audio = sd.rec(int(duration * fs), samplerate=fs, channels=1, dtype='int16')
    sd.wait()
    print('Processing audio...')
    
    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
        tmp_path = Path(tmp.name)
    write(str(tmp_path), fs, audio)
    
    # 1. Transcribe
    t0 = time.perf_counter()
    res = await stt.transcribe_file(tmp_path, language='auto')
    transcript = res.get('text', '').strip()
    t_stt = round(time.perf_counter() - t0, 3)
    print(f'\n[TRANSCRIPTION] (took {t_stt}s):')
    print(f'>> \"{transcript}\"')
    
    if not transcript:
        print('No speech detected.')
        return
        
    # 2. Query Local Ollama LLM
    print('\n[THINKING] Querying local Ollama...')
    reply_text = ''
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            payload = {
                'model': 'qwen3:0.6b',
                'messages': [
                    {'role': 'system', 'content': 'You are JARVIS. Answer concisely in 1-2 spoken sentences.'},
                    {'role': 'user', 'content': transcript}
                ],
                'stream': False
            }
            llm_res = await client.post('http://127.0.0.1:11434/api/chat', json=payload)
            if llm_res.status_code == 200:
                reply_text = llm_res.json().get('message', {}).get('content', '').strip()
    except Exception as e:
        reply_text = f'LLM query error: {e}'
        
    if not reply_text:
        reply_text = 'Command received and understood.'
        
    print(f'\n[JARVIS REPLY]:')
    print(f'>> \"{reply_text}\"')
    
    # 3. Speak reply
    print('\n[SPEAKING] Synthesizing speech with Windows SAPI...')
    wav_bytes = await tts.synthesize(reply_text, rate=1.0)
    
    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as out_tmp:
        out_path = Path(out_tmp.name)
    out_path.write_bytes(wav_bytes)
    
    # Playback via sounddevice
    from scipy.io.wavfile import read
    sr, data = read(str(out_path))
    sd.play(data, sr)
    sd.wait()
    print('\n[COMPLETE] Round-trip speech interaction finished cleanly.')

asyncio.run(main())
"@

& $venvPython -c $demoScript
