"""Opt-in tests of the installed own-app UI; never installs or touches other apps."""

import argparse
import os
import re
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = "app.jarvis.companion"
QUESTIONS = {"clock": ("What time is it", "system_clock"),
             "ai": ("Explain RAM in one short sentence", "local_model")}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--check", choices=["clock", "ai"], required=True)
    args = parser.parse_args()
    adb = shutil.which("adb")
    if not adb:
        raise RuntimeError("ADB unavailable")
    output = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/development-evidence/phone"
    output.mkdir(parents=True, exist_ok=True)

    def run(*command: str) -> str:
        return subprocess.check_output([adb, "-s", args.serial, *command], text=True, encoding="utf-8", timeout=15)

    def foreground() -> None:
        windows = run("shell", "dumpsys", "window")
        if not any(PACKAGE in line for line in windows.splitlines() if "mCurrentFocus=" in line):
            raise RuntimeError("Own companion must be foreground; refusing input/capture in another app")

    def nodes(stage: str) -> list[ET.Element]:
        foreground()
        run("shell", "uiautomator", "dump", "/data/local/tmp/jarvis-companion-ui.xml")
        destination = output / (args.check + "-" + stage + ".xml")
        raw = subprocess.check_output([adb, "-s", args.serial, "exec-out", "cat", "/data/local/tmp/jarvis-companion-ui.xml"], timeout=15)
        foreground()
        own_nodes = [node for node in ET.fromstring(raw).iter("node") if node.get("package") == PACKAGE]
        if not own_nodes:
            raise RuntimeError("Own app absent from captured UI; snapshot not saved")
        destination.write_bytes(raw)
        return own_nodes

    def tap(node: ET.Element) -> None:
        foreground()
        if node.get("password") == "true":
            raise RuntimeError("Masked fields are never automated")
        x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds", "")))
        run("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2))

    print(run("shell", "am", "start", "-W", "-n", PACKAGE + "/.MainActivity").strip(), flush=True)
    state = nodes("before")
    field = next(node for node in state if node.get("content-desc") == "Message JARVIS")
    if field.get("text") not in ("", "Message JARVIS"):
        raise RuntimeError("Existing user draft preserved; clear it manually before this opt-in test")
    tap(field)
    state = nodes("focused")
    field = next(node for node in state if node.get("content-desc") == "Message JARVIS")
    if field.get("focused") != "true" or field.get("password") == "true":
        raise RuntimeError("Own non-password message field must be focused")
    question, source = QUESTIONS[args.check]
    foreground()
    # Only the two authored ASCII test strings above reach Android's input command.
    run("shell", "input", "text", question.replace(" ", "%s"))
    state = nodes("typed")
    if next(node for node in state if node.get("content-desc") == "Message JARVIS").get("text") != question:
        raise RuntimeError("Typed test question was not verified")
    tap(next(node for node in state if node.get("text") == "Send message"))
    print("Sent authored phone test:", question, flush=True)
    for _ in range(35):
        state = nodes("result")
        for node in state:
            transcript = node.get("text", "")
            last_turn = transcript.rsplit("\n\nYOU\n", 1)[-1]
            if last_turn.startswith(question + "\n") and "JARVIS · " + source in last_turn:
                print("PASS real phone UI request and displayed result:", last_turn, flush=True)
                foreground()
                (output / (args.check + "-result.png")).write_bytes(
                    subprocess.check_output([adb, "-s", args.serial, "exec-out", "screencap", "-p"], timeout=15))
                return
        status = next((node.get("text", "") for node in state if node.get("content-desc") == "Connection status"), "")
        if status.startswith("Unavailable"):
            raise RuntimeError(status)
        time.sleep(1)
    raise RuntimeError("Phone reply was not displayed within the verification window")


if __name__ == "__main__":
    main()
