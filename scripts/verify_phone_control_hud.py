"""Real compiled HUD/auth/grant-preview acceptance with an isolated test device.

This does not connect to a physical phone or enable any real device permission.
"""

import asyncio
import functools
import json
import os
import socket
import threading
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("phone-hud-" + uuid.uuid4().hex)
runtime.mkdir(parents=True)
os.environ["JARVIS_DATA_DIR"] = str(runtime / "data")
os.environ["JARVIS_SECRETS_DIR"] = str(runtime / "secrets")

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from playwright.async_api import async_playwright, expect  # noqa: E402

from backend.api.app import create_app  # noqa: E402
from backend.companion import companion_service  # noqa: E402
from backend.core.config import get_settings  # noqa: E402
from backend.desktop.runtime import AssetHandler, AssetServer  # noqa: E402


async def main() -> None:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    get_settings().server.port = port
    token = get_settings().security.session_token
    backend = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=backend.run, kwargs={"sockets": [sock]}, daemon=True)
    assets = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    threading.Thread(target=assets.serve_forever, daemon=True).start()
    thread.start()
    try:
        for _ in range(100):
            if backend.started:
                break
            await asyncio.sleep(.1)
        assert backend.started
        api = f"http://127.0.0.1:{port}"
        async with httpx.AsyncClient(timeout=20, headers={"Authorization": "Bearer " + token}) as client:
            code = companion_service.issue_code("Operator protocol test fixture")
            enrolled = await client.post(api + "/companion/device/enroll", json={}, headers={"Authorization": "Bearer " + code})
            assert enrolled.status_code == 200
            device = enrolled.json()
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            page = await browser.new_page(viewport={"width": 1366, "height": 768})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            origin = f"http://127.0.0.1:{assets.server_port}"
            await page.context.add_cookies([{"name": "jarvis_ui", "value": assets.ui_capability, "url": origin,
                                            "httpOnly": True, "sameSite": "Strict"}])
            bootstrap = json.dumps({"api_url": api, "session_token": token})
            await page.add_init_script("window.pywebview={api:{get_bootstrap:async()=> (" + bootstrap + ")}};")
            await page.goto(origin + "/index.html?desktop=1")
            await expect(page.get_by_text("CORE CONNECTED", exact=True)).to_be_visible(timeout=30000)
            await page.get_by_role("button", name="SETTINGS", exact=True).click()
            await page.get_by_role("button", name="Android Companion", exact=True).click()
            panel = page.get_by_role("region", name="Phone app control")
            await expect(panel).to_contain_text("Operator protocol test fixture")
            await expect(panel.get_by_role("button", name="Open phone app", exact=True)).to_be_disabled()
            await panel.get_by_role("button", name="Review enable app control", exact=True).click()
            dialog = panel.get_by_role("dialog", name="Confirm phone control")
            await expect(dialog).to_contain_text(device["device_id"])
            await expect(dialog).to_contain_text("15-minute")
            await page.screenshot(path=str(runtime / "phone-control-grant-preview.png"))
            await dialog.get_by_role("button", name="Cancel", exact=True).click()
            await expect(dialog).not_to_be_visible()
            async with httpx.AsyncClient(timeout=20) as client:
                denied = await client.post(api + "/companion/device/control/poll", headers={"Authorization": "Bearer " + device["token"]},
                                           json={"session_id": "isolated-test-session", "start": True, "ready": True})
                assert denied.status_code == 200 and not denied.json()["active"]
            assert not errors, errors
            print("PASS real production HUD: authenticated paired fixture, exact grant preview, cancellation and disabled phone actions; zero page errors", flush=True)
            print("PASS chat-only device cannot start control after cancellation", flush=True)
            print("SCREENSHOT", runtime / "phone-control-grant-preview.png", flush=True)
            print("LIMIT test device fixture only; no physical phone, Accessibility grant, installation or OS action", flush=True)
            await browser.close()
    finally:
        backend.should_exit = True
        await asyncio.to_thread(thread.join, 15)
        assets.shutdown()
        sock.close()
        assert not thread.is_alive()
        print("PASS isolated backend stopped gracefully; native JARVIS untouched", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
