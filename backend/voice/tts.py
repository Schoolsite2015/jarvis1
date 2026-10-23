"""Multi-engine Text-to-Speech (TTS) manager with sentence streaming."""

import asyncio
import contextlib
import json
import re
import subprocess
import tempfile
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from backend.core.logging import get_logger

logger = get_logger("voice.tts")


class BaseTTSEngine(ABC):
    """Abstract base class for local TTS providers."""

    @abstractmethod
    def list_voices(self) -> list[dict[str, Any]]:
        """List available voices for this engine."""
        pass

    @abstractmethod
    async def synthesize(self, text: str, voice: str | None = None, rate: float = 1.0) -> bytes:
        """Synthesize text to WAV audio bytes."""
        pass


class WindowsSpeechTTS(BaseTTSEngine):
    """Windows Speech Synthesis (SAPI/System.Speech) provider.

    100% offline, native Windows voices, zero external download required.
    """

    def __init__(self) -> None:
        self._cached_voices: list[dict[str, Any]] | None = None

    def list_voices(self) -> list[dict[str, Any]]:
        """Query installed SAPI desktop voices."""
        if self._cached_voices is not None:
            return self._cached_voices

        voices: list[dict[str, Any]] = []
        try:
            cmd = [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                (
                    "Add-Type -AssemblyName System.Speech; "
                    "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                    "$synth.GetInstalledVoices() | ForEach-Object { "
                    "  [PSCustomObject]@{ "
                    "    name = $_.VoiceInfo.Name; "
                    "    gender = $_.VoiceInfo.Gender.ToString(); "
                    "    culture = $_.VoiceInfo.Culture.Name; "
                    "    enabled = $_.Enabled "
                    "  } "
                    "} | ConvertTo-Json"
                ),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                import json

                parsed = json.loads(res.stdout)
                if isinstance(parsed, dict):
                    parsed = [parsed]
                for v in parsed:
                    voices.append(
                        {
                            "id": v.get("name"),
                            "name": v.get("name"),
                            "gender": v.get("gender", "Neutral"),
                            "culture": v.get("culture", "en-US"),
                            "engine": "windows_sapi",
                        }
                    )
        except Exception as err:
            logger.warning("Error querying Windows voices: %s", err)

        if not voices:
            # Fallback to standard defaults
            voices = [
                {
                    "id": "Microsoft David Desktop",
                    "name": "Microsoft David Desktop",
                    "gender": "Male",
                    "culture": "en-US",
                    "engine": "windows_sapi",
                },
                {
                    "id": "Microsoft Zira Desktop",
                    "name": "Microsoft Zira Desktop",
                    "gender": "Female",
                    "culture": "en-US",
                    "engine": "windows_sapi",
                },
            ]

        self._cached_voices = voices
        return voices

    async def synthesize(self, text: str, voice: str | None = None, rate: float = 1.0) -> bytes:
        """Synthesize text into WAV audio using Windows Speech Synthesizer."""
        clean_text = text.strip()
        if not clean_text:
            return b""

        # Rate mapping: 0.5x .. 2.0x -> -10 .. +10 SAPI rate scale
        # 1.0x maps to 0
        sapi_rate = int((rate - 1.0) * 10)
        sapi_rate = max(-10, min(10, sapi_rate))

        def _run_synth() -> bytes:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_file:
                tmp_path = Path(tmp_file.name)

            try:
                # Security hardening: Pass text and configuration strictly via stdin JSON.
                # Zero text interpolation into PowerShell script strings.
                payload = json.dumps(
                    {
                        "text": clean_text,
                        "voice": voice or "",
                        "rate": sapi_rate,
                        "out_path": str(tmp_path),
                    }
                )
                script = (
                    "$json = [Console]::In.ReadToEnd(); "
                    "if (-not $json) { exit 0 }; "
                    "$data = $json | ConvertFrom-Json; "
                    "Add-Type -AssemblyName System.Speech; "
                    "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                    "if ($data.voice) { $synth.SelectVoice($data.voice) }; "
                    "$synth.Rate = [int]$data.rate; "
                    "$synth.SetOutputToWaveFile($data.out_path); "
                    "$synth.Speak($data.text); "
                    "$synth.Dispose();"
                )

                cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]
                run_res = subprocess.run(
                    cmd, input=payload, capture_output=True, text=True, timeout=10
                )
                if run_res.returncode != 0:
                    logger.error("PowerShell TTS error: %s", run_res.stderr)
                    return b""

                if tmp_path.exists() and tmp_path.stat().st_size > 44:  # > WAV header
                    return tmp_path.read_bytes()
                return b""
            finally:
                if tmp_path.exists():
                    with contextlib.suppress(Exception):
                        tmp_path.unlink()

        return await asyncio.to_thread(_run_synth)


class TTSManager:
    """Manages sentence streaming, voice configuration, and speech session tracking."""

    def __init__(self) -> None:
        self.windows_engine = WindowsSpeechTTS()
        self.active_engine: BaseTTSEngine = self.windows_engine
        self.active_voice: str = "Microsoft David Desktop"
        self.speech_rate: float = 1.0
        self.is_muted: bool = False
        self.current_session_id: str = ""

    def list_voices(self) -> list[dict[str, Any]]:
        """List all available voices across registered engines."""
        return self.active_engine.list_voices()

    def set_voice(self, voice_id: str) -> bool:
        """Select an active voice."""
        voices = self.list_voices()
        for v in voices:
            if v["id"] == voice_id or v["name"] == voice_id:
                self.active_voice = v["id"]
                return True
        return False

    def set_rate(self, rate: float) -> None:
        """Set speech playback rate multiplier (0.5 to 2.0)."""
        self.speech_rate = max(0.5, min(2.0, rate))

    def set_muted(self, muted: bool) -> None:
        """Mute or unmute voice audio output."""
        self.is_muted = muted

    def new_session(self) -> str:
        """Start a new speech session ID to invalidate previous audio packets."""
        self.current_session_id = f"speech-{uuid.uuid4().hex[:8]}"
        return self.current_session_id

    def is_session_active(self, session_id: str) -> bool:
        """Verify if a session is still valid (not cancelled or superseded)."""
        return bool(session_id and session_id == self.current_session_id)

    def cancel_speech(self) -> None:
        """Cancel current speech session to prevent double-speaking or old playback."""
        self.current_session_id = ""

    def split_into_sentences(self, text: str) -> list[str]:
        """Split text into speakable sentence units for streaming TTS."""
        if not text.strip():
            return []

        # Split on sentence ending punctuation followed by whitespace or newline
        raw_parts = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
        sentences: list[str] = []
        for part in raw_parts:
            # Clean markdown formatting like **bold**, `code`, etc.
            cleaned = re.sub(r"[*_#`]", "", part).strip()
            # Skip code blocks or empty parts
            if cleaned and not cleaned.startswith("```"):
                sentences.append(cleaned)
        return sentences

    async def synthesize_sentence(
        self, text: str, session_id: str | None = None
    ) -> tuple[bytes, str]:
        """Synthesize a single sentence chunk and verify session validity."""
        if self.is_muted or not text.strip():
            return b"", ""

        # If a session_id was provided, verify it is still active
        if session_id and not self.is_session_active(session_id):
            logger.info("Speech session %s was cancelled, discarding chunk.", session_id)
            return b"", session_id

        wav_bytes = await self.active_engine.synthesize(
            text=text,
            voice=self.active_voice,
            rate=self.speech_rate,
        )
        return wav_bytes, session_id or self.current_session_id


tts_manager = TTSManager()
