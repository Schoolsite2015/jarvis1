"""WebView2 desktop host. No development servers, embedded secrets, or elevation."""

import contextlib
import functools
import hmac
import http.server
import json
import logging
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[2]
logger = logging.getLogger("jarvis.desktop")


class AssetServer(http.server.ThreadingHTTPServer):
    """Per-launch capability authentication for every dashboard asset request."""

    def __init__(self, address: tuple[str, int], handler: Any) -> None:
        self.ui_capability = secrets.token_urlsafe(32)
        super().__init__(address, handler)


class AssetHandler(http.server.SimpleHTTPRequestHandler):
    """Serve only built application assets; never source, configuration, or secrets."""

    def validate_request(self) -> bool:
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":  # type: ignore[attr-defined]
            self.send_error(403)
            return False
        path = unquote(urlsplit(self.path).path)
        capability = getattr(self.server, "ui_capability", "")
        if path.startswith("/_launch/") and capability and hmac.compare_digest(path.removeprefix("/_launch/"), capability):
            self.send_response(303)
            self.send_header("Set-Cookie", f"jarvis_ui={capability}; HttpOnly; SameSite=Strict; Path=/")
            self.send_header("Location", "/index.html?desktop=1")
            self.end_headers()
            return False
        try:
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
            provided = cookies["jarvis_ui"].value if "jarvis_ui" in cookies else ""
        except Exception:
            provided = ""
        if not capability or not hmac.compare_digest(provided, capability):
            self.send_error(401)
            return False
        target = (Path(self.directory) / path.lstrip("/")).resolve()
        root = Path(self.directory).resolve()
        if not target.is_relative_to(root) or ".." in Path(path).parts:
            self.send_error(403)
            return False
        if target.is_dir() and path != "/":
            self.send_error(404)
            return False
        return True

    def do_GET(self) -> None:
        if not self.validate_request():
            return
        super().do_GET()

    def do_HEAD(self) -> None:
        if self.validate_request():
            super().do_HEAD()

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        safe_args = tuple(re.sub(r"/_launch/[^ ?]+", "/_launch/[REDACTED]", str(value)) for value in args)
        logger.debug("Asset: " + format, *safe_args)


class DesktopBridge:
    """Small read-only bridge, scoped to the exact local dashboard document."""

    def __init__(self, origin: str, api_url: str, token: str) -> None:
        self._origin = origin
        self._api_url = api_url
        self._token = token
        self._window: Any = None

    def get_bootstrap(self) -> dict[str, Any]:
        if self._window is None:
            raise RuntimeError("Desktop window unavailable")
        current = self._window.get_current_url() or ""
        parsed = urlsplit(current)
        if f"{parsed.scheme}://{parsed.netloc}" != self._origin or parsed.path not in ("/", "/index.html"):
            raise PermissionError("Desktop bridge is restricted to the local JARVIS dashboard")
        return {"api_url": self._api_url, "session_token": self._token, "desktop": True}


