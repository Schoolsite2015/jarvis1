"""Direct OS input simulation (mouse & keyboard) — Tier 4 LAST RESORT.

Only invoked when API/CLI, Windows UI Automation, and browser automation cannot
interact with the target surface.
Enforces safety checks before every stroke and integrates with user intervention detection.
"""

import time
from typing import Any

from backend.computer_use.overlay import overlay_manager
from backend.core.logging import get_logger
from backend.security.kill_switch import kill_switch_manager

logger = get_logger("computer_use.direct_input")


class DirectInputController:
    """Simulates keyboard and mouse actions as a last-resort fallback."""

    def __init__(self) -> None:
        self._init_pyautogui()

    def _init_pyautogui(self) -> None:
        try:
            import pyautogui  # type: ignore[import-untyped]

            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0.05
            self._pyautogui = pyautogui
        except Exception as e:
            logger.warning("PyAutoGUI initialization note: %s", e)
            self._pyautogui = None

    async def _safety_check(self) -> bool:
        """Perform pre-input safety checks against kill switch and user touch."""
        if kill_switch_manager.is_halted:
            logger.warning("Direct input rejected: Kill switch is halted.")
            return False

        if await overlay_manager.check_user_intervention():
            logger.warning("Direct input rejected: User physical intervention detected.")
            return False

        return True

    async def mouse_move(self, x: int, y: int, duration: float = 0.1) -> bool:
        """Move cursor smoothly to target coordinates."""
        if not await self._safety_check():
            return False

        try:
            overlay_manager.record_controlled_mouse_pos(x, y)
            if self._pyautogui:
                self._pyautogui.moveTo(x, y, duration=duration)
            else:
                import ctypes

                ctypes.windll.user32.SetCursorPos(x, y)
            return True
        except Exception as e:
            logger.error("Failed to move mouse to (%d, %d): %s", x, y, e)
            return False

    async def mouse_click(
        self, x: int, y: int, button: str = "left", clicks: int = 1
    ) -> bool:
        """Move and click at target coordinates."""
        if not await self._safety_check():
            return False

        try:
            overlay_manager.record_controlled_mouse_pos(x, y)
            if self._pyautogui:
                self._pyautogui.click(x=x, y=y, button=button, clicks=clicks)
            else:
                import ctypes

                ctypes.windll.user32.SetCursorPos(x, y)
                time.sleep(0.05)
                # Left click: MOUSEEVENTF_LEFTDOWN = 0x0002, MOUSEEVENTF_LEFTUP = 0x0004
                flags = 0x0002 | 0x0004 if button == "left" else 0x0008 | 0x0010
                ctypes.windll.user32.mouse_event(flags, 0, 0, 0, 0)
            return True
        except Exception as e:
            logger.error("Failed to click mouse at (%d, %d): %s", x, y, e)
            return False

    async def type_text(self, text: str, interval: float = 0.02) -> bool:
        """Type text string with realistic keystroke delay."""
        if not await self._safety_check():
            return False

        try:
            if self._pyautogui:
                self._pyautogui.write(text, interval=interval)
            else:
                from pywinauto.keyboard import send_keys  # type: ignore[import-untyped]

                send_keys(text)
            return True
        except Exception as e:
            logger.error("Failed to type text: %s", e)
            return False

    async def press_key(self, key: str) -> bool:
        """Press a single key (e.g., 'enter', 'tab', 'esc')."""
        if not await self._safety_check():
            return False

        try:
            if self._pyautogui:
                self._pyautogui.press(key)
            else:
                from pywinauto.keyboard import send_keys  # type: ignore[import-untyped]

                send_keys(f"{{{key}}}")
            return True
        except Exception as e:
            logger.error("Failed to press key '%s': %s", key, e)
            return False

    async def hotkey(self, *keys: str) -> bool:
        """Execute hotkey combination (e.g. 'ctrl', 'c')."""
        if not await self._safety_check():
            return False

        try:
            if self._pyautogui:
                self._pyautogui.hotkey(*keys)
            return True
        except Exception as e:
            logger.error("Failed to execute hotkey %s: %s", keys, e)
            return False

    def get_status(self) -> dict[str, Any]:
        """Return direct input engine status."""
        return {
            "driver": "pyautogui" if self._pyautogui else "ctypes",
            "failsafe_enabled": getattr(self._pyautogui, "FAILSAFE", True),
            "tier": "Tier 4 (Last Resort)",
        }


direct_input_controller = DirectInputController()
