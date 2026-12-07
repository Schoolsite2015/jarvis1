"""Replaceable ASR/TTS interfaces; approved local CPU engines for the call lab."""

import asyncio
import audioop
import importlib
import io
import os
import re
import sys
import wave
from pathlib import Path
from typing import Any, Protocol

from backend.voice.stt import FasterWhisperSTT
from backend.voice.tts import WindowsSpeechTTS


class SpeechRecognition(Protocol):
    async def transcribe(self, pcm: bytes) -> dict[str, Any]: ...


class SpeechSynthesis(Protocol):
    async def synthesize(self, text: str, language: str) -> bytes: ...


def wave_bytes(pcm: bytes, rate: int = 16000) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(pcm)
    return output.getvalue()


def pcm16(wav_bytes: bytes) -> bytes:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wav:
        data = wav.readframes(wav.getnframes())
        if wav.getnchannels() == 2:
            data = audioop.tomono(data, wav.getsampwidth(), 0.5, 0.5)
        if wav.getsampwidth() != 2:
            data = audioop.lin2lin(data, wav.getsampwidth(), 2)
        if wav.getframerate() != 16000:
            data = audioop.ratecv(data, 2, 1, wav.getframerate(), 16000, None)[0]
        return data


class LocalRecognition:
    def __init__(self) -> None:
        self.engine = FasterWhisperSTT(local_files_only=True)
        self.lock = asyncio.Lock()

    async def preload(self) -> None:
        await self.engine.ensure_loaded()

    async def transcribe(self, pcm: bytes) -> dict[str, Any]:
        # Existing base multilingual weights; no new model download here.
        # Natural bilingual prompt keeps Devanagari/Latin script without priming meta-words.
        async with self.lock:
            return await self.engine.transcribe_bytes(
                wave_bytes(pcm),
                language="auto",
                initial_prompt="नमस्ते, जी बताइए। Hello, how can I help you?",
                beam_size=1,
            )


class LocalSynthesis:
    def __init__(self) -> None:
        self.windows = WindowsSpeechTTS()
        self.hindi_voice: Any = None
        self.lock = asyncio.Lock()

    @staticmethod
    def hindi_available() -> bool:
        root = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/receptionist-voice"
        return (root / "python-1.8.0/.complete").exists() and (
            root / "hi_IN-pratham-medium.onnx"
        ).exists()

    def _load_piper_sync(self) -> tuple[Any, Any]:
        root = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/receptionist-voice"
        runtime = str(root / "python-1.8.0")
        if runtime not in sys.path:
            sys.path.insert(0, runtime)
        piper = importlib.import_module("piper")
        if self.hindi_voice is None:
            self.hindi_voice = piper.PiperVoice.load(str(root / "hi_IN-pratham-medium.onnx"))
        return piper, self.hindi_voice

    async def preload(self) -> None:
        if not self.hindi_available() or self.hindi_voice is not None:
            return
        async with self.lock:
            if self.hindi_voice is None:
                await asyncio.to_thread(self._load_piper_sync)

    async def synthesize(self, text: str, language: str) -> bytes:
        async with self.lock:
            return await self._synthesize(text, language)

    async def _synthesize(self, text: str, language: str) -> bytes:
        clean = text.strip()[:400]
        if not clean:
            raise RuntimeError("Empty text for speech synthesis")
        has_devanagari = bool(re.search(r"[\u0900-\u097f]", clean))
        use_piper = (language in {"hi", "hinglish"} or has_devanagari) and self.hindi_available()
        if language == "hi" and not self.hindi_available():
            raise RuntimeError("Approved Hindi test voice is unavailable")
        if use_piper:

            def speak() -> bytes:
                piper, voice = self._load_piper_sync()
                output = io.BytesIO()
                with wave.open(output, "wb") as wav:
                    voice.synthesize_wav(
                        clean, wav, syn_config=piper.SynthesisConfig(length_scale=1.08)
                    )
                return output.getvalue()

            result = await asyncio.to_thread(speak)
        else:
            # Windows SAPI returns 0 bytes on Devanagari; keep Latin/ASCII safe when Piper is unavailable.
            sapi_text = re.sub(r"[\u0900-\u097f]+", " ", clean).strip() if has_devanagari else clean
            if not sapi_text:
                raise RuntimeError("English voice cannot speak Devanagari text")
            result = await self.windows.synthesize(sapi_text)
        if not result:
            raise RuntimeError("Speech synthesis unavailable")
        return pcm16(result)
