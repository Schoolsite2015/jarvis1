"""Windows UI Automation adapter via pywinauto / UIA.

Provides structured desktop application control, window management, and control
interaction without brittle pixel coordinate assumptions.
"""

import os
from typing import Any

from backend.core.logging import get_logger
from backend.security.kill_switch import kill_switch_manager
from backend.security.private_mode import refuse, shield

logger = get_logger("computer_use.uia")


class UIAController:
    """Manages structured interaction with native Windows desktop applications."""

    def __init__(self) -> None:
        self._backend = "uia"

    @shield(refuse)
    def list_windows(self) -> list[dict[str, Any]]:
        """Enumerate visible top-level desktop windows."""
        results: list[dict[str, Any]] = []
        try:
            from pywinauto import Desktop

            # Inventory needs captions/rectangles only. UIA can re-enter our own
            # WebView2 process and block startup; reserve it for explicit control inspection.
            desktop = Desktop(backend="win32")
            for win in desktop.windows():
                try:
                    if win.process_id() == os.getpid():
                        continue
                    title = win.window_text()
                    if title and win.is_visible():
                        r = win.rectangle()
                        results.append(
                            {
                                "title": title,
                                "handle": win.handle,
                                "process_id": win.process_id(),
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
            logger.error("Failed to enumerate desktop windows: %s", e)
        return results

    @shield(refuse)
    def find_window(self, title_substr: str) -> Any:
        """Locate a visible top-level window by case-insensitive title match."""
        try:
            from pywinauto import Desktop

            desktop = Desktop(backend=self._backend)
            for win in desktop.windows():
                try:
                    if title_substr.lower() in win.window_text().lower() and win.is_visible():
                        return win
                except Exception:
                    continue
        except Exception as e:
            logger.warning("Error finding window '%s': %s", title_substr, e)
        return None

    @shield(refuse)
    def focus_window(self, title_substr: str) -> bool:
        """Bring target window to the foreground."""
        if kill_switch_manager.is_halted:
            logger.warning("Focus window rejected: kill switch halted.")
            return False

        win = self.find_window(title_substr)
        if not win:
            logger.warning("Window '%s' not found for focus.", title_substr)
            return False

        try:
            win.set_focus()
            logger.info("Focused window '%s'.", title_substr)
            return True
        except Exception as e:
            logger.error("Failed to focus window '%s': %s", title_substr, e)
            return False

    @shield(refuse)
    def inspect_controls(
        self, title_substr: str, max_depth: int = 3, max_controls: int = 50
    ) -> list[dict[str, Any]]:
        """Inspect control hierarchy of the target window."""
        win = self.find_window(title_substr)
        if not win:
            return []

        controls: list[dict[str, Any]] = []
        try:
            for child in win.descendants(depth=max_depth):
                try:
                    r = child.rectangle()
                    controls.append(
                        {
                            "name": child.window_text(),
                            "control_type": child.friendly_class_name(),
                            "auto_id": getattr(child.element_info, "automation_id", ""),
                            "is_enabled": child.is_enabled(),
                            "bounds": {
                                "left": r.left,
                                "top": r.top,
                                "width": r.width(),
                                "height": r.height(),
                            },
                        }
                    )
                    if len(controls) >= max_controls:
                        break
                except Exception:
                    continue
        except Exception as e:
            logger.warning("Control inspection error for '%s': %s", title_substr, e)
        return controls

    @shield(refuse)
    def click_control(
        self,
        title_substr: str,
        auto_id: str | None = None,
        name: str | None = None,
        control_type: str | None = None,
    ) -> bool:
        """Click a structured UI control inside target window."""
        if kill_switch_manager.is_halted:
            logger.warning("Click control rejected: kill switch halted.")
            return False

        win = self.find_window(title_substr)
        if not win:
            logger.warning("Target window '%s' not found for click.", title_substr)
            return False

        try:
            win.set_focus()
            for child in win.descendants():
                try:
                    match = True
                    if auto_id and getattr(child.element_info, "automation_id", "") != auto_id:
                        match = False
                    if name and name.lower() not in child.window_text().lower():
                        match = False
                    if control_type and control_type.lower() != child.friendly_class_name().lower():
                        match = False

                    if match:
                        if hasattr(child, "click_input"):
                            child.click_input()
                        elif hasattr(child, "invoke"):
                            child.invoke()
                        logger.info("Clicked control (name='%s', auto_id='%s').", name, auto_id)
                        return True
                except Exception:
                    continue
            logger.warning("Control not found in window '%s'.", title_substr)
            return False
        except Exception as e:
            logger.error("Failed to click control in window '%s': %s", title_substr, e)
            return False

    @shield(refuse)
    def set_text(
        self,
        title_substr: str,
        text: str,
        auto_id: str | None = None,
        name: str | None = None,
    ) -> bool:
        """Enter text into a designated input control."""
        if kill_switch_manager.is_halted:
            logger.warning("Set text rejected: kill switch halted.")
            return False

        win = self.find_window(title_substr)
        if not win:
            logger.warning("Target window '%s' not found for text entry.", title_substr)
            return False

        try:
            win.set_focus()
            for child in win.descendants():
                try:
                    match = True
                    if auto_id and getattr(child.element_info, "automation_id", "") != auto_id:
                        match = False
                    if name and name.lower() not in child.window_text().lower():
                        match = False

                    if match and hasattr(child, "set_text"):
                        child.set_text(text)
                        logger.info(
                            "Set text on control '%s' in '%s'.",
                            name or auto_id,
                            title_substr,
                        )
                        return True
                except Exception:
                    continue
            logger.warning("Edit control not found in window '%s'.", title_substr)
            return False
        except Exception as e:
            logger.error("Failed to set text in window '%s': %s", title_substr, e)
            return False

    @shield(refuse)
    def close_window(self, title_substr: str) -> bool:
        """Gracefully close the target window."""
        if kill_switch_manager.is_halted:
            logger.warning("Close window rejected: kill switch halted.")
            return False

        win = self.find_window(title_substr)
        if not win:
            return False

        try:
            win.close()
            logger.info("Closed window '%s'.", title_substr)
            return True
        except Exception as e:
            logger.error("Failed to close window '%s': %s", title_substr, e)
            return False


uia_controller = UIAController()
