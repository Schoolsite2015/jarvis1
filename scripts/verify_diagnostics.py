"""Production UI + isolated real backend; no fabricated diagnostic/benchmark results."""

import asyncio
import functools
import json
import os
import shutil
import socket
import sqlite3
import threading
import uuid
from pathlib import Path

import httpx
import uvicorn
from playwright.async_api import async_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


async def verify() -> None:
    local = Path(os.environ["LOCALAPPDATA"]) / "JARVIS"
    runtime = local / "test-runs" / ("diagnostics-e2e-" + uuid.uuid4().hex)
    os.environ.update(JARVIS_DATA_DIR=str(runtime / "data"), JARVIS_SECRETS_DIR=str(runtime / "secrets"))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    os.environ["JARVIS_PORT"] = str(port)

    from backend.desktop.runtime import AssetHandler, AssetServer

    assets = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    os.environ["JARVIS_FRONTEND_PORT"] = str(assets.server_port)

    from backend.api.app import app
    from backend.brain.benchmark import latest_benchmark_path
    from backend.core.config import get_settings

    measured_file = local / "data/benchmarks/latest_benchmark.json"
    measurements = json.loads(measured_file.read_text(encoding="utf-8"))
    assert measurements and measurements[0]["measurement_source"] == "ollama_eval_metrics"
    latest_benchmark_path().parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(measured_file, latest_benchmark_path())
    api_url = f"http://127.0.0.1:{port}"
    token = get_settings().security.session_token
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    backend = threading.Thread(target=server.run, daemon=True)
    backend.start()
    asset_thread = threading.Thread(target=assets.serve_forever, daemon=True)
    asset_thread.start()
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            for _ in range(100):
                try:
                    if (await client.get(api_url + "/health")).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(0.1)
            else:
                raise RuntimeError("Isolated diagnostics backend failed to start")
            assert (await client.get(api_url + "/brain/benchmark/latest")).status_code == 401
        print("PASS isolated backend: authenticated benchmark history; no live user database used")
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            page = await browser.new_page(viewport={"width": 1280, "height": 720}, reduced_motion="reduce")
            errors: list[str] = []
            connected = asyncio.Event()
            def on_frame(payload: str | bytes) -> None:
                if json.loads(payload).get("type") == "connection_ack":
                    connected.set()
            page.on("websocket", lambda connection: connection.on("framereceived", on_frame))
            page.on("pageerror", lambda error: errors.append(str(error)))
            # Test harness supplies only the real session bootstrap; services/results remain real.
            await page.add_init_script("window.pywebview={api:{get_bootstrap:async()=>(" +
                                       json.dumps({"api_url": api_url, "session_token": token, "desktop": True}) + ")}};")
            await page.goto(f"http://127.0.0.1:{assets.server_port}/_launch/{assets.ui_capability}")
            await asyncio.wait_for(connected.wait(), timeout=30)
            await page.get_by_role("button", name="Settings", exact=True).click()
            await page.get_by_role("button", name="System Health", exact=True).click()
            await page.get_by_role("button", name="Run Diagnostics", exact=True).click()
            await expect(page.get_by_text("Live backend status:", exact=False)).to_be_visible()
            await expect(page.get_by_text(f"at 127.0.0.1:{port}", exact=False)).to_be_visible()
            print("PASS real Settings diagnostics: rendered current authenticated backend status")
            await page.get_by_role("button", name="Data & Privacy", exact=True).click()
            async with page.expect_response(lambda response: response.url == api_url + "/system/backup") as pending:
                await page.get_by_role("button", name="Snapshot Now", exact=True).click()
            response = await pending.value
            assert response.status == 200
            backup_path = Path((await response.json())["backup_path"])
            assert backup_path.is_relative_to(runtime / "data") and backup_path.is_file()
            with sqlite3.connect(str(backup_path)) as snapshot:
                assert snapshot.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            await expect(page.get_by_text(f"Database snapshot created: {backup_path}", exact=True)).to_be_visible()
            print("PASS real Snapshot Now: SQLite file exists; independent integrity_check=ok; exact path displayed")
            await page.get_by_role("button", name="Models & Brain", exact=True).click()
            async with httpx.AsyncClient(timeout=5) as client:
                roles = await client.get(api_url + "/brain/router/config", headers={"Authorization": f"Bearer {token}"})
                roles.raise_for_status()
            await expect(page.get_by_label("Model role assignments").get_by_text(roles.json()["fast_chat"], exact=True).first).to_be_visible()
            print("PASS real model role display matches authenticated backend after provider discovery")
            value = measurements[0]
            await expect(page.get_by_text(f"{value['tokens_per_sec']:.1f} tok/s", exact=True)).to_be_visible()
            await expect(page.get_by_text("Sampled Ollama RSS", exact=True)).to_be_visible()
            print("PASS real benchmark history: CLI measurement -> AppData JSON -> authenticated API -> production settings panel")
            connected.clear()
            await page.reload()
            await asyncio.wait_for(connected.wait(), timeout=30)
            await page.get_by_role("button", name="Settings", exact=True).click()
            await expect(page.get_by_text(f"{value['tokens_per_sec']:.1f} tok/s", exact=True)).to_be_visible()
            print("PASS completed benchmark restored after full UI reload")
            output = local / "development-evidence/diagnostics-models.png"
            await page.get_by_label("Local model benchmark results").scroll_into_view_if_needed()
            await page.screenshot(path=str(output), full_page=True)
            assert not errors, errors
            print("PASS production UI: zero uncaught JavaScript errors")
            print("Screenshot:", output)
            await browser.close()
    finally:
        assets.shutdown()
        assets.server_close()
        server.should_exit = True
        backend.join(timeout=10)
        assert not backend.is_alive(), "Owned diagnostics backend did not shut down gracefully"


if __name__ == "__main__":
    asyncio.run(verify())
