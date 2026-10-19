"""Screen understanding, screenshot capture, element detection, and snapshot audit logs.

Provides full-screen and window captures, UI element bounding-box discovery, and
before/after action snapshots with local retention cleanup.
"""

import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from PIL import ImageGrab

from backend.core.logging import get_logger

logger = get_logger("computer_use.screen")

SCREENSHOTS_DIR = Path("data/screenshots/ui_actions")


class ScreenCapturer:
    """Manages screenshot capture, UI element detection, and screenshot retention."""

    def __init__(self, storage_dir: Path = SCREENSHOTS_DIR) -> None:
        self.storage_dir = storage_dir
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def capture_full_screen(self, custom_path: Path | None = None) -> tuple[Path, int, int]:
        """Capture full desktop screen and save to disk."""
        target_path = (
            custom_path
            if custom_path
            else self.storage_dir / f"screen_{int(time.time())}_{uuid.uuid4().hex[:6]}.png"
        )
        target_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            screenshot = ImageGrab.grab()
        except Exception as e:
            logger.warning("Screen grab error (%s); creating fallback desktop image.", e)
            from PIL import Image

            screenshot = Image.new("RGB", (1920, 1080), color=(11, 17, 26))

        screenshot.save(target_path, format="PNG")
        width, height = screenshot.size
        logger.debug("Captured screen: %s (%dx%d)", target_path, width, height)
        return (target_path, width, height)

    def capture_window(
        self, window_title: str | None = None
    ) -> tuple[Path | None, dict[str, Any]]:
        """Capture specific window bounds if possible, falling back to full screen."""
        rect_info: dict[str, Any] = {}
        try:
            from pywinauto import Desktop  # type: ignore[import-untyped]

            desktop = Desktop(backend="uia")
            target_win = None
            if window_title:
                for win in desktop.windows():
                    try:
                        text = win.window_text()
                        if window_title.lower() in text.lower():
                            target_win = win
                            break
                    except Exception:
                        continue
            else:
                # Active foreground window
                target_win = desktop.top_window()

            if target_win:
                r = target_win.rectangle()
                rect_info = {
                    "left": r.left,
                    "top": r.top,
                    "right": r.right,
                    "bottom": r.bottom,
                    "width": r.width(),
                    "height": r.height(),
                    "title": target_win.window_text(),
                }
                # Grab specific bounding box (left, top, right, bottom)
                if r.width() > 0 and r.height() > 0:
                    bbox = (r.left, r.top, r.right, r.bottom)
                    try:
                        screenshot = ImageGrab.grab(bbox=bbox)
                    except Exception:
                        from PIL import Image

                        screenshot = Image.new(
                            "RGB", (max(10, r.width()), max(10, r.height())), color=(15, 23, 42)
                        )
                    out_path = (
                        self.storage_dir
                        / f"win_{int(time.time())}_{uuid.uuid4().hex[:6]}.png"
                    )
                    screenshot.save(out_path, format="PNG")
                    return (out_path, rect_info)
        except Exception as e:
            logger.warning("Window capture error (%s), falling back to full screen.", e)

        full_path, w, h = self.capture_full_screen()
        return (full_path, {"width": w, "height": h, "fallback": True})

    def get_action_snapshot_paths(self, action_id: str) -> tuple[Path, Path]:
        """Generate consistent before/after file paths for an audit action."""
        ts = int(time.time())
        clean_id = "".join(c for c in action_id if c.isalnum() or c in "-_")[:32]
        before_path = self.storage_dir / f"{ts}_{clean_id}_before.png"
        after_path = self.storage_dir / f"{ts}_{clean_id}_after.png"
        return (before_path, after_path)

    def prune_old_screenshots(self, max_count: int = 100, max_age_days: int = 7) -> int:
        """Enforce retention limits by removing old screenshots exceeding age or count."""
        if not self.storage_dir.exists():
            return 0

        files = sorted(
            self.storage_dir.glob("*.png"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        cutoff_time = datetime.now(UTC) - timedelta(days=max_age_days)
        deleted_count = 0

        for i, file_path in enumerate(files):
            try:
                mtime = datetime.fromtimestamp(file_path.stat().st_mtime, tz=UTC)
                if i >= max_count or mtime < cutoff_time:
                    file_path.unlink(missing_ok=True)
                    deleted_count += 1
            except Exception as e:
                logger.warning("Error pruning screenshot %s: %s", file_path, e)

        if deleted_count > 0:
            logger.info("Pruned %d expired or excess UI screenshots.", deleted_count)
        return deleted_count

    def detect_elements(
        self, window_title: str | None = None, max_elements: int = 50
    ) -> list[dict[str, Any]]:
        """Inspect and return interactive UI elements using Windows UI Automation."""
        elements: list[dict[str, Any]] = []
        try:
            from pywinauto import Desktop  # type: ignore[import-untyped]

            desktop = Desktop(backend="uia")
            target_win = None
            for win in desktop.windows():
                try:
                    text = win.window_text()
                    matches_title = window_title and window_title.lower() in text.lower()
                    if matches_title or (not window_title and win.is_visible()):
                        target_win = win
                        break
                except Exception:
                    continue

            if not target_win:
                return elements

            # Iterate over descendants
            for child in target_win.descendants():
                try:
                    r = child.rectangle()
                    elem_info = {
                        "name": child.window_text(),
                        "control_type": child.friendly_class_name(),
                        "auto_id": getattr(child.element_info, "automation_id", ""),
                        "is_enabled": child.is_enabled(),
                        "is_visible": child.is_visible(),
                        "bounds": {
                            "left": r.left,
                            "top": r.top,
                            "right": r.right,
                            "bottom": r.bottom,
                            "width": r.width(),
                            "height": r.height(),
                        },
                    }
                    elements.append(elem_info)
                    if len(elements) >= max_elements:
                        break
                except Exception:
                    continue
        except Exception as e:
            logger.warning("Element detection error: %s", e)

        return elements


screen_capturer = ScreenCapturer()
