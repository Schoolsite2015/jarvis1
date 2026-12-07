"""Read-only own-app capability inspection; never grants roles, permissions or touches call controls."""
import argparse
import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = "app.jarvis.companion"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--draft-check", action="store_true")
    args = parser.parse_args()
    adb = shutil.which("adb")
    if not adb:
        raise RuntimeError("ADB unavailable")

    def command(*words: str) -> str:
        return subprocess.check_output([adb, "-s", args.serial, *words], text=True, encoding="utf-8", timeout=20)

    def foreground() -> None:
        focus = command("shell", "dumpsys", "window")
        if not any(PACKAGE in line for line in focus.splitlines() if "mCurrentFocus=" in line):
            raise RuntimeError("Own app must be foreground and phone unlocked; no capture performed")

    activity = ".MainActivity" if args.draft_check else ".SimCallActivity"
    # Reorder the existing own-app activity without clearing either activity's drafts.
    print(command("shell", "am", "start", "-W", "-f", "0x00020000", "-n", PACKAGE + "/" + activity).strip())
    foreground()
    command("shell", "uiautomator", "dump", "/data/local/tmp/jarvis-sim-capabilities.xml")
    raw = subprocess.check_output([adb, "-s", args.serial, "exec-out", "cat", "/data/local/tmp/jarvis-sim-capabilities.xml"], timeout=20)
    foreground()
    nodes = [node for node in ET.fromstring(raw).iter("node") if node.get("package") == PACKAGE]
    if args.draft_check:
        field = next(node for node in nodes if node.get("content-desc") == "Message JARVIS")
        assert field.get("password") != "true"
        assert field.get("text") in ("", "Message JARVIS"), "Existing user draft preserved; finish it manually before installation"
        print("PASS existing phone chat has no unsaved draft; installation may proceed only with owner approval")
        return
    facts = next(node.get("text", "") for node in nodes if node.get("content-desc") == "SIM capability facts")
    for expected in ("API 36", "A015", "Telecom calling feature: true", "Dialer role available: true", "JARVIS default dialer: false", "com.google.android.dialer", "CAPTURE_AUDIO_OUTPUT granted: false", "CALL_AUDIO_INTERCEPTION granted: false"):
        assert expected in facts, (expected, facts)
    print("ACTUAL PHYSICAL PHONE APP CAPABILITIES:\n" + facts)
    directory = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/development-evidence/phone/sim"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "capabilities.xml").write_bytes(raw)
    foreground()
    (directory / "capabilities.png").write_bytes(subprocess.check_output([adb, "-s", args.serial, "exec-out", "screencap", "-p"], timeout=20))
    print("PASS actual installed app reports platform capabilities; no dialer-role assignment or runtime-permission prompt was automated")
    print("NOT TESTED: incoming/answer/end, cellular audio capture/injection, real two-way AI or outgoing cellular call")
    print("Raw physical screenshot:", directory / "capabilities.png")


if __name__ == "__main__":
    main()
