"""Replaceable ASR/TTS interfaces; approved local CPU engines for the call lab."""

import asyncio
import audioop
import importlib
import io
import os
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
        self.pending: asyncio.Task[dict[str, Any]] | None = None

    async def transcribe(self, pcm: bytes) -> dict[str, Any]:
        if self.pending and not self.pending.done():
            raise RuntimeError("The previous local recognition is still finishing")
        # Existing base multilingual weights; no new model download here.
        task = asyncio.create_task(
            self.engine.transcribe_bytes(
                wave_bytes(pcm),
                language="auto",
                initial_prompt="हिन्दी में देवनागरी और English में Latin script का प्रयोग करें।",
            )
        )
        self.pending = task

        def finished(job: asyncio.Task[dict[str, Any]]) -> None:
            if self.pending is job:
                self.pending = None
            if not job.cancelled():
                job.exception()

        task.add_done_callback(finished)
        return await asyncio.shield(task)


class LocalSynthesis:
    def __init__(self) -> None:
        self.windows = WindowsSpeechTTS()
        self.hindi_voice: Any = None
        self.lock = asyncio.Lock()
        self.pending: asyncio.Task[bytes] | None = None

    @staticmethod
    def hindi_available() -> bool:
        root = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/receptionist-voice"
        return (root / "python-1.8.0/.complete").exists() and (
            root / "hi_IN-pratham-medium.onnx"
        ).exists()

    async def synthesize(self, text: str, language: str) -> bytes:
        if self.pending and not self.pending.done():
            raise RuntimeError("The previous local synthesis is still finishing")
        task = asyncio.create_task(self._synthesize(text, language))
        self.pending = task

        def finished(job: asyncio.Task[bytes]) -> None:
            if self.pending is job:
                self.pending = None
            if not job.cancelled():
                job.exception()

        task.add_done_callback(finished)
        return await asyncio.shield(task)

    async def _synthesize(self, text: str, language: str) -> bytes:
        if language != "hi":
            result = await self.windows.synthesize(text[:400])
        else:
            if not self.hindi_available():
                raise RuntimeError("Approved Hindi test voice is unavailable")
            async with self.lock:

                def speak() -> bytes:
                    root = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/receptionist-voice"
                    runtime = str(root / "python-1.8.0")
                    if runtime not in sys.path:
                        sys.path.insert(0, runtime)
                    piper = importlib.import_module("piper")
                    PiperVoice = piper.PiperVoice

                    if self.hindi_voice is None:
                        self.hindi_voice = PiperVoice.load(str(root / "hi_IN-pratham-medium.onnx"))
                    output = io.BytesIO()
                    with wave.open(output, "wb") as wav:
                        self.hindi_voice.synthesize_wav(
                            text[:400], wav, syn_config=piper.SynthesisConfig(length_scale=1.25)
                        )
                    return output.getvalue()

                result = await asyncio.to_thread(speak)
        if not result:
            raise RuntimeError("Speech synthesis unavailable")
        return pcm16(result)
