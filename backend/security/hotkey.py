"""OS-level global hotkey registration and physical user intervention detection for Windows."""

import ctypes
import sys
import threading
import time
from collections.abc import Callable

from backend.core.logging import get_logger
from backend.security.banner import banner_controller
from backend.security.kill_switch import kill_switch

logger = get_logger("security.hotkey")

# Win32 Constants
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
VK_K = 0x4B
WM_HOTKEY = 0x0312
HOTKEY_ID = 101


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwTime", ctypes.c_uint),
    ]


class GlobalHotkeyManager:
    """Manages Windows OS-level RegisterHotKey thread and physical user input detection."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._registered = False
        self._last_jarvis_input_time = 0.0
        self.on_emergency_stop_callbacks: list[Callable[[], None]] = []

    def get_last_physical_input_time_ms(self) -> int:
        """Query Win32 GetLastInputInfo to determine tick count of last user input event."""
        if sys.platform != "win32":
            return 0
        try:
            lii = LASTINPUTINFO()
            lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
            if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
                return int(lii.dwTime)
        except Exception as e:
            logger.debug("Failed querying GetLastInputInfo: %s", e)
        return 0

    def record_jarvis_input_sent(self) -> None:
        """Mark timestamp when JARVIS executes a synthetic mouse or keyboard action."""
        self._last_jarvis_input_time = time.time()

    def is_physical_user_active(self, threshold_ms: int = 500) -> bool:
        """Check if physical human mouse/keyboard interaction occurred outside JARVIS input."""
        if sys.platform != "win32":
            return False
        # If JARVIS injected input within the last 200ms, ignore
        if (time.time() - self._last_jarvis_input_time) < 0.20:
            return False

        last_input_tick = self.get_last_physical_input_time_ms()
        current_tick = ctypes.windll.kernel32.GetTickCount()
        elapsed_since_input = (current_tick - last_input_tick) & 0xFFFFFFFF
        return bool(elapsed_since_input < threshold_ms)

    def trigger_emergency_stop(self, reason: str = "Emergency stop triggered") -> None:
        """Halt all active automations, hide banner, stop audio, and trip kill switch."""
        logger.warning("GLOBAL EMERGENCY STOP ACTIVATED: %s", reason)
        kill_switch.halt(reason)
        banner_controller.hide()

        # Run registered callbacks
        for cb in self.on_emergency_stop_callbacks:
            try:
                cb()
            except Exception as e:
                logger.error("Error executing emergency stop callback: %s", e)

    def _hotkey_thread_loop(self) -> None:
        """Background thread holding Win32 message pump for WM_HOTKEY."""
        if sys.platform != "win32":
            logger.info("RegisterHotKey skipped: non-Windows platform.")
            return

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        # Register Ctrl+Alt+Shift+K
        mods = MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_NOREPEAT
        success = user32.RegisterHotKey(None, HOTKEY_ID, mods, VK_K)
        if not success:
            err = kernel32.GetLastError()
            logger.error(
                "Failed to register OS global hotkey Ctrl+Alt+Shift+K (Win32 Error: %d). Hotkey may be in use.",
                err,
            )
            self._registered = False
            return

        self._registered = True
        logger.info("Successfully registered OS-level global emergency hotkey: Ctrl+Alt+Shift+K")

        try:
            from ctypes import wintypes

            msg = wintypes.MSG()
            while not self._stop_event.is_set():
                # PeekMessage / GetMessage pump
                if (
                    user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1)
                    and msg.message == WM_HOTKEY
                    and msg.wParam == HOTKEY_ID
                ):
                    self.trigger_emergency_stop("Global hotkey Ctrl+Alt+Shift+K detected")
                time.sleep(0.05)
        finally:
            user32.UnregisterHotKey(None, HOTKEY_ID)
            self._registered = False
            logger.info("Unregistered OS-level global emergency hotkey.")

    def start(self) -> bool:
        """Start global hotkey listener in background thread."""
        if self._thread and self._thread.is_alive():
            return self._registered

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._hotkey_thread_loop, daemon=True, name="jarvis-hotkey"
        )
        self._thread.start()
        time.sleep(0.15)
        return self._registered

    def stop(self) -> None:
        """Stop global hotkey listener."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None


global_hotkey_manager = GlobalHotkeyManager()
