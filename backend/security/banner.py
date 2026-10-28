"""Native, always-on-top, frameless on-screen banner window indicating active computer control."""

import queue
import threading
import time
from pathlib import Path
from typing import Any

from backend.core.logging import get_logger
from backend.security.private_mode import shield

logger = get_logger("security.banner")


class NativeBannerController:
    """Controls a native, frameless, always-on-top desktop banner window using Tkinter."""

    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._cmd_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._is_active = False
        self._root: Any = None
        self._ready_event = threading.Event()

    def _gui_thread_loop(self) -> None:
        """Run dedicated Tkinter event loop in a background thread."""
        try:
            import tkinter as tk
        except ImportError as e:
            logger.warning("Tkinter not available for native banner: %s", e)
            self._ready_event.set()
            return

        root = tk.Tk()
        self._root = root
        root.title("JARVIS Remote Control Indicator")
        root.overrideredirect(True)  # Frameless
        root.attributes("-topmost", True)  # Always on top

        # Cinematic styling
        bg_color = "#0B111A"
        border_color = "#00E5FF"
        text_color = "#EAF4FF"

        screen_width = root.winfo_screenwidth()
        banner_width = 720
        banner_height = 44
        pos_x = (screen_width - banner_width) // 2
        pos_y = 12

        root.geometry(f"{banner_width}x{banner_height}+{pos_x}+{pos_y}")
        root.configure(bg=border_color)

        inner_frame = tk.Frame(root, bg=bg_color)
        inner_frame.place(x=2, y=2, width=banner_width - 4, height=banner_height - 4)

        icon_label = tk.Label(
            inner_frame,
            text="⚡ [ACTIVE CONTROL]",
            font=("Space Grotesk", 10, "bold"),
            bg=bg_color,
            fg="#FF3048",
        )
        icon_label.pack(side=tk.LEFT, padx=(16, 8))

        text_label = tk.Label(
            inner_frame,
            text="JARVIS is controlling your computer — press Ctrl+Alt+Shift+K to emergency stop",
            font=("JetBrains Mono", 10, "bold"),
            bg=bg_color,
            fg=text_color,
        )
        text_label.pack(side=tk.LEFT, padx=4)

        root.withdraw()  # Start hidden
        self._ready_event.set()

        def check_queue() -> None:
            try:
                while not self._cmd_queue.empty():
                    cmd, arg = self._cmd_queue.get_nowait()
                    if cmd == "show":
                        if arg:
                            text_label.config(text=arg)
                        root.deiconify()
                        root.attributes("-topmost", True)
                        root.lift()
                    elif cmd == "hide":
                        root.withdraw()
                    elif cmd == "quit":
                        root.destroy()
                        return
            except Exception as e:
                logger.warning("Banner queue processing error: %s", e)
            root.after(50, check_queue)

        root.after(50, check_queue)
        root.mainloop()

    def start(self) -> None:
        """Start the background GUI thread if not already running."""
        if self._thread and self._thread.is_alive():
            return
        self._ready_event.clear()
        self._thread = threading.Thread(
            target=self._gui_thread_loop, daemon=True, name="jarvis-banner"
        )
        self._thread.start()
        self._ready_event.wait(timeout=3.0)

    def show(self, message: str | None = None) -> None:
        """Display the native top-of-screen control banner."""
        self.start()
        self._is_active = True
        self._cmd_queue.put(("show", message))
        logger.info("Native on-screen control banner displayed.")

    def hide(self) -> None:
        """Hide the banner window."""
        if self._is_active:
            self._is_active = False
            self._cmd_queue.put(("hide", None))
            logger.info("Native on-screen control banner hidden.")

    @shield(None)
    def capture_banner_screenshot(self, output_path: Path) -> Path | None:
        """Show banner, capture screenshot to output_path, and return path."""
        self.show()
        time.sleep(0.4)
        try:
            from PIL import ImageGrab

            img = ImageGrab.grab()
            output_path.parent.mkdir(parents=True, exist_ok=True)
            img.save(output_path)
            logger.info("Captured banner screenshot to %s", output_path)
            return output_path
        except Exception as e:
            logger.error("Failed capturing banner screenshot: %s", e)
            return None
        finally:
            self.hide()


banner_controller = NativeBannerController()
