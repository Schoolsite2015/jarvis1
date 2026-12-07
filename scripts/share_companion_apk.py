"""Temporary capability-authenticated signed APK download on a private LAN.

Only an explicitly selected APK is shared. No credentials, source or directory listing.
This does not install software or modify firewall/startup settings.
"""

import argparse
import hashlib
import hmac
import http.server
import os
import secrets
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.companion_gateway import private_address, require_standard_user  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--apk", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--minutes", type=int, default=30, choices=range(1, 61))
    parser.add_argument("--stop-file", type=Path)
    args = parser.parse_args()
    require_standard_user()
    private_address(args.host)
    allowed = (Path(os.environ["LOCALAPPDATA"]) / "JARVIS/releases/android").resolve()
    selected = Path(args.apk).resolve(strict=True)
    if selected.parent != allowed or selected.suffix != ".apk" or selected.is_symlink():
        raise ValueError("Only a built JARVIS release APK can be shared")
    data = selected.read_bytes()
    if len(data) > 16 * 1024 * 1024 or not hmac.compare_digest(
        hashlib.sha256(data).hexdigest(), args.sha256.lower()
    ):
        raise ValueError("APK size/hash mismatch")
    capability = secrets.token_urlsafe(32)
    target = "/download/" + capability + "/" + selected.name

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") != f"{args.host}:{args.port}" or not hmac.compare_digest(
                self.path, target
            ):
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.android.package-archive")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition", 'attachment; filename="' + selected.name + '"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            try:
                self.wfile.write(data)
            except (ConnectionError, OSError):
                return
            print("APK download sent; installation is not verified", flush=True)

        def log_message(self, format, *values):
            pass

    server = http.server.ThreadingHTTPServer((args.host, args.port), Handler)
    server.timeout = 1
    timer = threading.Timer(args.minutes * 60, server.shutdown)
    timer.daemon = True
    timer.start()

    def stop_on_input():
        if args.stop_file:
            while not args.stop_file.exists():
                time.sleep(0.2)
            server.shutdown()
            return
        for line in sys.stdin:
            if line.strip() == "stop":
                server.shutdown()
                return
        server.shutdown()

    threading.Thread(target=stop_on_input, daemon=True).start()
    print("Signed APK download only; no pairing credentials are served.", flush=True)
    print(
        f"Download (expires in {args.minutes} minutes): http://{args.host}:{args.port}{target}",
        flush=True,
    )
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        timer.cancel()
        server.server_close()


if __name__ == "__main__":
    main()
