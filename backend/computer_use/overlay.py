"""Computer-use overlay state manager and safety monitor.

Tracks whether JARVIS is controlling the computer, detects physical user
mouse/keyboard intervention to pause immediately, and handles one-key emergency stop.
"""

import ctypes
from typing import Any

from backend.core.events import Event, event_bus
from backend.core.logging import get_logger
from backend.security.kill_switch import kill_switch_manager

logger = get_logger("computer_use.overlay")


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class OverlayManager:
    """Manages HUD control overlay state and monitors user intervention."""

    def __init__(self, movement_threshold_px: int = 20) -> None:
        self.movement_threshold_px = movement_threshold_px
        self.is_controlling = False
        self.active_action: str | None = None
        self.last_pos: tuple[int, int] | None = None
        self.interrupted_by_user = False
        self.paused = False

    def get_cursor_pos(self) -> tuple[int, int]:
        """Read current Windows cursor position using standard Win32 API."""
        try:
            pt = POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            return (int(pt.x), int(pt.y))
        except Exception:
            return (0, 0)

    async def start_control(self, action_name: str, target_desc: str = "") -> None:
        """Indicate that JARVIS is initiating active computer control."""
        if kill_switch_manager.is_halted:
            logger.warning("Cannot start computer control: Kill switch is active.")
            return

        self.is_controlling = True
        self.paused = False
        self.interrupted_by_user = False
        self.active_action = action_name
        self.last_pos = self.get_cursor_pos()

        logger.info("Computer control started: action='%s', target='%s'", action_name, target_desc)
        await event_bus.publish(
            Event(
                name="computer_use:started",
                payload={
                    "active": True,
                    "action": action_name,
                    "target": target_desc,
                    "message": (
                        "JARVIS is controlling your computer "
                        "(Touch mouse or press Esc to stop)"
                    ),
                },
            )
        )

    def record_controlled_mouse_pos(self, x: int, y: int) -> None:
        """Update last expected cursor position so JARVIS's own movements
        don't trip intervention.
        """
        self.last_pos = (x, y)

    async def check_user_intervention(self) -> bool:
        """Check if user moved physical mouse or pressed emergency stop.

        Returns True if intervention detected and automation was paused.
        """
        if not self.is_controlling:
            return False

        if kill_switch_manager.is_halted:
            await self.emergency_stop("Kill switch activated.")
            return True

        if self.last_pos is None:
            self.last_pos = self.get_cursor_pos()
            return False

        curr_x, curr_y = self.get_cursor_pos()
        last_x, last_y = self.last_pos
        distance_sq = (curr_x - last_x) ** 2 + (curr_y - last_y) ** 2

        if distance_sq > (self.movement_threshold_px**2):
            self.is_controlling = False
            self.interrupted_by_user = True
            self.paused = True
            logger.warning(
                "User intervention detected (cursor moved from %s to %s). "
                "Pausing computer control.",
                (last_x, last_y),
                (curr_x, curr_y),
            )
            await event_bus.publish(
                Event(
                    name="computer_use:paused",
                    payload={
                        "reason": "user_mouse_movement",
                        "message": "Computer control paused: user mouse movement detected.",
                    },
                )
            )
            return True

        return False

    async def stop_control(self) -> None:
        """Normal completion of computer control."""
        self.is_controlling = False
        self.active_action = None
        self.interrupted_by_user = False
        logger.info("Computer control stopped normally.")
        await event_bus.publish(
            Event(
                name="computer_use:stopped",
                payload={"active": False, "message": "JARVIS computer control completed."},
            )
        )

    async def emergency_stop(self, reason: str = "User Emergency Stop") -> None:
        """Immediate halt triggered by user or kill switch."""
        self.is_controlling = False
        self.active_action = None
        self.paused = True
        kill_switch_manager.halt(f"Computer-use emergency stop: {reason}")
        logger.warning("Computer control emergency stop triggered: %s", reason)
        await event_bus.publish(
            Event(
                name="computer_use:emergency_stop",
                payload={
                    "active": False,
                    "reason": reason,
                    "message": f"EMERGENCY STOP: {reason}",
                },
            )
        )

    def get_status(self) -> dict[str, Any]:
        """Return current overlay telemetry dictionary."""
        return {
            "is_controlling": self.is_controlling,
            "paused": self.paused,
            "interrupted_by_user": self.interrupted_by_user,
            "active_action": self.active_action,
            "cursor_pos": self.get_cursor_pos(),
        }


overlay_manager = OverlayManager()
