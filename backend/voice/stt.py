"""Local Speech-to-Text (STT) engine using faster-whisper on CPU."""

import asyncio
import contextlib
import tempfile
import time
from pathlib import Path
from typing import Any

from backend.core.config import get_settings
from backend.core.logging import get_logger

logger = get_logger("voice.stt")


class FasterWhisperSTT:
    """CPU-optimized local STT using faster-whisper and CTranslate2."""

    def __init__(
        self,
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
        cpu_threads: int = 4,
        default_language: str = "auto",
        local_files_only: bool = False,
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.cpu_threads = cpu_threads
        self.default_language = default_language
        self.local_files_only = local_files_only
        self._model: Any = None
        self._load_lock = asyncio.Lock()

    def set_language(self, language: str) -> None:
        """Update transcription language ('en', 'hi', or 'auto')."""
        self.default_language = language.lower().strip()
        logger.info("Whisper default language configured to '%s'.", self.default_language)

    def set_model_size(self, model_size: str) -> None:
        """Switch whisper model size (e.g., 'base', 'small', 'tiny.en')."""
        if model_size != self.model_size:
            self.model_size = model_size
            self._model = None
            logger.info("Whisper model switched to '%s'. Reload required.", model_size)

    def is_loaded(self) -> bool:
        """Check if model weights are loaded in memory."""
        return self._model is not None

    def load_model(self) -> None:
        """Load Whisper model synchronously into CPU memory."""
        if self._model is not None:
            return

        from faster_whisper import WhisperModel

        logger.info(
            "Loading faster-whisper model '%s' on %s (%s)...",
            self.model_size,
            self.device,
            self.compute_type,
        )
        t0 = time.perf_counter()
        self._model = WhisperModel(
            self.model_size,
            device=self.device,
            compute_type=self.compute_type,
            cpu_threads=self.cpu_threads,
            download_root=str(get_settings().paths.models_dir / "whisper"),
            local_files_only=self.local_files_only,
        )
        elapsed = round(time.perf_counter() - t0, 3)
        logger.info("Whisper model '%s' loaded in %s seconds.", self.model_size, elapsed)

    async def ensure_loaded(self) -> None:
        """Ensure Whisper model is loaded without blocking the event loop."""
        if self._model is None:
            async with self._load_lock:
                if self._model is None:
                    await asyncio.to_thread(self.load_model)

    async def transcribe_file(
        self,
        audio_path: str | Path,
        language: str | None = None,
        initial_prompt: str | None = None,
        beam_size: int = 5,
        fast: bool = False,
    ) -> dict[str, Any]:
        """Transcribe an audio file and record real latency metrics."""
        await self.ensure_loaded()

        def _transcribe() -> dict[str, Any]:
            t_start = time.perf_counter()
            lang_target = language or self.default_language
            lang_param = (
                None if (not lang_target or lang_target.lower() == "auto") else lang_target.lower()
            )

            extra_options: dict[str, Any] = {}
            if initial_prompt:
                extra_options["initial_prompt"] = initial_prompt
            if fast:
                extra_options.update(
                    best_of=1,
                    temperature=0.0,
                    condition_on_previous_text=False,
                    max_new_tokens=96,
                )
            segments, info = self._model.transcribe(
                str(audio_path),
                language=lang_param,
                beam_size=beam_size,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=400),
                **extra_options,
            )

            text_parts: list[str] = []
            for seg in segments:
                text_parts.append(seg.text.strip())

            full_text = " ".join(text_parts).strip()
            elapsed_sec = round(time.perf_counter() - t_start, 3)
            audio_duration = round(getattr(info, "duration", 0.0), 3)
            rtf = round(elapsed_sec / audio_duration, 3) if audio_duration > 0 else 0.0

            return {
                "text": full_text,
                "language": getattr(info, "language", language or "unknown"),
                "language_probability": round(getattr(info, "language_probability", 1.0), 3),
                "duration_sec": audio_duration,
                "transcribe_time_sec": elapsed_sec,
                "real_time_factor": rtf,
                "model": self.model_size,
            }

        return await asyncio.to_thread(_transcribe)

    async def transcribe_bytes(
        self,
        audio_bytes: bytes,
        suffix: str = ".wav",
        language: str | None = None,
        initial_prompt: str | None = None,
        beam_size: int = 5,
        fast: bool = False,
    ) -> dict[str, Any]:
        """Transcribe in-memory audio bytes."""
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(audio_bytes)

        try:
            return await self.transcribe_file(
                tmp_path,
                language=language,
                initial_prompt=initial_prompt,
                beam_size=beam_size,
                fast=fast,
            )
        finally:
            if tmp_path.exists():
                with contextlib.suppress(Exception):
                    tmp_path.unlink()


stt_engine = FasterWhisperSTT()
