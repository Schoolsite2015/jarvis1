"""Real production HUD/HTTP/SQLite/Ollama verification; no phone installation."""

import asyncio
import functools
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


async def verify() -> None:
    from playwright.async_api import async_playwright, expect

    from backend.desktop.runtime import AssetHandler, AssetServer

    runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("companion-real-" + uuid.uuid4().hex)
    runtime.mkdir(parents=True)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    token = secrets.token_urlsafe(48)
    assets = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    threading.Thread(target=assets.serve_forever, daemon=True).start()
    api_url = f"http://127.0.0.1:{port}"
    environment = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONUTF8="1", JARVIS_PORT=str(port),
                       JARVIS_FRONTEND_PORT=str(assets.server_port), JARVIS_SESSION_TOKEN=token,
                       JARVIS_DATA_DIR=str(runtime / "data"), JARVIS_SECRETS_DIR=str(runtime / "secrets"))
    environment.pop("JARVIS_TEST_MODE", None)
    device_token = ""
    output = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/development-evidence/companion-revoked.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        async with async_playwright() as playwright, httpx.AsyncClient(timeout=150) as client:
            for cycle in range(2):
                with (runtime / f"backend-{cycle}.log").open("wb") as log:
                    process = subprocess.Popen([sys.executable, "-u", str(ROOT / "scripts/verify_model_preferences.py"), "--serve"],
                                               cwd=ROOT, env=environment, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
                                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                    try:
                        for _ in range(150):
                            try:
                                if (await client.get(api_url + "/health", timeout=1)).status_code == 200:
                                    break
                            except httpx.HTTPError:
                                pass
                            if process.poll() is not None:
                                raise RuntimeError("Owned verification backend exited; inspect its private log")
                            await asyncio.sleep(0.1)
                        else:
                            raise RuntimeError("Backend startup timed out")
                        browser = await playwright.chromium.launch(headless=True)
                        try:
                            page = await browser.new_page(viewport={"width": 1366, "height": 768}, reduced_motion="reduce")
                            errors: list[str] = []
                            page.on("pageerror", lambda error: errors.append(str(error)))
                            await page.add_init_script("window.pywebview={api:{get_bootstrap:async()=>(" + json.dumps({"api_url": api_url, "session_token": token}) + ")}};")
                            await page.goto(f"http://127.0.0.1:{assets.server_port}/_launch/{assets.ui_capability}")
                            await page.get_by_role("button", name="Settings", exact=True).click()
                            await page.get_by_role("button", name="Android Companion", exact=True).click()
                            if cycle == 0:
                                assert (await client.get(api_url + "/companion/devices")).status_code == 401
                                await page.get_by_role("button", name="Review pairing", exact=True).click()
                                await expect(page.get_by_role("dialog")).to_contain_text("No phone or computer automation permission")
                                async with page.expect_response(lambda response: response.url.endswith("/companion/pairings") and response.request.method == "POST") as pending:
                                    await page.get_by_role("button", name="Confirm this change", exact=True).click()
                                pairing = await (await pending.value).json()
                                assert len(pairing["code"]) == 6
                                enrolled = await client.post(api_url + "/companion/device/enroll", headers={"Authorization": "Bearer " + pairing["code"]}, json={})
                                enrolled.raise_for_status()
                                device_token = enrolled.json()["token"]
                                assert (await client.post(api_url + "/companion/device/enroll", headers={"Authorization": "Bearer " + pairing["code"]}, json={})).status_code == 401
                                headers = {"Authorization": "Bearer " + device_token}
                                assert (await client.get(api_url + "/status", headers=headers)).status_code == 401
                                status = await client.get(api_url + "/companion/device/status", headers=headers)
                                status.raise_for_status()
                                assert status.json()["scope"] == "chat_only"
                                print("PASS real HUD exact pairing approval; one-use exchange; device credential cannot access desktop status")
                                clock = await client.post(api_url + "/companion/device/chat", headers=headers, json={"text": "What time is it?"})
                                clock.raise_for_status()
                                assert clock.json()["source"] == "system_clock"
                                print("PASS real system clock:", clock.json()["text"])
                                reply = await client.post(api_url + "/companion/device/chat", headers=headers, json={"text": "Explain RAM in one short sentence."})
                                reply.raise_for_status()
                                assert reply.json()["source"] == "local_model" and reply.json()["text"].strip()
                                print("PASS real local AI:", reply.json()["model"], reply.json()["text"])
                            else:
                                headers = {"Authorization": "Bearer " + device_token}
                                assert (await client.get(api_url + "/companion/device/status", headers=headers)).status_code == 200
                                print("PASS device credential survived a full backend process restart")
                                await page.get_by_role("button", name="Review revocation", exact=True).click()
                                await expect(page.get_by_role("dialog")).to_contain_text("cancel its active chat")
                                await page.get_by_role("button", name="Confirm this change", exact=True).click()
                                await expect(page.get_by_text("Revoked ·", exact=False)).to_be_visible()
                                assert (await client.get(api_url + "/companion/device/status", headers=headers)).status_code == 401
                                await page.screenshot(path=str(output), full_page=True)
                                print("PASS real HUD revocation; the old device credential is immediately rejected")
                            assert not errors, errors
                        finally:
                            await browser.close()
                    finally:
                        if process.poll() is None:
                            assert process.stdin is not None
                            process.stdin.write(b"stop\n"); process.stdin.flush(); process.stdin.close()
                        process.wait(timeout=25)
                        assert process.returncode == 0
            print("PASS two distinct backend processes; graceful shutdown; zero uncaught browser errors")
            print("Screenshot:", output)
            print("Isolated runtime:", runtime)
    finally:
        assets.shutdown(); assets.server_close()


if __name__ == "__main__":
    asyncio.run(verify())
