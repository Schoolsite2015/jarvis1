"""Real desktop UI/API checks; requires a running JARVIS backend. No mocked services."""

import asyncio
import base64
import functools
import http.server
import json
import os
import sys
import threading
import time
from pathlib import Path

import httpx
from playwright.async_api import async_playwright, expect

from backend.core.config import get_settings
from backend.desktop.runtime import AssetHandler, AssetServer
from backend.voice.tts import WindowsSpeechTTS

ROOT = Path(__file__).resolve().parents[1]


async def verify() -> None:
    token = get_settings().security.session_token
    api_url = f"http://127.0.0.1:{get_settings().server.port}"
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(timeout=10) as client:
        for attempt in range(60):
            try:
                probe = await client.get(api_url + "/status")
                break
            except httpx.ConnectError:
                if attempt == 59:
                    raise
                await asyncio.sleep(0.5)
        assert probe.status_code == 401
        status = await client.get(api_url + "/status", headers=headers)
        status.raise_for_status()
        print("PASS API authentication: unauthenticated status=401; authenticated status=200")
        print("REAL system:", json.dumps(status.json()["subsystems"]["system"]))

    server = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    output = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/development-evidence"
    output.mkdir(parents=True, exist_ok=True)
    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            context = await browser.new_context(viewport={"width": 1280, "height": 720}, reduced_motion="reduce")
            await context.add_cookies([{"name": "jarvis_ui", "value": server.ui_capability, "url": origin, "httpOnly": True, "sameSite": "Strict"}])
            await context.add_init_script("sessionStorage.setItem('jarvis_session_token', " + json.dumps(token) + ");")
            page = await context.new_page()
            errors: list[str] = []
            stream_chunks: list[str] = []
            stream_done = asyncio.Event()
            reminder_fired = asyncio.Event()
            first_chunk_at: list[float] = []
            system_result = asyncio.Event()
            system_outputs: list[dict] = []
            app_completed = asyncio.Event()
            reminder_job_id: list[str] = []
            def on_frame(payload: str | bytes) -> None:
                event = json.loads(payload)
                result = event.get("result", {})
                if event.get("type") == "tool_result" and result.get("tool_name") == "get_system_info" and result.get("success"):
                    system_outputs.append(result["output"])
                    system_result.set()
                if event.get("type") == "operator_command_result" and result.get("recipe") == "open_app" and result.get("status") == "completed":
                    app_completed.set()
                if event.get("type") == "tool_result" and result.get("tool_name") == "schedule_reminder" and result.get("success"):
                    reminder_job_id.append(result["output"]["job_id"])
                if event.get("type") == "notification" and "JARVIS verification reminder" in event.get("notification", {}).get("title", ""):
                    reminder_fired.set()
                if event.get("type") == "chat_stream":
                    if event.get("chunk"):
                        if not first_chunk_at:
                            first_chunk_at.append(time.perf_counter())
                        stream_chunks.append(event["chunk"])
                    if event.get("done"):
                        stream_done.set()
            page.on("websocket", lambda ws: ws.on("framereceived", on_frame))
            page.on("pageerror", lambda error: errors.append(str(error)))
            await page.goto(origin + "/index.html")
            await page.get_by_text("CORE CONNECTED", exact=True).wait_for(timeout=30000)
            await page.get_by_role("button", name="System overview", exact=True).click()
            await asyncio.wait_for(system_result.wait(), timeout=15)
            await expect(page.get_by_role("log")).to_contain_text("Your CPU is at", timeout=15000)
            print("PASS real UI → WebSocket → audited system tool → rendered result")
            print("REAL system tool output:", json.dumps(system_outputs[-1]))
            await page.get_by_role("button", name="Check the time", exact=True).click()
            await expect(page.get_by_role("log")).to_contain_text("It is ", timeout=15000)
            print("PASS time command with real clock result")
            field = page.get_by_role("textbox", name="Message JARVIS or enter directive")
            await field.fill("Open calculator")
            await field.press("Enter")
            await asyncio.wait_for(app_completed.wait(), timeout=30)
            await expect(page.get_by_role("log")).to_contain_text("Workflow executed successfully", timeout=30000)
            import psutil
            for attempt in range(32):
                calculator_running = any("calculator" in (process.info["name"] or "").lower() for process in psutil.process_iter(["name"]))
                if calculator_running:
                    break
                await asyncio.sleep(0.25)
            assert calculator_running, "Calculator did not appear within 8 seconds of the launch request"
            print("PASS typed safe Windows action: workflow completed; Calculator process verified")
            app_completed.clear()
            await field.fill("hey, open whatsapp")
            await field.press("Enter")
            await asyncio.wait_for(app_completed.wait(), timeout=30)
            from backend.tools.application_index import application_index
            from backend.tools.application_launcher import running_app_processes
            family = application_index.resolve("whatsapp").target.split("!", 1)[0]
            assert running_app_processes("whatsapp", "whatsapp.exe", family)
            print("PASS real conversation command 'hey, open whatsapp': Store package process independently verified")
            await page.screenshot(path=str(output / "desktop-home.png"))
            rectangle = await field.bounding_box()
            assert rectangle and rectangle["y"] + rectangle["height"] <= 720
            print("PASS 1280×720 layout: command input is visible")
            started = time.perf_counter()
            await field.fill("In one short sentence, what is a Python list?")
            await field.press("Enter")
            await asyncio.wait_for(stream_done.wait(), timeout=120)
            generated = "".join(stream_chunks)
            assert generated and "list" in generated.lower(), generated
            print("REAL local AI streamed response:", generated)
            print("REAL UI time to first text seconds:", round(first_chunk_at[0] - started, 3))
            print("REAL UI round-trip seconds:", round(time.perf_counter() - started, 3))
            await field.fill("Remind me in 3 seconds to JARVIS verification reminder")
            await field.press("Enter")
            await expect(page.get_by_role("log")).to_contain_text("Reminder saved", timeout=15000)
            await asyncio.wait_for(reminder_fired.wait(), timeout=15)
            async with httpx.AsyncClient(timeout=10) as client:
                jobs = (await client.get(api_url + "/scheduler/jobs", headers=headers)).json()
                assert reminder_job_id
                job = next(job for job in jobs if job["id"] == reminder_job_id[0])
                assert job["fire_count"] == 1 and job["state"] == "completed", job
            print("PASS real persistent reminder: saved, fired through scheduler/HUD, fire_count=1")
            await page.reload()
            await page.get_by_text("CORE CONNECTED", exact=True).wait_for(timeout=15000)
            await expect(page.get_by_role("log")).to_contain_text("Reminder saved", timeout=15000)
            print("PASS conversation restored from persistent storage after UI reload")
            await page.get_by_role("button", name="SETTINGS", exact=True).click()
            await page.get_by_role("button", name="Advanced", exact=True).click()
            preferences = page.get_by_role("region", name="Desktop preferences")
            await expect(preferences).to_contain_text("at sign-in", timeout=15000)
            async with httpx.AsyncClient(timeout=10) as client:
                result = (await client.post(api_url + "/tools/execute", headers=headers, json={"tool_name": "get_desktop_settings", "arguments": {}})).json()
                assert result["success"] and result["output"]["launcher_available"]
                expected = "Enabled" if result["output"]["launch_at_sign_in"] else "Disabled"
                await expect(preferences).to_contain_text("Launch at sign-in: " + expected, timeout=15000)
            print("PASS real desktop preferences UI: startup state read; no setting change requested")
            await page.get_by_role("button", name="HOME", exact=True).click()
            await page.screenshot(path=str(output / "desktop-conversation.png"))
            assert not errors, errors
            print("PASS browser runtime: no uncaught JavaScript errors")
            await browser.close()
    finally:
        server.shutdown()
        server.server_close()

    # Real TTS → STT test with generated speech, explicitly not a human microphone test.
    audio = await WindowsSpeechTTS().synthesize("What time is it?")
    assert audio[:4] == b"RIFF" and len(audio) > 44
    print("PASS native Windows TTS WAV synthesis:", len(audio), "bytes")
    import websockets
    async with websockets.connect(api_url.replace("http:", "ws:") + "/ws", subprotocols=["jarvis-token", token], origin=origin) as ws:
        while json.loads(await ws.recv()).get("type") != "connection_ack":
            pass
        await ws.send(json.dumps({"type": "voice_audio_complete", "language": "en", "audio_base64": base64.b64encode(audio).decode()}))
        async with asyncio.timeout(120):
            while True:
                event = json.loads(await ws.recv())
                if event.get("type") == "voice_error":
                    raise AssertionError(event["message"])
                if event.get("type") == "voice_transcript":
                    print("REAL generated-speech transcription:", event.get("text"))
                    assert "time" in event.get("text", "").lower()
                if event.get("type") == "chat_message" and event.get("sender") == "assistant":
                    print("REAL voice-dispatched response:", event.get("text"))
                    assert "It is " in event.get("text", "")
                    break
    print("PASS real generated speech → STT → command → response (human microphone awaiting user test)")
    print("Screenshots:", output)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(verify())
