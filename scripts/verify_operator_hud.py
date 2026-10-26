"""Real authenticated HUD/API acceptance using an isolated local backend."""

import asyncio
import functools
import json
import os
import socket
import subprocess
import sys
import threading
import uuid
from pathlib import Path

import httpx
from playwright.async_api import async_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("operator-hud-" + uuid.uuid4().hex)
runtime.mkdir(parents=True)
os.environ["JARVIS_DATA_DIR"] = str(runtime / "data")
os.environ["JARVIS_SECRETS_DIR"] = str(runtime / "secrets")

from backend.core.config import get_settings  # noqa: E402
from backend.desktop.runtime import AssetHandler, AssetServer  # noqa: E402


async def main() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    os.environ["JARVIS_PORT"] = str(port)
    token = get_settings().security.session_token
    api = f"http://127.0.0.1:{port}"
    headers = {"Authorization": "Bearer " + token}
    log = (runtime / "backend.log").open("w", encoding="utf-8")
    backend = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.api.app:app", "--host", "127.0.0.1", "--port", str(port)],
                               cwd=ROOT, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
    server = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            for attempt in range(60):
                try:
                    response = await client.get(api + "/operator/apps")
                    break
                except httpx.ConnectError:
                    await asyncio.sleep(0.25)
            else:
                raise RuntimeError("Isolated backend unavailable; inspect " + str(runtime / "backend.log"))
            assert response.status_code == 401
            apps = await client.get(api + "/operator/apps", headers=headers)
            assert apps.status_code == 200
            print("PASS real application API authentication: 401 without token, 200 with token", flush=True)
            task_id = str(uuid.uuid4())
            results = await asyncio.gather(*(client.post(api + "/operator/command", headers=headers,
                json={"prompt": "Open Calculator", "task_id": task_id}) for _ in range(20)))
            data = [result.json() for result in results]
            assert all(result.status_code == 200 for result in results)
            assert sum(not result.get("duplicate") for result in data) == 1
            runs = (await client.get(api + "/operator/workflows", headers=headers)).json()
            assert len(runs) == 1 and runs[0]["status"] == "completed", runs
            assert len(runs[0]["step_results"]) == 1
            print("PASS real HTTP: 20 concurrent deliveries -> one task, one completed launch step", flush=True)
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            context = await browser.new_context(viewport={"width": 1366, "height": 768}, reduced_motion="reduce")
            await context.add_cookies([{"name": "jarvis_ui", "value": server.ui_capability, "url": origin,
                                       "httpOnly": True, "sameSite": "Strict"}])
            bootstrap = json.dumps({"api_url": api, "session_token": token})
            await context.add_init_script("window.pywebview = {api: {get_bootstrap: async () => (" + bootstrap + ")}};")
            page = await context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            await page.goto(origin + "/index.html?desktop=1")
            await page.get_by_text("CORE CONNECTED", exact=True).wait_for(timeout=30000)
            await page.get_by_role("button", name="ACTIVITY", exact=True).click()
            await page.get_by_role("button", name="Operator Workflows").click()
            panel = page.get_by_role("region", name="Application index")
            await expect(panel).to_contain_text("discovered", timeout=30000)
            await panel.get_by_label("Search applications").fill("WhatsApp")
            await expect(panel).to_contain_text("WhatsApp")
            await expect(panel).to_contain_text("Enabled")
            await panel.get_by_role("button", name="Refresh applications").click()
            await expect(panel.get_by_role("button", name="Refresh applications")).to_be_enabled(timeout=30000)
            screenshot = runtime / "application-index.png"
            await page.screenshot(path=str(screenshot))
            assert not errors, errors
            print("PASS real production HUD: authenticated inventory, search, refresh, permission labels; no browser errors", flush=True)
            print("SCREENSHOT", screenshot, flush=True)
            await browser.close()
    finally:
        server.shutdown()
        backend.terminate()
        try:
            backend.wait(timeout=10)
        except subprocess.TimeoutExpired:
            backend.kill()
            backend.wait(timeout=5)
        log.close()


if __name__ == "__main__":
    asyncio.run(main())
