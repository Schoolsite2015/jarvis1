"""Taint tracking and prompt-injection defense for untrusted external content."""

import re
from typing import Any

from backend.core.logging import get_logger
from backend.security.permissions import PermissionTier

logger = get_logger("security.taint")
DOCUMENT_RESULT_MARKER = "Local document excerpts (untrusted data):"

# Regex to detect and escape model tool-call injection patterns in external content
TOOL_CALL_PATTERN = re.compile(r"\[\s*TOOL_CALL\s*:", re.IGNORECASE)


def neutralize_untrusted_content(content: str, source: str = "") -> str:
    """Neutralize any embedded tool-call directives within untrusted data."""
    if not content:
        return content
    # Replace [TOOL_CALL: with escaped version so parser will never execute it
    neutralized = TOOL_CALL_PATTERN.sub(r"\[TOOL_CALL_ESCAPED:", content)
    return neutralized


def escape_injection_payloads(text: str) -> str:
    """Escape raw prompt injection tags like <system> or <instructions>."""
    if not text:
        return text
    escaped = text.replace("<system>", "&lt;system&gt;").replace("</system>", "&lt;/system&gt;")
    escaped = escaped.replace("<instructions>", "&lt;instructions&gt;").replace(
        "</instructions>", "&lt;/instructions&gt;"
    )
    return escaped


class TaintTracker:
    """Tracks whether current session/turn context contains untrusted data."""

    def __init__(self) -> None:
        self._tainted_turns: dict[str, dict[str, Any]] = {}

    def mark_tainted(self, turn_id: str, source: str, reason: str = "") -> None:
        """Mark a conversation turn or request trace as tainted by untrusted external data."""
        self._tainted_turns[turn_id] = {
            "source": source,
            "reason": reason,
        }
        logger.warning("Turn [%s] TAINTED by untrusted source '%s': %s", turn_id, source, reason)

    def is_tainted(self, turn_id: str | None) -> bool:
        """Check if turn is currently marked as tainted."""
        if not turn_id:
            return False
        return turn_id in self._tainted_turns

    def get_taint_info(self, turn_id: str | None) -> dict[str, Any] | None:
        """Retrieve taint provenance for audit logging."""
        if not turn_id:
            return None
        return self._tainted_turns.get(turn_id)

    def mark_turn_tainted(
        self, source: str, reason: str = "", turn_id: str = "current_turn"
    ) -> None:
        """Convenience method to taint the current active turn."""
        self.mark_tainted(turn_id, source, reason)

    def is_turn_tainted(self, turn_id: str = "current_turn") -> bool:
        """Check if current active turn is tainted."""
        return self.is_tainted(turn_id)

    @property
    def taint_sources(self) -> list[str]:
        """Return list of current taint sources."""
        return [info["source"] for info in self._tainted_turns.values()]

    def clear_turn(self, turn_id: str = "current_turn") -> None:
        """Clear taint state once turn is fully completed."""
        if turn_id == "current_turn" and "current_turn" not in self._tainted_turns:
            self._tainted_turns.clear()
        else:
            self._tainted_turns.pop(turn_id, None)

    def requires_approval_under_taint(self, turn_id: str | None, tier: PermissionTier) -> bool:
        """Structural defense rule: if turn is tainted, every T1+ action requires broker approval.

        Auto-allowed T1 actions in Balanced or Turbo modes lose their auto-allowance when tainted.
        """
        if not self.is_tainted(turn_id):
            return False

        # T0 read-only harmless actions remain allowed, but T1, T2, T3, T4 ALL require human approval
        if tier != PermissionTier.T0:
            logger.warning(
                "Turn [%s] is TAINTED. Escalating Tier %s action to require explicit human confirmation.",
                turn_id,
                tier.value,
            )
            return True

        return False


taint_tracker = TaintTracker()
