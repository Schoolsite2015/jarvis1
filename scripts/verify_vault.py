"""Real production HUD/HTTP/DPAPI/SQLite/restart acceptance using disposable values."""

import asyncio
import functools
import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import uuid
from pathlib import Path

import httpx
from playwright.async_api import async_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("vault-live-" + uuid.uuid4().hex)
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

    def start():
        return subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.api.app:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT, stdout=log, stderr=log, text=True, creationflags=subprocess.CREATE_NO_WINDOW)

    def stop(process):
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)

    assets = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    threading.Thread(target=assets.serve_forever, daemon=True).start()
    backend = start()
    marker = "Disposable value " + uuid.uuid4().hex
    label = "Disposable label " + uuid.uuid4().hex[:12]
    print("REAL isolated runtime:", runtime, flush=True)
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            async def ready():
                for _ in range(100):
                    try:
                        if (await client.get(api + "/vault/status", headers=headers)).status_code == 200:
                            return
                    except httpx.ConnectError:
                        pass
                    await asyncio.sleep(0.2)
                raise RuntimeError("Isolated backend unavailable; inspect private backend.log")

            await ready()
            for method, path in [("GET", "status"), ("POST", "unlock"), ("POST", "lock"), ("GET", "items"), ("POST", "stage"), ("POST", "commit"), ("POST", "reveal"), ("POST", "display-reset")]:
                result = await client.request(method, api + "/vault/" + path, **({"json": {}} if method == "POST" else {}))
                assert result.status_code == 401
            print("PASS real HTTP: all eight vault routes reject unauthenticated requests", flush=True)
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch()
                context = await browser.new_context(viewport={"width": 1440, "height": 1050})
                await context.add_cookies([{"name": "jarvis_ui", "value": assets.ui_capability,
                    "url": f"http://127.0.0.1:{assets.server_port}", "httpOnly": True, "sameSite": "Strict"}])
                await context.add_init_script("window.pywebview={api:{get_bootstrap:async()=> (" + json.dumps({"api_url": api, "session_token": token}) + ")}};")
                page = await context.new_page()
                errors = []
                page.on("pageerror", lambda err: errors.append(str(err)))
                await page.goto(f"http://127.0.0.1:{assets.server_port}/index.html?desktop=1")
                await page.get_by_text("CORE CONNECTED", exact=True).wait_for(timeout=30_000)
                await page.get_by_role("button", name="MEMORY & FILES", exact=True).click()
                await page.get_by_role("button", name="Private Vault", exact=True).click()
                await page.get_by_role("button", name="Create vault · preview", exact=True).click()
                assert not (runtime / "secrets/private_vault/vault.db").exists()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_label("Private value", exact=True).wait_for()
                await expect(page.get_by_label("Private value", exact=True)).to_be_enabled()
                await page.get_by_label("Entry label", exact=True).fill(label)
                await page.get_by_label("Private value", exact=True).fill(marker)
                await page.get_by_role("button", name="Stage encrypted entry · preview save", exact=True).click()
                await page.get_by_role("dialog", name="Vault exact approval").wait_for()
                await expect(page.get_by_label("Private value", exact=True)).to_have_value("")
                store = runtime / "secrets/private_vault/vault.db"
                with sqlite3.connect(store) as connection:
                    assert connection.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == 0
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_role("button", name="Preview single-entry reveal", exact=True).wait_for()
                with sqlite3.connect(store) as connection:
                    assert connection.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == 1
                    assert connection.execute("SELECT preimage FROM creates").fetchone()[0] is None
                status = (await client.get(api + "/vault/status", headers=headers)).json()
                assert status["display_shield"]
                shot = await client.post(api + "/tools/execute", headers=headers, json={"tool_name": "screenshot", "arguments": {}})
                # The standard operator tool route must return a refusal, not a screenshot.
                assert shot.status_code == 200
                assert not shot.json()["success"] and "private vault" in shot.json()["error"]
                print("PASS real HUD + SQLite: preview creates no entry; approval saves one verified ciphertext entry", flush=True)
                await page.get_by_role("button", name="Preview single-entry reveal", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await expect(page.get_by_label("Revealed private value")).to_have_text(marker)
                await page.wait_for_timeout(10_500)
                await expect(page.get_by_label("Revealed private value")).to_have_count(0)
                print("PASS real HUD: exact single-entry reveal automatically hides after ten seconds", flush=True)
                await page.get_by_role("button", name="Lock and clear display", exact=True).click()
                await expect(page.get_by_label("Private value", exact=True)).to_have_count(0)
                for _ in range(40):
                    if not (await client.get(api + "/vault/status", headers=headers)).json()["display_shield"]:
                        break
                    await asyncio.sleep(0.1)
                else:
                    raise AssertionError("Cleared HUD failed to acknowledge display shield")
                await page.screenshot(path=str(runtime / "vault-locked.png"))
                assert not errors, "Production HUD raised a JavaScript error"
                await browser.close()

            stop(backend)
            for path in [*runtime.rglob("*.db*"), runtime / "backend.log"]:
                raw = path.read_bytes()
                assert marker.encode() not in raw and label.encode() not in raw, "Private marker found outside ciphertext"
            backend = start()
            await ready()
            auth = dict(headers, **{"X-Jarvis-Vault-Client": uuid.uuid4().hex})

            async def approve(path, body):
                preview = (await client.post(api + path, headers=auth, json=body)).json()
                assert preview["requires_confirmation"]
                assert (await client.post(api + f"/approvals/{preview['approval_id']}/decision", headers=headers, json={"decision": "approve"})).status_code == 200
                approved_body = dict(body, approval_id=preview["approval_id"])
                completed = await client.post(api + path, headers=auth, json=approved_body)
                assert completed.status_code == 200
                return completed.json(), approved_body

            status = (await client.get(api + "/vault/status", headers=headers)).json()
            assert not status["unlocked"]
            access, _ = await approve("/vault/unlock", {"expected_state": status["state"]})
            auth["X-Jarvis-Vault"] = access["capability"]
            catalog = (await client.get(api + "/vault/items", headers=auth)).json()["items"]
            assert len(catalog) == 1 and catalog[0]["label"] == label and "value" not in catalog[0]
            result, used = await approve("/vault/reveal", {"entry_id": catalog[0]["id"], "record_hash": catalog[0]["record_hash"], "lease_id": access["lease_id"]})
            assert result["value"] == marker
            assert (await client.post(api + "/vault/reveal", headers=auth, json=used)).status_code == 403
            print("PASS real backend restart: current-user DPAPI reopens persisted ciphertext; reveal ticket replay is rejected", flush=True)
            stop(backend)  # Deliberately leave this HTTP test client's display claim unacknowledged.
            backend = start()
            await ready()
            status = (await client.get(api + "/vault/status", headers=headers)).json()
            assert status["display_shield"] and not status["unlocked"]
            assert (await client.get(api + "/vault/items", headers=auth)).status_code == 403
            recovered, _ = await approve("/vault/display-reset", {"display_state": status["display_state"]})
            assert recovered["cleared"]
            assert not (await client.get(api + "/vault/status", headers=headers)).json()["display_shield"]
            with sqlite3.connect(runtime / "secrets/private_vault/vault.db") as connection:
                assert connection.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == 1
                assert connection.execute("SELECT COUNT(*) FROM display_resets").fetchone()[0] == 1
            print("PASS real restart privacy: abandoned display claim stays shielded; exact T4 recovery preserves the entry and a display-claim snapshot", flush=True)
            stop(backend)
            for path in [*runtime.rglob("*.db*"), runtime / "backend.log"]:
                raw = path.read_bytes()
                assert marker.encode() not in raw and label.encode() not in raw, "Private marker found outside ciphertext"
            print("PASS real storage/log privacy: disposable label and value absent from all runtime DB and backend log bytes", flush=True)
    finally:
        stop(backend)
        assets.shutdown()
        log.close()


if __name__ == "__main__":
    asyncio.run(main())
