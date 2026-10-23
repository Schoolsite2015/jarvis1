"""Voice Dialogue & Barge-In coordinator with spoken confirmations and echo gating."""

import time
from typing import Any

from backend.core.logging import get_logger
from backend.voice.tts import tts_manager

logger = get_logger("voice.dialogue")


class VoiceDialogueCoordinator:
    """Coordinates hands-free conversational loops, barge-in, spoken confirmations, and strict echo gating."""

    def __init__(self, echo_cooldown_seconds: float = 1.5) -> None:
        self.is_jarvis_speaking: bool = False
        self.last_tts_finish_time: float = 0.0
        self.echo_cooldown_seconds: float = echo_cooldown_seconds
        self.pending_confirmation: dict[str, Any] | None = None

    def on_tts_start(self, session_id: str) -> None:
        """Mark JARVIS as actively speaking."""
        self.is_jarvis_speaking = True

    def on_tts_finish(self, session_id: str) -> None:
        """Mark JARVIS as finished speaking and start echo cooldown."""
        self.is_jarvis_speaking = False
        self.last_tts_finish_time = time.monotonic()

    def handle_barge_in(self) -> dict[str, Any]:
        """Trigger immediate barge-in interruption.

        Halts any active TTS audio playback and resets speaking state.
        """
        logger.info("Barge-in triggered: interrupting active TTS audio.")
        tts_manager.cancel_speech()
        self.is_jarvis_speaking = False
        return {
            "interrupted": True,
            "action": "barge_in_stop",
            "state": "listening",
        }

    def filter_stt_transcript(self, transcript: str) -> dict[str, Any]:
        """Filter incoming audio transcription against self-echo while TTS is playing.

        Suppresses speaker loopback so self-spoken phrases are never forwarded to the brain,
        while still honoring interruptive barge-in signals.
        """
        clean = transcript.strip()
        if not clean:
            return {"forward_to_brain": False, "reason": "empty", "transcript": ""}

        if not self.is_jarvis_speaking:
            return {"forward_to_brain": True, "reason": "normal", "transcript": clean}

        # JARVIS is speaking: check if user is saying a barge-in keyword
        lower = clean.lower()
        barge_in_words = {
            "stop",
            "cancel",
            "hold on",
            "wait",
            "pause",
            "be quiet",
            "shut up",
            "halt",
        }
        if any(w in lower for w in barge_in_words):
            self.handle_barge_in()
            return {"forward_to_brain": False, "reason": "barge_in", "transcript": clean}

        # Otherwise: suppress self-spoken echo from speakers
        logger.info("Self-transcription suppressed while JARVIS is speaking: '%s'", clean)
        return {"forward_to_brain": False, "reason": "self_echo_suppressed", "transcript": clean}

    def format_acknowledgment(self, task_name: str = "") -> str:
        """Generate rapid immediate spoken acknowledgment."""
        return "On it."

    def build_spoken_confirmation(
        self,
        tier: str,
        action: str,
        target: str = "",
        details: dict[str, Any] | None = None,
    ) -> str:
        """Generate clear spoken confirmation prompt with exact action readback."""
        clean_action = action.replace("_", " ").strip()
        details = details or {}

        if "whatsapp" in clean_action.lower():
            recipient = details.get("recipient") or target or "the recipient"
            phone = details.get("phone") or ""
            msg = details.get("message") or ""
            phone_part = f" at {phone}" if phone else ""
            msg_part = f" saying: '{msg[:60]}'" if msg else ""
            prompt = f"Confirm action: send WhatsApp message to {recipient}{phone_part}{msg_part}? Say yes to approve or no to cancel."
        elif "delete" in clean_action.lower() or "recycle" in clean_action.lower():
            path_part = f" '{target}'" if target else " the file"
            prompt = f"Confirm destructive action: delete file and move{path_part} to the Windows Recycle Bin? Say yes to approve or no to cancel."
        else:
            target_clause = f" for {target}" if target else ""
            prompt = f"Confirm: do you want me to {clean_action}{target_clause}? Say yes to approve or no to cancel."

        self.pending_confirmation = {
            "tier": tier,
            "action": action,
            "target": target,
            "details": details,
            "prompt": prompt,
        }
        return prompt

    def evaluate_spoken_response(self, transcript: str) -> str:
        """Evaluate user's spoken answer to a confirmation prompt with strict echo gating.

        Returns 'approved', 'denied', 'echo_gated', or 'ambiguous'.
        JARVIS's own speech can NEVER approve an action.
        """
        if not self.pending_confirmation:
            return "none"

        # Echo gating: if JARVIS is actively speaking, or recently finished, reject
        if self.is_jarvis_speaking:
            logger.warning(
                "Spoken confirmation rejected: echo gate blocked while JARVIS is actively speaking"
            )
            return "echo_gated"

        time_since_tts = time.monotonic() - self.last_tts_finish_time
        if time_since_tts < self.echo_cooldown_seconds:
            logger.warning(
                "Spoken confirmation rejected: echo gate active (elapsed %.2fs < %.2fs cooldown)",
                time_since_tts,
                self.echo_cooldown_seconds,
            )
            return "echo_gated"

        lower = transcript.lower().strip()
        affirmatives = [
            "yes",
            "yeah",
            "yep",
            "confirm",
            "proceed",
            "go ahead",
            "do it",
            "approved",
            "sure",
            "okay",
        ]
        negatives = [
            "no",
            "nope",
            "cancel",
            "stop",
            "abort",
            "don't",
            "do not",
            "never mind",
            "halt",
        ]

        for aff in affirmatives:
            if aff in lower:
                self.pending_confirmation = None
                return "approved"

        for neg in negatives:
            if neg in lower:
                self.pending_confirmation = None
                return "denied"

        return "ambiguous"


voice_coordinator = VoiceDialogueCoordinator()
