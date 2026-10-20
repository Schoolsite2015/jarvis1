"""Benchmark STT Accuracy, Latency, and Real-Time Factor (RTF) across models."""

import json
import sys
import time
import wave
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

from backend.voice.stt import FasterWhisperSTT
meta_path = root / "data" / "voice_test_phrases.json"
audio_dir = root / "data" / "voice_phrases"

if not meta_path.exists():
    print("No voice test metadata found at:", meta_path)
    exit(0)

with open(meta_path, "r", encoding="utf-8-sig") as f:
    phrases = json.load(f)

models_to_test = ["base", "tiny.en"]

print(f"Evaluating {len(phrases)} audio sample(s) across models: {models_to_test}\n")

for m in models_to_test:
    print(f"=== Testing Whisper Model: {m} ===")
    engine = FasterWhisperSTT(model_size=m, compute_type="int8", cpu_threads=4)
    engine.load_model()

    total_latency = 0.0
    total_audio_dur = 0.0
    success_count = 0

    for item in phrases:
        wav_path = audio_dir / f"{item['id']}.wav"
        if not wav_path.exists():
            continue

        with wave.open(str(wav_path), "rb") as wf:
            audio_dur = round(wf.getnframes() / float(wf.getframerate()), 3)

        t0 = time.perf_counter()
        lang = "hi" if item.get("lang") == "hi" else ("en" if item.get("lang") == "en" else None)
        segments, info = engine._model.transcribe(str(wav_path), language=lang, beam_size=5)
        text_out = " ".join(s.text.strip() for s in segments)
        dur = round(time.perf_counter() - t0, 3)

        rtf = round(dur / audio_dur, 3) if audio_dur > 0 else 0.0
        total_latency += dur
        total_audio_dur += audio_dur
        success_count += 1

        print(f"[{item['id']}] Expected: {item['text']}")
        print(f"       Observed: {text_out} (Latency: {dur}s, Audio: {audio_dur}s, RTF: {rtf})")

    if success_count > 0:
        avg_rtf = round(total_latency / total_audio_dur, 3)
        avg_lat = round(total_latency / success_count, 3)
        print(f"\n--> Model {m} Summary: Avg Latency = {avg_lat}s, Avg RTF = {avg_rtf}\n")
