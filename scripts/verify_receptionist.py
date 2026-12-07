"""Controlled synthetic callers with real local speech and AI; no external call."""

import argparse
import asyncio
import functools
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


async def speech_samples() -> None:
    from backend.receptionist.speech import LocalRecognition, LocalSynthesis, wave_bytes

    recognition, synthesis = LocalRecognition(), LocalSynthesis()
    target = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/development-evidence/receptionist"
    target.mkdir(parents=True, exist_ok=True)
    samples = [
        (
            "en",
            "My name is Rahul and I am calling about tomorrow's meeting and please call me back.",
        ),
        ("hi", "मेरा नाम राहुल है। मैं कल की मीटिंग के बारे में बात करना चाहता हूँ। कृपया मुझे वापस फोन करें।"),
        ("hi", "मैं राहुल हूँ। Tomorrow की meeting के लिए callback चाहिए।"),
    ]
    for number, (language, text) in enumerate(samples):
        started = time.perf_counter()
        pcm = await synthesis.synthesize(text, language)
        print(
            f"Real synthetic caller {number + 1}: language={language}; PCM seconds={len(pcm) / 32000:.2f}; TTS seconds={time.perf_counter() - started:.2f}",
            flush=True,
        )
        (target / f"caller-{number + 1}.wav").write_bytes(wave_bytes(pcm))
        result = await recognition.transcribe(pcm)
        print("Spoken fixture: " + text, flush=True)
        print("Actual ASR: " + str(result), flush=True)


