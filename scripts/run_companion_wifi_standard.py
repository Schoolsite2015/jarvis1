"""Start the fixed JARVIS Wi-Fi worker with standard effective privileges."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.companion_gateway import private_address  # noqa: E402
from backend.desktop.standard_user import launch_standard_user  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--hud", action="store_true")
    parser.add_argument("--share-apk", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--stop-file", type=Path)
    args = parser.parse_args()
    private_address(args.host)
    if args.verify:
        command = ["-u", str(ROOT / "scripts/verify_companion_wifi.py"), "--host", args.host]
        if args.hud:
            command.append("--hud")
    elif args.share_apk:
        if not args.sha256 or not args.stop_file:
            parser.error("APK sharing requires its reviewed hash and an owned stop signal")
        command = [
            "-u",
            str(ROOT / "scripts/share_companion_apk.py"),
            "--host",
            args.host,
            "--apk",
            str(args.share_apk),
            "--sha256",
            args.sha256,
            "--stop-file",
            str(args.stop_file),
        ]
    else:
        if not args.stop_file:
            parser.error("A local owned stop signal is required for a background worker")
        command = [
            "-u",
            "-m",
            "backend.companion_gateway",
            "--host",
            args.host,
            "--stop-file",
            str(args.stop_file),
        ]
    executable = Path(sys.executable)
    if sys.platform == "win32":
        executable = executable.with_name("pythonw.exe")
    return launch_standard_user(executable, command, ROOT, wait=True)


if __name__ == "__main__":
    raise SystemExit(main())
