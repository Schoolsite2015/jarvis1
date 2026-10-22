"""Windows desktop window manager adapter.

Provides structured window state control (list, focus, minimize, maximize,
snap left/right, close) via Win32 API and pywinauto with security checks.
"""

import ctypes
from typing import Any, Literal

from backend.core.logging import get_logger
from backend.operator.adapters.secure_blocklist import assert_safe_target

logger = get_logger("operator.window_manager")

# Windows constants
SW_MINIMIZE = 6
SW_MAXIMIZE = 3
SW_RESTORE = 9


class WindowManagerAdapter:
    """Controls visible desktop application windows safely."""

    def __init__(self) -> None:
        self._backend = "uia"

    def list_open_windows(self) -> list[dict[str, Any]]:
        """List visible top-level desktop windows."""
        from pywinauto import Desktop

        results = []
        try:
            d = Desktop(backend=self._backend)
            for w in d.windows():
                try:
                    title = w.window_text()
                    if title and w.is_visible():
                        r = w.rectangle()
                        results.append(
                            {
                                "title": title,
                                "handle": w.handle,
                                "process_id": w.process_id(),
                                "bounds": {
                                    "left": r.left,
                                    "top": r.top,
                                    "width": r.width(),
                                    "height": r.height(),
                                },
                            }
                        )
                except Exception:
                    continue
        except Exception as e:
            logger.error("Failed to list desktop windows: %s", e)
        return results

    def find_window_by_app_or_title(self, query: str) -> Any:
        """Find top-level visible window matching substring query."""
        from pywinauto import Desktop

        clean_q = query.strip().lower()
        d = Desktop(backend=self._backend)
        for w in d.windows():
            try:
                title = w.window_text()
                if clean_q in title.lower() and w.is_visible():
                    return w
            except Exception:
                continue
        return None

    def execute_window_action(
        self,
        action: Literal["focus", "minimize", "maximize", "snap_left", "snap_right", "close"],
        app_or_title: str | None = None,
    ) -> dict[str, Any]:
        """Perform verified window manipulation."""
        target_win = None
        if app_or_title:
            target_win = self.find_window_by_app_or_title(app_or_title)

        if not target_win:
            # Use active foreground window if none specified
            from pywinauto import Desktop
            d = Desktop(backend=self._backend)
            windows = [w for w in d.windows() if w.is_visible() and w.window_text()]
            if windows:
                target_win = windows[0]

        if not target_win:
            return {"success": False, "error": f"No active window found matching '{app_or_title}'"}

        title = target_win.window_text()
        assert_safe_target(title)

        handle = target_win.handle
        user32 = ctypes.windll.user32

        if action == "focus":
            target_win.set_focus()
            user32.SetForegroundWindow(handle)
            return {"success": True, "action": "focus", "window": title}

        elif action == "minimize":
            user32.ShowWindow(handle, SW_MINIMIZE)
            return {"success": True, "action": "minimize", "window": title}

        elif action == "maximize":
            user32.ShowWindow(handle, SW_MAXIMIZE)
            return {"success": True, "action": "maximize", "window": title}

        elif action == "snap_left":
            target_win.set_focus()
            # Win + Left arrow snaps window to the left half
            target_win.type_keys("{VK_LWIN down}{LEFT}{VK_LWIN up}")
            return {"success": True, "action": "snap_left", "window": title}

        elif action == "snap_right":
            target_win.set_focus()
            # Win + Right arrow snaps window to the right half
            target_win.type_keys("{VK_LWIN down}{RIGHT}{VK_LWIN up}")
            return {"success": True, "action": "snap_right", "window": title}

        elif action == "close":
            # Close window
            target_win.close()
            return {"success": True, "action": "close", "window": title}

        return {"success": False, "error": f"Unknown window action: {action}"}
