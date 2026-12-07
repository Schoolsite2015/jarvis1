"""Opt-in acceptance against the already-running native JARVIS, not a microphone test."""

import asyncio
import base64
import json
import time
import uuid

from websockets.sync.client import connect

from backend.core.config import get_settings
from backend.tools.application_index import application_index
from backend.tools.application_launcher import observe_application
from backend.voice.tts import WindowsSpeechTTS


async def main() -> None:
    settings = get_settings()
    entry = await asyncio.to_thread(application_index.resolve, "chrome")
    _, before = await observe_application(entry)
    audio = await WindowsSpeechTTS().synthesize("Open Chrome on my PC.")
    assert len(audio) > 44
    task_id = str(uuid.uuid4())
    with connect(f"ws://127.0.0.1:{settings.server.port}/ws", subprotocols=["jarvis-token", settings.security.session_token], open_timeout=10) as socket:
        ack = json.loads(socket.recv(timeout=15))
        assert ack["type"] == "connection_ack" and ack["status"] == "authenticated"
        socket.send(json.dumps({"type": "voice_audio_complete", "task_id": task_id,
                                "language": "en", "audio_base64": base64.b64encode(audio).decode()}))
        deadline = time.monotonic() + 90
        transcript = None
        while time.monotonic() < deadline:
            event = json.loads(socket.recv(timeout=max(.1, deadline-time.monotonic())))
            if event["type"] == "voice_error":
                raise RuntimeError(event["message"])
            if event["type"] == "voice_transcript" and event.get("task_id") == task_id:
                transcript = event
                print("REAL native voice transcript", transcript, flush=True)
            if event["type"] == "operator_command_result" and event.get("result", {}).get("task_id") == task_id:
                result = event["result"]
                if result["status"] == "routing":
                    continue
                assert result["status"] == "completed" and result["device"] == "pc", result
                print("PASS native voice task", task_id, "run", result["run_id"], "completed on", result["device"], flush=True)
                break
        else:
            raise AssertionError("Native voice task deadline exceeded")
        assert transcript and transcript["task_id"] == task_id
    _, after = await observe_application(entry)
    assert after and len(after) <= len(before) + 1, (before, after)
    print("PASS independent native Chrome window observation", before, "->", after, flush=True)
    print("LIMIT generated Windows speech, not a physical microphone recording", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