async def voice_call(hud: bool = False) -> None:
    import httpx
    import websockets

    from backend.receptionist.speech import LocalSynthesis, wave_bytes

    runtime = (
        Path(os.environ["LOCALAPPDATA"])
        / "JARVIS/test-runs"
        / ("receptionist-real-" + uuid.uuid4().hex)
    )
    runtime.mkdir(parents=True)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    token = secrets.token_urlsafe(40)
    environment = dict(
        os.environ,
        PYTHONPATH=str(ROOT),
        PYTHONUTF8="1",
        JARVIS_PORT=str(port),
        JARVIS_SESSION_TOKEN=token,
        JARVIS_DATA_DIR=str(runtime / "data"),
        JARVIS_SECRETS_DIR=str(runtime / "secrets"),
    )
    environment.pop("JARVIS_TEST_MODE", None)
    fixture = await LocalSynthesis().synthesize(
        "My name is Rahul and I am calling about tomorrow's meeting and please call me back.", "en"
    )
    with (runtime / "backend.log").open("wb") as log:
        process = subprocess.Popen(
            [sys.executable, "-u", str(Path(__file__).resolve()), "--serve"],
            cwd=ROOT,
            env=environment,
            stdin=subprocess.PIPE,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            async with httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{port}",
                headers={"Authorization": "Bearer " + token},
                trust_env=False,
                timeout=10,
            ) as client:
                for _ in range(150):
                    try:
                        if (await client.get("/health")).status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    if process.poll() is not None:
                        raise RuntimeError("Owned backend exited; inspect private log")
                    await asyncio.sleep(0.1)
                else:
                    raise RuntimeError("Backend readiness timed out")
                settings = {
                    "state": "busy",
                    "until_at": time.time() + 3600,
                    "note": "Controlled test private note",
                }
                pending = (await client.post("/receptionist/availability", json=settings)).json()
                assert pending["requires_confirmation"], pending
                await client.post(
                    "/approvals/" + pending["approval_id"] + "/decision",
                    json={"decision": "approve"},
                )
                saved = (
                    await client.post(
                        "/receptionist/availability",
                        json={**settings, "approval_id": pending["approval_id"]},
                    )
                ).json()
                assert saved["success"], saved
                response = await client.post(
                    "/receptionist/lab", json={"consent": True, "language": "en"}
                )
                assert response.status_code == 200, response.text
                session = response.json()
                events = []
                output = bytearray()
                queue = asyncio.Queue()
                signal = asyncio.Event()
                async with websockets.connect(
                    f"ws://127.0.0.1:{port}/receptionist/audio/" + session["id"],
                    subprotocols=["jarvis-call", session["ticket"]],
                    origin="http://127.0.0.1",
                    proxy=None,
                ) as connection:

                    async def receiver():
                        async for message in connection:
                            if isinstance(message, bytes):
                                output.extend(message)
                            else:
                                event = json.loads(message)
                                events.append(event)
                                if event["type"] in {"state", "error", "unclear", "clear_audio"}:
                                    print(
                                        "Audio event: " + json.dumps(event, ensure_ascii=False),
                                        flush=True,
                                    )
                                signal.set()

                    async def sender():
                        deadline = asyncio.get_running_loop().time()
                        count = 0
                        while True:
                            try:
                                frame = queue.get_nowait()
                            except asyncio.QueueEmpty:
                                frame = b"\0" * 640
                            await connection.send(frame)
                            count += 1
                            if count % 250 == 0:
                                print(
                                    f"Input frames sent: {count}; queued caller frames: {queue.qsize()}",
                                    flush=True,
                                )
                            deadline += 0.02
                            await asyncio.sleep(
                                max(0, deadline - asyncio.get_running_loop().time())
                            )

                    receive_task = asyncio.create_task(receiver())
                    send_task = asyncio.create_task(sender())

                    async def wait_event(predicate, seconds=45):
                        async with asyncio.timeout(seconds):
                            while True:
                                match = next((item for item in events if predicate(item)), None)
                                if match:
                                    return match
                                signal.clear()
                                await signal.wait()

                    try:
                        await wait_event(lambda event: event["type"] == "audio_start")
                        print(
                            "PASS real AI disclosure/greeting speech reached authenticated duplex stream",
                            flush=True,
                        )
                        started = time.perf_counter()
                        for offset in range(0, len(fixture), 640):
                            await queue.put(fixture[offset : offset + 640].ljust(640, b"\0"))
                        await wait_event(lambda event: event["type"] == "clear_audio")
                        caller = await wait_event(
                            lambda event: (
                                event["type"] == "transcript" and event.get("role") == "user"
                            )
                        )
                        print("PASS real VAD barge-in and ASR: " + caller["text"], flush=True)
                        assert "rahul" in caller["text"].lower()
                        assistant = await wait_event(
                            lambda event: (
                                event["type"] == "transcript"
                                and event.get("role") == "assistant"
                                and "consented" not in event.get("text", "")
                            )
                        )
                        await wait_event(lambda event: event["type"] == "audio_end")
                        print(
                            f"PASS live {session['model']} generation and spoken PCM (capability safeguard: {assistant.get('guarded', False)}) in {time.perf_counter() - started:.2f}s from caller audio start: {assistant['text']}",
                            flush=True,
                        )
                        assert len(output) > 6400
                        await connection.send("end")
                        await wait_event(
                            lambda event: event["type"] == "state" and event.get("state") == "ended"
                        )
                    finally:
                        send_task.cancel()
                        receive_task.cancel()
                        await asyncio.gather(send_task, receive_task, return_exceptions=True)
                for _ in range(50):
                    status = (await client.get("/receptionist/status")).json()
                    if any(item["id"] == session["id"] for item in status["summaries"]):
                        break
                    await asyncio.sleep(0.1)
                summary = next(item for item in status["summaries"] if item["id"] == session["id"])
                assert summary["summary"]["message"]["quote"] == caller["text"][:600]
                assert summary["summary"]["number"] is None
                assert "Controlled test private note" not in json.dumps(summary)
                print(
                    "PASS real persisted source-grounded summary: "
                    + json.dumps(summary["summary"], ensure_ascii=False),
                    flush=True,
                )
                assert not status["active_calls"]
                target = (
                    Path(os.environ["LOCALAPPDATA"])
                    / "JARVIS/development-evidence/receptionist/streamed-response.wav"
                )
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(wave_bytes(bytes(output)))
                print("Controlled test output WAV: " + str(target), flush=True)
                if hud:
                    import threading

                    from playwright.async_api import async_playwright, expect

                    from backend.desktop.runtime import AssetHandler, AssetServer

                    microphone = runtime / "synthetic-microphone.wav"
                    microphone.write_bytes(wave_bytes(b"\0" * 64000 + fixture + b"\0" * 960000))
                    assets = AssetServer(
                        ("127.0.0.1", 0),
                        functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")),
                    )
                    threading.Thread(target=assets.serve_forever, daemon=True).start()
                    try:
                        async with async_playwright() as playwright:
                            browser = await playwright.chromium.launch(
                                headless=True,
                                args=[
                                    "--use-fake-ui-for-media-stream",
                                    "--use-fake-device-for-media-stream",
                                    "--use-file-for-fake-audio-capture="
                                    + str(microphone)
                                    + "%noloop",
                                ],
                            )
                            try:
                                page = await browser.new_page(
                                    viewport={"width": 1366, "height": 900}, reduced_motion="reduce"
                                )
                                errors = []
                                page.on("pageerror", lambda error: errors.append(str(error)))
                                await page.add_init_script(
                                    "window.pywebview={api:{get_bootstrap:async()=>("
                                    + json.dumps(
                                        {
                                            "api_url": f"http://127.0.0.1:{port}",
                                            "session_token": token,
                                        }
                                    )
                                    + ")}};"
                                )
                                await page.add_init_script(
                                    "window.testMicrophoneTracks=[];const original=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);navigator.mediaDevices.getUserMedia=async(options)=>{const stream=await original(options);window.testMicrophoneTracks.push(...stream.getTracks());return stream;};"
                                )
                                await page.goto(
                                    f"http://127.0.0.1:{assets.server_port}/_launch/{assets.ui_capability}"
                                )
                                await page.get_by_role(
                                    "button", name="CALL CENTER", exact=True
                                ).click()
                                await expect(
                                    page.get_by_role("heading", name="Call summaries", exact=True)
                                ).to_be_visible()
                                await expect(
                                    page.get_by_text("Caller: Rahul", exact=True)
                                ).to_be_visible(timeout=10000)
                                button = page.get_by_role(
                                    "button", name="Start controlled test call", exact=True
                                )
                                await expect(button).to_be_disabled()
                                await page.get_by_role("checkbox").check()
                                await button.click()
                                for _ in range(160):
                                    actual = (await client.get("/receptionist/status")).json()
                                    active = actual["active_calls"]
                                    if active and any(
                                        turn["role"] == "user" for turn in active[0]["transcript"]
                                    ):
                                        break
                                    await asyncio.sleep(0.25)
                                else:
                                    raise AssertionError(
                                        "Browser worklet microphone produced no recognized caller"
                                    )
                                print(
                                    "PASS real browser AudioWorklet microphone frames reached VAD/ASR: "
                                    + str(active[0]["transcript"]),
                                    flush=True,
                                )
                                recognized = next(
                                    turn["text"]
                                    for turn in active[0]["transcript"]
                                    if turn["role"] == "user"
                                )
                                await expect(
                                    page.get_by_text(recognized, exact=True)
                                ).to_be_visible(timeout=10000)
                                screenshot = (
                                    Path(os.environ["LOCALAPPDATA"])
                                    / "JARVIS/development-evidence/receptionist/call-center.png"
                                )
                                await page.screenshot(path=str(screenshot), full_page=True)
                                await page.get_by_role(
                                    "button", name="Stop receptionist", exact=True
                                ).click()
                                await page.wait_for_function(
                                    "window.testMicrophoneTracks.length>0 && window.testMicrophoneTracks.every(track=>track.readyState==='ended')"
                                )
                                assert not errors, errors
                                print(
                                    "PASS real HUD consent/start, live transcript, persisted summary, stop and microphone-track cleanup; zero page errors",
                                    flush=True,
                                )
                                print("Screenshot: " + str(screenshot), flush=True)
                            finally:
                                await browser.close()
                    finally:
                        assets.shutdown()
                        assets.server_close()
        finally:
            if process.poll() is None:
                process.stdin.write(b"stop\n")
                process.stdin.flush()
                process.wait(timeout=25)
            assert process.returncode == 0, process.returncode
    print(
        "PASS owned backend shut down gracefully. No PSTN/SIM call or third-party communication occurred.",
        flush=True,
    )
    print("Private runtime: " + str(runtime), flush=True)


