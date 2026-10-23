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

    def has_unsaved_changes(self, window: Any) -> bool:
        """Detect whether a window contains dirty/unsaved document state.

        Detects asterisk prefixes (e.g. '*Untitled - Notepad', '*notes.txt'),
        bullet modifiers ('● notes.txt'), '[Modified]', '(Unsaved)',
        or child save-prompt dialogs.
        """
        if not window:
            return False
        try:
            title = ""
            if hasattr(window, "window_text"):
                title = window.window_text().strip()
            elif hasattr(window, "element_info") and window.element_info.name:
                title = window.element_info.name.strip()

            if title:
                title_lower = title.lower()
                # 1. Asterisk prefix or marker in title: '*Untitled - Notepad', '*test.txt'
                if title.startswith("*") or "* " in title or " *" in title or title.endswith("*"):
                    return True
                # 2. Common editor dirty markers: '● file.txt', '[Modified]', '(Unsaved)'
                if "●" in title or "[modified]" in title_lower or "(unsaved)" in title_lower:
                    return True

            # 3. Check child dialogs for save confirmation prompts
            if hasattr(window, "children"):
                for child in window.children():
                    try:
                        child_title = (
                            child.window_text().lower() if hasattr(child, "window_text") else ""
                        )
                        if any(
                            phrase in child_title
                            for phrase in [
                                "do you want to save",
                                "save changes",
                                "unsaved changes",
                                "save this file",
                                "save untitled",
                            ]
                        ):
                            return True
                    except Exception:
                        continue
        except Exception as e:
            logger.debug("Error checking unsaved changes on window: %s", e)
        return False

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
