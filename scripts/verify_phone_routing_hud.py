"""Real compiled HUD and isolated backend check; no phone, model or OS action."""

import asyncio
import functools
import json
import os
import socket
import threading
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("routing-hud-" + uuid.uuid4().hex)
runtime.mkdir(parents=True)
os.environ["JARVIS_DATA_DIR"] = str(runtime / "data")
os.environ["JARVIS_SECRETS_DIR"] = str(runtime / "secrets")

import uvicorn  # noqa: E402
from playwright.async_api import async_playwright, expect  # noqa: E402

from backend.api.app import create_app  # noqa: E402
from backend.core.config import get_settings  # noqa: E402
from backend.desktop.runtime import AssetHandler, AssetServer  # noqa: E402


async def main() -> None:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    get_settings().server.port = port
    backend = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=backend.run, kwargs={"sockets": [sock]}, daemon=True)
    assets = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    asset_thread = threading.Thread(target=assets.serve_forever, daemon=True)
    asset_thread.start()
    thread.start()
    try:
        for _ in range(100):
            if backend.started:
                break
            await asyncio.sleep(.1)
        assert backend.started
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            try:
                page = await browser.new_page(viewport={"width": 1366, "height": 768})
                errors: list[str] = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                origin = f"http://127.0.0.1:{assets.server_port}"
                await page.context.add_cookies([{"name": "jarvis_ui", "value": assets.ui_capability,
                                                "url": origin, "httpOnly": True, "sameSite": "Strict"}])
                bootstrap = json.dumps({"api_url": f"http://127.0.0.1:{port}",
                                        "session_token": get_settings().security.session_token})
                await page.add_init_script("window.pywebview={api:{get_bootstrap:async()=> (" + bootstrap + ")}};")
                await page.goto(origin + "/index.html?desktop=1")
                await expect(page.get_by_text("CORE CONNECTED", exact=True)).to_be_visible(timeout=30000)
                await page.get_by_role("textbox", name="Message JARVIS or enter directive").fill("turn of my phone")
                await page.get_by_role("button", name="Send message", exact=True).click()
                status = page.get_by_label("Device task status")
                await expect(status).to_contain_text("PHONE")
                await expect(status).to_contain_text("unsupported")
                await expect(status).to_contain_text("No phone or PC action was executed")
                await expect(status).not_to_contain_text("completed")
                await expect(page.get_by_role("log", name="Messages stream")).to_contain_text("unavailable in this build")
                await page.screenshot(path=str(runtime / "unsupported-phone-control.png"))
                assert not errors, errors
                print("PASS compiled HUD + real isolated authenticated backend: exact typo shows PHONE / unsupported / no action; chat states unavailable; zero page errors", flush=True)
                print("Screenshot:", runtime / "unsupported-phone-control.png", flush=True)
                print("LIMIT isolated browser acceptance; no physical phone or microphone test", flush=True)
            finally:
                await browser.close()
    finally:
        backend.should_exit = True
        await asyncio.to_thread(thread.join, 15)
        assets.shutdown()
        assets.server_close()
        asset_thread.join(5)
        assert not thread.is_alive() and not asset_thread.is_alive(), "Isolated servers did not close"
        print("PASS isolated servers stopped normally", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