def main() -> None:
    from backend.desktop.standard_user import is_administrator, launch_standard_user

    if is_administrator():
        os.environ["PYTHONUTF8"] = "1"
        raise SystemExit(
            launch_standard_user(
                Path(sys.executable).with_name("pythonw.exe"),
                ["-u", str(Path(__file__).resolve()), *sys.argv[1:]],
                ROOT,
                wait=True,
            )
        )
    print(
        "Receptionist verification administrator authority: " + str(is_administrator()), flush=True
    )
    if "--serve" in sys.argv:
        import faulthandler

        # NumPy's native initialization must finish while the main Python thread runs.
        # This worker otherwise blocks its main thread waiting for the stop command.
        import importlib
        import threading

        import uvicorn

        from backend.api.app import app

        started = time.perf_counter()
        importlib.import_module("faster_whisper")
        print(
            f"Main-thread speech library preparation: {time.perf_counter() - started:.3f}s",
            flush=True,
        )
        trace_path = Path(os.environ["JARVIS_DATA_DIR"]).parent / "thread-trace.log"
        with trace_path.open("w") as trace:
            faulthandler.dump_traceback_later(15, repeat=True, file=trace)
            server = uvicorn.Server(
                uvicorn.Config(
                    app, host="127.0.0.1", port=int(os.environ["JARVIS_PORT"]), log_level="warning"
                )
            )
            thread = threading.Thread(target=server.run, daemon=True)
            thread.start()
            try:
                for line in sys.stdin:
                    if line.strip() == "stop":
                        break
            finally:
                server.should_exit = True
                thread.join(timeout=20)
                faulthandler.cancel_dump_traceback_later()
        return
    parser = argparse.ArgumentParser()
    parser.add_argument("--speech-only", action="store_true")
    parser.add_argument("--hud", action="store_true")
    args = parser.parse_args()
    asyncio.run(speech_samples() if args.speech_only else voice_call(args.hud))


if __name__ == "__main__":
    main()
