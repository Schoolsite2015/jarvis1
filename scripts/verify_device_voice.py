"""Opt-in real Windows/ASR/WS/HUD acceptance; generated speech, never a microphone claim.

Reuses Chrome's existing window if present. No messages, installs, deletes or calls.
All runtime artifacts stay under local AppData; both local servers stop gracefully.
"""

import asyncio
import base64
import functools
import json
import os
import socket
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("device-voice-" + uuid.uuid4().hex)
runtime.mkdir(parents=True)
os.environ["JARVIS_DATA_DIR"] = str(runtime / "data")
os.environ["JARVIS_SECRETS_DIR"] = str(runtime / "secrets")

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from playwright.async_api import async_playwright, expect  # noqa: E402

from backend.api.app import create_app  # noqa: E402
from backend.core.config import get_settings  # noqa: E402
from backend.desktop.runtime import AssetHandler, AssetServer  # noqa: E402
from backend.operator.device_routing import DeviceRouter  # noqa: E402
from backend.tools.application_index import application_index  # noqa: E402
from backend.tools.application_launcher import observe_application  # noqa: E402
from backend.voice.stt import stt_engine  # noqa: E402
from backend.voice.tts import WindowsSpeechTTS  # noqa: E402


async def main():
    print("REAL runtime", runtime, flush=True)
    stt_engine.local_files_only = True
    await stt_engine.ensure_loaded()
    speech = WindowsSpeechTTS()
    audio = await speech.synthesize("Open Chrome on my PC.")
    assert len(audio) > 44, "Local Windows speech unavailable"
    (runtime / "generated-command.wav").write_bytes(audio)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    get_settings().server.port = port
    token = get_settings().security.session_token
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    assets = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    threading.Thread(target=assets.serve_forever, daemon=True).start()
    worker.start()
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            for _ in range(100):
                if server.started:
                    break
                await asyncio.sleep(.1)
            assert server.started, "Isolated service did not start"
            api = f"http://127.0.0.1:{port}"
            assert (await client.post(api + "/operator/command", json={"prompt": "open Chrome on my PC"})).status_code == 401
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            page = await browser.new_page(viewport={"width": 1366, "height": 768})
            origin = f"http://127.0.0.1:{assets.server_port}"
            await page.context.add_cookies([{"name": "jarvis_ui", "value": assets.ui_capability, "url": origin,
                                            "httpOnly": True, "sameSite": "Strict"}])
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            bootstrap = json.dumps({"api_url": api, "session_token": token})
            await page.add_init_script("window.pywebview = {api: {get_bootstrap: async () => (" + bootstrap + ")}};")
            await page.goto(origin + "/index.html?desktop=1")
            await expect(page.get_by_text("CORE CONNECTED", exact=True)).to_be_visible(timeout=30000)
            # A separate authenticated socket sends a WAV through the production voice route.
            # HUD receives broadcasts and the same task result through its own socket.
            entry = await asyncio.to_thread(application_index.resolve, "chrome")
            _, before = await observe_application(entry)
            task_id = str(uuid.uuid4())
            started = time.perf_counter()
            result = await page.evaluate("""async ({port,token,audio,taskId}) => {
              return await new Promise((resolve,reject) => {
                const socket = new WebSocket(`ws://127.0.0.1:${port}/ws`, ['jarvis-token',token]);
                const output = {transcript:null,result:null};
                const timer=setTimeout(()=>{socket.close();reject(new Error('Voice task timed out'));},90000);
                socket.onmessage=event=>{
                  const data=JSON.parse(event.data);
                  if(data.type==='connection_ack') socket.send(JSON.stringify({type:'voice_audio_complete',task_id:taskId,language:'en',audio_base64:audio}));
                  if(data.type==='voice_transcript') output.transcript=data;
                  if(data.type==='voice_error') {clearTimeout(timer);socket.close();reject(new Error(data.message));}
                  if(data.type==='operator_command_result' && data.result.task_id===taskId && data.result.status!=='routing') {
                    output.result=data.result;clearTimeout(timer);socket.close();resolve(output);
                  }
                };
                socket.onerror=()=>{clearTimeout(timer);reject(new Error('Authenticated socket failed'));};
              });
            }""", {"port": port, "token": token, "audio": base64.b64encode(audio).decode(), "taskId": task_id})
            print("REAL generated-speech transcript", result["transcript"], flush=True)
            print("REAL voice operator result", result["result"], flush=True)
            assert result["transcript"]["task_id"] == task_id
            assert result["result"]["device"] == "pc" and result["result"]["status"] == "completed"
            _, after = await observe_application(entry)
            assert after and len(after) <= len(before) + 1, (before, after)
            print("PASS independent Chrome process/window observation", before, "->", after, "seconds", round(time.perf_counter()-started, 2), flush=True)
            status = page.get_by_label("Device task status")
            await expect(status).to_contain_text("PC")
            await expect(status).to_contain_text("completed")
            async with httpx.AsyncClient(timeout=30, headers={"Authorization": "Bearer " + token}) as client:
                prompt = DeviceRouter().plan(result["transcript"]["transcript"]).prompt
                duplicate = (await client.post(api + "/operator/command", json={"prompt": prompt, "task_id": task_id})).json()
                assert duplicate.get("duplicate"), duplicate
                print("PASS cross-entry duplicate suppressed", duplicate["status"], flush=True)
            await page.get_by_label("Message JARVIS or enter directive", exact=True).fill("Open YouTube on my phone")
            await page.get_by_role("button", name="Send message", exact=True).click()
            await expect(status).to_contain_text("PHONE")
            await expect(status).to_contain_text("permission required")
            await expect(status).to_contain_text("No PC action was executed")
            await page.get_by_label("Message JARVIS or enter directive", exact=True).fill("Stop everything")
            await page.get_by_role("button", name="Send message", exact=True).click()
            await expect(status).to_contain_text("ALL DEVICES")
            await expect(page.get_by_label("Message JARVIS or enter directive", exact=True)).to_be_disabled()
            await page.screenshot(path=str(runtime / "device-routing-stop.png"))
            assert not errors, errors
            print("PASS production HUD: PC completion, phone permission boundary, text emergency stop; zero browser errors", flush=True)
            print("LIMIT: generated speech is not a physical microphone test; phone control is not implemented in this milestone", flush=True)
            await browser.close()
    finally:
        server.should_exit = True
        await asyncio.to_thread(worker.join, 15)
        assets.shutdown()
        sock.close()
        assert not worker.is_alive(), "Service did not stop gracefully"
        print("PASS isolated service stopped gracefully; running native JARVIS was not restarted", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
