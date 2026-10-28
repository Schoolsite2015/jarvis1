"""Opt-in real paired-phone acceptance through the already-running native JARVIS.

Finite app discovery/launch/Home/Back only. Requires an approved grant and phone-started
session. Never starts a session, grants permissions, retries effects, or uses ADB.
Voice mode uses generated Windows speech, not a human microphone recording.
"""

import argparse
import asyncio
import base64
import json
import time
import uuid

import httpx
from websockets.sync.client import connect

from backend.core.config import get_settings
from backend.voice.tts import WindowsSpeechTTS


def phone_state(client: httpx.Client, device_id: str) -> dict:
    response = client.get("/companion/control")
    response.raise_for_status()
    matches = [item for item in response.json() if item["device_id"] == device_id]
    if len(matches) != 1:
        raise RuntimeError("Exact paired phone not found")
    return matches[0]


def wait_receipt(client: httpx.Client, device_id: str, task_id: str) -> dict:
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        state = phone_state(client, device_id)
        task = next((item for item in state["tasks"] if item["id"] == task_id), None)
        if task and task["status"] not in {"queued", "leased"}:
            return task
        if not state["active"]:
            raise RuntimeError("Phone session stopped/offline; no action will be replayed")
        time.sleep(.5)
    raise TimeoutError("Phone receipt deadline exceeded; inspect phone, do not replay")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device-id", required=True)
    parser.add_argument("--action", choices=("list_apps", "launch_app", "navigate_home", "navigate_back"), required=True)
    parser.add_argument("--app", default="")
    parser.add_argument("--voice", action="store_true")
    parser.add_argument("--deliveries", type=int, choices=(1, 5), default=1)
    args = parser.parse_args()
    if args.voice and (args.action == "list_apps" or args.deliveries != 1):
        parser.error("Voice acceptance supports one launch/Home/Back command only")
    if args.action == "launch_app" and (not args.app.strip() or len(args.app) > 80):
        parser.error("Provide the exact app name (1–80 characters)")
    settings = get_settings()
    api = f"http://127.0.0.1:{settings.server.port}"
    task_id = str(uuid.uuid4())
    with httpx.Client(base_url=api, headers={"Authorization": "Bearer " + settings.security.session_token},
                      timeout=8, trust_env=False) as client:
        state = phone_state(client, args.device_id)
        if not state["enabled"] or not state["active"]:
            raise RuntimeError("No current approved/live phone session; no command was sent")
        print("REAL live paired phone", state["device_id"], "action", args.action, "task", task_id, flush=True)
        started = time.monotonic()
        if args.voice:
            command = {"launch_app": f"Open {args.app.strip()} on my phone.", "navigate_home": "Go home on my phone.", "navigate_back": "Go back on my phone."}[args.action]
            audio = asyncio.run(WindowsSpeechTTS().synthesize(command))
            assert len(audio) > 44, "Windows speech unavailable"
            with connect(f"ws://127.0.0.1:{settings.server.port}/ws",
                         subprotocols=["jarvis-token", settings.security.session_token], open_timeout=8) as socket:
                ack = json.loads(socket.recv(timeout=15))
                assert ack["type"] == "connection_ack" and ack["status"] == "authenticated"
                socket.send(json.dumps({"type": "voice_audio_complete", "task_id": task_id,
                                        "language": "en", "audio_base64": base64.b64encode(audio).decode()}))
                transcript = None
                deadline = time.monotonic() + 45
                while time.monotonic() < deadline:
                    event = json.loads(socket.recv(timeout=max(.1, deadline-time.monotonic())))
                    if event["type"] == "voice_error":
                        raise RuntimeError(event["message"])
                    if event["type"] == "voice_transcript" and event.get("task_id") == task_id:
                        transcript = event["transcript"]
                        print("REAL local ASR", transcript, "seconds", event.get("transcribe_time_sec"), flush=True)
                    if event["type"] == "operator_command_result" and event.get("result", {}).get("task_id") == task_id:
                        result = event["result"]
                        print("REAL voice route", result["status"], "device", result.get("device"), flush=True)
                        assert result.get("device") == "android", result
                        if result["status"] in {"routing", "queued"}:
                            continue
                        assert result["status"] == "completed", result
                        break
                else:
                    raise TimeoutError("Voice phone completion not received")
                assert transcript
            print("LIMIT generated speech; no physical microphone recording", flush=True)
        else:
            duplicates = 0
            for _ in range(args.deliveries):
                response = client.post("/companion/control/command", json={"device_id": args.device_id,
                    "task_id": task_id, "action": args.action, "query": args.app})
                response.raise_for_status()
                result = response.json()
                assert result["status"] in {"queued", "leased", "completed"}, result
                duplicates += bool(result.get("duplicate"))
            print("REAL owner deliveries", args.deliveries, "duplicate receipts", duplicates, flush=True)
            assert duplicates == args.deliveries-1
        task = wait_receipt(client, args.device_id, task_id)
        assert task["status"] == "completed", task
        receipt = json.loads(task["result"])
        assert receipt["task_id"] == task_id and receipt["verified"] is True
        print("PASS paired-phone receipt", receipt["detail"], "seconds", round(time.monotonic()-started, 2), flush=True)
        if "apps" in receipt:
            print("REAL returned app count", len(receipt["apps"]), "(private inventory not printed)", flush=True)
        print("LIMIT foreground verification is the phone Accessibility attestation; independently confirm on the physical phone", flush=True)


if __name__ == "__main__":
    main()
