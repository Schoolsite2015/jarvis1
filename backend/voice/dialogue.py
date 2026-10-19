"""Voice Dialogue & Barge-In coordinator with spoken confirmations."""

from typing import Any

from backend.core.logging import get_logger
from backend.voice.tts import tts_manager

logger = get_logger("voice.dialogue")


class VoiceDialogueCoordinator:
    """Coordinates hands-free conversational loops, barge-in, and spoken confirmations."""

    def __init__(self) -> None:
        self.is_jarvis_speaking: bool = False
        self.pending_confirmation: dict[str, Any] | None = None

    def on_tts_start(self, session_id: str) -> None:
        """Mark JARVIS as actively speaking."""
        self.is_jarvis_speaking = True

    def on_tts_finish(self, session_id: str) -> None:
        """Mark JARVIS as finished speaking."""
        self.is_jarvis_speaking = False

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

    def format_acknowledgment(self, task_name: str = "") -> str:
        """Generate rapid immediate spoken acknowledgment."""
        return "On it."

    def build_spoken_confirmation(self, tier: str, action: str, target: str = "") -> str:
        """Generate clear spoken confirmation prompt with exact action readback."""
        clean_action = action.replace("_", " ").strip()
        target_clause = f" for {target}" if target else ""
        prompt = f"Confirm: do you want me to {clean_action}{target_clause}?"
        self.pending_confirmation = {
            "tier": tier,
            "action": action,
            "target": target,
            "prompt": prompt,
        }
        return prompt

    def evaluate_spoken_response(self, transcript: str) -> str:
        """Evaluate user's spoken answer to a confirmation prompt.

        Returns 'approved', 'denied', or 'ambiguous'.
        """
        if not self.pending_confirmation:
            return "none"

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