class DesktopRuntime:
    def __init__(self) -> None:
        self._backend: Any = None
        self._backend_thread: threading.Thread | None = None
        self._assets: http.server.ThreadingHTTPServer | None = None
        self._tray: Any = None
        self._ollama: subprocess.Popen[bytes] | None = None
        self._lock_socket: socket.socket | None = None
        self._stopping = threading.Event()
        self._wifi: Any = None

    def start_ollama(self) -> None:
        try:
            httpx.get("http://127.0.0.1:11434/api/version", timeout=1).raise_for_status()
            return
        except httpx.HTTPError:
            pass
        executable = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"
        if not executable.is_file():
            logger.warning("Ollama unavailable; local tools remain available")
            return
        environment = os.environ.copy()
        environment.update(OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="1")
        self._ollama = subprocess.Popen(
            [str(executable), "serve"], env=environment,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        for _ in range(30):
            try:
                httpx.get("http://127.0.0.1:11434/api/version", timeout=0.5).raise_for_status()
                logger.info("Local Ollama ready")
                return
            except httpx.HTTPError:
                time.sleep(0.2)
        logger.warning("Ollama did not become ready; dashboard will report unavailable")

    def start_backend(self, api_url: str, token: str, port: int) -> None:
        try:
            response = httpx.get(api_url + "/status", headers={"Authorization": f"Bearer {token}"}, timeout=3)
            if response.status_code == 200 and "subsystems" in response.json():
                logger.info("Reusing authenticated JARVIS backend")
                return
        except (httpx.HTTPError, ValueError):
            pass
        import uvicorn

        from backend.api.app import app

        self._backend = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="info"))
        self._backend_thread = threading.Thread(target=self._backend.run, daemon=True, name="jarvis-core")
        self._backend_thread.start()
        for _ in range(100):
            if self._backend.started:
                logger.info("Authenticated backend ready")
                return
            if not self._backend_thread.is_alive():
                raise RuntimeError("Backend failed to start. Check desktop.log; the port may be occupied.")
            time.sleep(0.1)
        raise RuntimeError("Backend startup timed out. Check desktop.log.")

    def stop(self) -> None:
        self._stopping.set()
        if self._wifi:
            self._wifi.stop()
        if self._tray:
            self._tray.stop()
        if self._assets:
            self._assets.shutdown()
            self._assets.server_close()
        if self._backend:
            self._backend.should_exit = True
        if self._backend_thread:
            self._backend_thread.join(timeout=8)
        # Ollama can serve other local applications after JARVIS closes. Leave it available.
        if self._lock_socket:
            self._lock_socket.close()

    def supervise_backend(self, api_url: str, token: str, port: int) -> None:
        """Bounded recovery for a failed owned listener; never terminate other processes."""
        failures = 0
        restarts = 0
        while not self._stopping.wait(3):
            try:
                httpx.get(api_url + "/health", timeout=2).raise_for_status()
                failures = 0
            except httpx.HTTPError:
                failures += 1
            if failures < 3:
                continue
            if restarts >= 2:
                logger.error("Backend unavailable after two recovery attempts; restart JARVIS manually")
                return
            logger.warning("Backend listener unavailable; attempting bounded graceful recovery")
            if self._backend:
                self._backend.should_exit = True
            if self._backend_thread:
                self._backend_thread.join(timeout=8)
                if self._backend_thread.is_alive():
                    logger.error("Backend did not stop gracefully; automatic recovery halted")
                    return
            restarts += 1
            try:
                self.start_backend(api_url, token, port)
                failures = 0
            except RuntimeError:
                logger.exception("Backend recovery failed")

    def run(self) -> None:
        import webview

        from backend.core.config import get_settings

        os.chdir(ROOT)
        dist = ROOT / "frontend/dist"
        if not (dist / "index.html").is_file():
            raise RuntimeError("Dashboard build missing. Run scripts/build-desktop.ps1 first.")
        settings = get_settings()
        token = settings.security.session_token
        api_url = f"http://127.0.0.1:{settings.server.port}"
        # An exclusive local listener prevents duplicate desktop runtimes.
        self._lock_socket = socket.socket()
        if sys.platform == "win32":
            self._lock_socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            self._lock_socket.bind(("127.0.0.1", 47651))
            self._lock_socket.listen(2)
            self._lock_socket.settimeout(1)
        except OSError:
            with socket.create_connection(("127.0.0.1", 47651), timeout=2) as existing:
                existing.sendall(json.dumps({"token": token, "action": "show"}).encode())
            return
        self.start_ollama()
        # Initialize numerical extension modules before the GUI owns the main thread.
        # Model weights remain lazy; this avoids a first-speech native-import stall.
        try:
            import importlib
            importlib.import_module("faster_whisper")
        except (ImportError, OSError):
            logger.warning("Local speech libraries unavailable; desktop tools remain available")
        self.start_backend(api_url, token, settings.server.port)
        from backend.companion_gateway import DesktopWifiGateway

        self._wifi = DesktopWifiGateway()
        try:
            self._wifi.start(settings.server.port)
        except (ValueError, OSError, RuntimeError):
            logger.exception("Wi-Fi gateway unavailable; desktop tools remain available")
        if self._backend is not None:
            threading.Thread(target=self.supervise_backend, args=(api_url, token, settings.server.port),
                             daemon=True, name="jarvis-recovery").start()
        handler = functools.partial(AssetHandler, directory=str(dist))
        self._assets = AssetServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self._assets.serve_forever, daemon=True, name="jarvis-assets").start()
        origin = f"http://127.0.0.1:{self._assets.server_port}"
        bridge = DesktopBridge(origin, api_url, token)
        screen = webview.screens[0]
        window = webview.create_window(
            "JARVIS", origin + "/_launch/" + self._assets.ui_capability, js_api=bridge,
            width=min(1320, screen.width - 40), height=min(860, screen.height - 60),
            maximized=True,
            min_size=(960, 560), background_color="#11110f",
            text_select=True,
        )
        if window is None:
            raise RuntimeError("Native desktop window unavailable")
        bridge._window = window

        def set_native_icon() -> None:
            try:
                from System.Drawing import Icon  # type: ignore[import-not-found]

                icon_file = Path(os.environ.get("LOCALAPPDATA", "")) / "JARVIS/application/jarvis.ico"
                if icon_file.is_file():
                    native_window: Any = window.native
                    native_window.Icon = Icon(str(icon_file))
            except Exception:
                logger.warning("Native window icon unavailable")

        window.events.shown += set_native_icon

        def receive_show_requests() -> None:
            while not self._stopping.is_set():
                try:
                    assert self._lock_socket is not None
                    connection, _ = self._lock_socket.accept()
                    with connection:
                        connection.settimeout(1)
                        request = json.loads(connection.recv(1024).decode())
                        if hmac.compare_digest(str(request.get("token", "")), token) and request.get("action") == "show":
                            window.show()
                            window.restore()
                except (OSError, ValueError):
                    continue

        threading.Thread(target=receive_show_requests, daemon=True, name="jarvis-show").start()
        import pystray  # type: ignore[import-untyped]
        from PIL import Image, ImageDraw

        image = Image.new("RGBA", (64, 64), "#11110f")
        draw = ImageDraw.Draw(image)
        draw.ellipse((8, 8, 56, 56), outline="#d9b878", width=3)
        draw.line((39, 18, 39, 39, 32, 47, 22, 39), fill="#d9b878", width=5)
        self._tray = pystray.Icon("JARVIS", image, "JARVIS — Personal assistant", menu=pystray.Menu(
            pystray.MenuItem("Show JARVIS", lambda: window.show(), default=True),
            pystray.MenuItem("Hide dashboard", lambda: window.hide()),
            pystray.MenuItem("Quit JARVIS", lambda: window.destroy()),
        ))
        self._tray.run_detached()
        profile = settings.paths.data_dir / "webview"
        profile.mkdir(parents=True, exist_ok=True)
        logger.info("Desktop dashboard launching")
        webview.settings["ALLOW_DOWNLOADS"] = False
        webview.start(gui="edgechromium", private_mode=True, storage_path=str(profile))


def main() -> None:
    from backend.desktop.standard_user import is_administrator, launch_standard_user

    if is_administrator():
        # The user's desktop session can itself be elevated. The actual app need not be.
        launch_standard_user(Path(sys.executable).with_name("pythonw.exe"), ["-m", "backend.desktop"], ROOT)
        return
    log_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "JARVIS/data/logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, handlers=[logging.FileHandler(log_dir / "desktop.log", encoding="utf-8")])
    runtime = DesktopRuntime()
    try:
        runtime.run()
    except Exception as error:
        logger.exception("Desktop startup failed")
        # A native error dialog remains visible even when launched with pythonw.
        import ctypes
        if sys.platform == "win32":
            ctypes.windll.user32.MessageBoxW(0, f"{error}\n\nLog: {log_dir / 'desktop.log'}", "JARVIS startup", 0x10)
        else:
            print(json.dumps({"error": str(error)}))
    finally:
        with contextlib.suppress(Exception):
            runtime.stop()
