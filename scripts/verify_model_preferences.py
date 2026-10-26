"""Real production HUD/SQLite preference verification across three backend processes."""

import asyncio
import functools
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def serve_worker() -> None:
    import uvicorn

    from backend.api.app import app

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=int(os.environ["JARVIS_PORT"]), log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for line in sys.stdin:
            if line.strip() == "stop":
                break
    finally:
        server.should_exit = True
        thread.join(timeout=15)
        if thread.is_alive():
            raise RuntimeError("Owned verification backend did not shut down gracefully")


async def verify() -> None:
    from playwright.async_api import async_playwright, expect

    from backend.desktop.runtime import AssetHandler, AssetServer

    local = Path(os.environ["LOCALAPPDATA"]) / "JARVIS"
    runtime = local / "test-runs" / ("model-preferences-real-" + uuid.uuid4().hex)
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
    headers = {"Authorization": "Bearer " + token}
    pids: list[int] = []
    selected: str | None = None
    output = local / "development-evidence/model-preferences-restored.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        async with async_playwright() as playwright, httpx.AsyncClient(timeout=5) as client:
            for cycle in range(3):
                with (runtime / f"backend-{cycle}.log").open("wb") as log:
                    process = subprocess.Popen([sys.executable, "-u", str(Path(__file__).resolve()), "--serve"],
                                               cwd=ROOT, env=environment, stdin=subprocess.PIPE,
                                               stdout=log, stderr=subprocess.STDOUT,
                                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                    pids.append(process.pid)
                    try:
                        for attempt in range(100):
                            try:
                                probe = await client.get(api_url + "/health")
                                if probe.status_code == 200:
                                    break
                            except httpx.HTTPError:
                                pass
                            if process.poll() is not None:
                                raise RuntimeError("Verification backend exited; inspect private runtime log")
                            await asyncio.sleep(0.1)
                        else:
                            raise RuntimeError("Verification backend startup timed out")
                        assert (await client.get(api_url + "/brain/router/config")).status_code == 401
                        browser = await playwright.chromium.launch(headless=True)
                        try:
                            page = await browser.new_page(viewport={"width": 1280, "height": 720}, reduced_motion="reduce")
                            ready, saved = asyncio.Event(), asyncio.Event()
                            ack: dict = {}
                            errors: list[str] = []
                            def frame(payload: str | bytes) -> None:
                                event = json.loads(payload)
                                if event.get("type") == "connection_ack":
                                    ack.update(event)
                                    ready.set()
                                if event.get("type") == "model_selected" and event.get("persisted") is True:
                                    saved.set()
                            page.on("websocket", lambda connection: connection.on("framereceived", frame))
                            page.on("pageerror", lambda error: errors.append(str(error)))
                            await page.add_init_script("window.pywebview={api:{get_bootstrap:async()=>(" +
                                                       json.dumps({"api_url": api_url, "session_token": token}) + ")}};")
                            await page.goto(f"http://127.0.0.1:{assets.server_port}/_launch/{assets.ui_capability}")
                            await asyncio.wait_for(ready.wait(), timeout=30)
                            if cycle == 0:
                                installed = ack["installed_models"]
                                choices = [name for name in installed if name != ack["active_model"] and not any(word in name.lower() for word in ("dolphin", "uncensored", "abliterated"))]
                                if not choices:
                                    raise RuntimeError("Need two installed models to verify a choice different from automatic discovery")
                                selected = "qwen2.5:3b" if "qwen2.5:3b" in choices else choices[0]
                                await page.get_by_role("button", name="Settings", exact=True).click()
                                await page.get_by_role("button", name=re.compile("^" + re.escape(selected) + r"\s+Click to select$")).click()
                                await asyncio.wait_for(saved.wait(), timeout=10)
                                await expect(page.get_by_text("Saved fast chat model: " + selected, exact=True)).to_be_visible()
                                config = await client.get(api_url + "/brain/router/config", headers=headers)
                                assert config.json()["fast_chat"] == selected
                                print("PASS real production model selector: SQLite commit acknowledged and rendered; selected=", selected)
                            else:
                                assert ack["active_model"] == selected
                                config = await client.get(api_url + "/brain/router/config", headers=headers)
                                assert config.json()["fast_chat"] == selected
                                print("PASS real fresh backend process", cycle + 1, ": saved fast-chat preference survived startup and discovery")
                                if cycle == 1:
                                    updated = await client.post(api_url + "/brain/router/config", headers=headers,
                                                                json={"reasoning": selected, "tool_calling": selected})
                                    updated.raise_for_status()
                                    assert updated.json()["config"]["reasoning"] == selected
                                    print("PASS real authenticated REST role update: reasoning and tool choices saved together")
                                else:
                                    assert config.json()["reasoning"] == selected and config.json()["tool_calling"] == selected
                                    rejected = await client.post(api_url + "/brain/router/config", headers=headers,
                                                                json={"fast_chat": "qwen3:0.6b", "tool_calling": "dolphin3:8b"})
                                    assert rejected.status_code == 400
                                    unchanged = await client.get(api_url + "/brain/router/config", headers=headers)
                                    assert unchanged.json() == config.json()
                                    print("PASS real full restart: all three saved roles restored; blocked mixed update changed nothing")
                                    await page.get_by_role("button", name="Settings", exact=True).click()
                                    await page.get_by_label("Model role assignments").scroll_into_view_if_needed()
                                    await page.screenshot(path=str(output), full_page=True)
                            assert not errors, errors
                        finally:
                            await browser.close()
                    finally:
                        if process.poll() is None:
                            assert process.stdin is not None
                            process.stdin.write(b"stop\n")
                            process.stdin.flush()
                            process.stdin.close()
                        process.wait(timeout=25)
                        assert process.returncode == 0, "Owned backend shutdown failed"
            assert len(set(pids)) == 3
            print("PASS three distinct backend processes; graceful shutdown; zero uncaught browser errors")
            print("Screenshot:", output)
            print("Isolated runtime:", runtime)
    finally:
        assets.shutdown()
        assets.server_close()


if __name__ == "__main__":
    if "--serve" in sys.argv:
        serve_worker()
    else:
        asyncio.run(verify())
