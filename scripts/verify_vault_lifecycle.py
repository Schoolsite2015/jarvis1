"""Production HUD/HTTP/DPAPI/SQLite archive, review-date and restart acceptance."""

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
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import httpx
from playwright.async_api import async_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("vault-lifecycle-live-" + uuid.uuid4().hex)
runtime.mkdir(parents=True)
os.environ["JARVIS_DATA_DIR"] = str(runtime / "data")
os.environ["JARVIS_SECRETS_DIR"] = str(runtime / "secrets")

from backend.core.config import get_settings  # noqa: E402
from backend.desktop.runtime import AssetHandler, AssetServer  # noqa: E402
from backend.scheduler.time_utils import now_in_tz  # noqa: E402


async def main() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    os.environ["JARVIS_PORT"] = str(port)
    token = get_settings().security.session_token
    api = f"http://127.0.0.1:{port}"
    headers = {"Authorization": "Bearer " + token}
    log = (runtime / "backend.log").open("w", encoding="utf-8")
    store = runtime / "secrets/private_vault/vault.db"

    def query(sql, path=store):
        with closing(sqlite3.connect(path)) as connection:
            connection.row_factory = sqlite3.Row
            return [dict(row) for row in connection.execute(sql)]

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
    label = "Disposable lifecycle " + uuid.uuid4().hex[:12]
    values = ["Disposable lifecycle value " + uuid.uuid4().hex for _ in range(3)]
    today = now_in_tz().date().isoformat()
    future = (now_in_tz().date() + timedelta(days=7)).isoformat()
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
            assert (await client.get(api + "/vault/archived")).status_code == 401
            assert (await client.post(api + "/vault/lifecycle", json={})).status_code == 401
            print("PASS real HTTP: archive catalog and lifecycle actions reject unauthenticated requests", flush=True)
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch()
                context = await browser.new_context(viewport={"width": 1500, "height": 1100})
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
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await expect(page.get_by_label("Private value", exact=True)).to_be_enabled()
                await page.get_by_label("Entry label", exact=True).fill(label)
                await page.get_by_label("Private value", exact=True).fill(values[0])
                await page.get_by_role("button", name="Stage encrypted entry · preview save", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_text("Encrypted entry saved and verified.", exact=True).wait_for()
                await page.get_by_role("button", name="Correct entry", exact=True).click()
                await page.get_by_label("Private value", exact=True).fill(values[1])
                await page.get_by_role("button", name="Stage encrypted correction · preview save", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_text("Encrypted correction saved and verified. Every prior version is preserved.", exact=True).wait_for()
                original = query("SELECT * FROM entries")
                versions = query("SELECT * FROM entry_versions")
                receipts = query("SELECT * FROM version_changes")
                master = query("SELECT * FROM vault_meta")[0]

                await page.get_by_label("Review date for " + label, exact=True).fill(today)
                async with page.expect_request(lambda request: request.method == "POST" and request.url == api + "/vault/lifecycle") as pending_request:
                    await page.get_by_role("button", name="Preview archive entry · T4", exact=True).click()
                request = await pending_request.value
                # Instrument only this disposable test HUD's explicitly created capability.
                auth = dict(headers, **{"X-Jarvis-Vault": request.headers["x-jarvis-vault"], "X-Jarvis-Vault-Client": request.headers["x-jarvis-vault-client"]})
                archive_body = json.loads(request.post_data)
                lease_id = archive_body["lease_id"]
                await page.get_by_role("dialog", name="Vault exact approval").wait_for()
                assert not query("SELECT name FROM sqlite_master WHERE name='vault_lifecycle'")
                assert query("SELECT format FROM vault_meta")[0]["format"] == 2
                assert {row["tier"] for row in query("SELECT tier FROM audit_logs WHERE action='vault_lifecycle_archive'", runtime / "data/jarvis.db")} == {"T4"}
                head = (await client.get(api + "/vault/items", headers=auth)).json()["items"][0]
                reveal_body = {"entry_id": head["id"], "record_hash": head["record_hash"], "lease_id": lease_id}
                old_preview = (await client.post(api + "/vault/reveal", headers=auth, json=reveal_body)).json()
                assert (await client.post(api + f"/approvals/{old_preview['approval_id']}/decision", headers=headers, json={"decision": "approve"})).status_code == 200
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_text("Entry archived. All encrypted versions retained; value and history access blocked.", exact=True).wait_for()
                assert query("SELECT * FROM entries") == original and query("SELECT * FROM entry_versions") == versions
                assert query("SELECT * FROM version_changes") == receipts
                assert query("SELECT * FROM version_changes_m8_snapshot") == receipts
                upgraded = query("SELECT * FROM vault_meta")[0]
                assert upgraded["format"] == 3 and {key: val for key, val in upgraded.items() if key != "format"} == {key: val for key, val in master.items() if key != "format"}
                assert not (await client.get(api + "/vault/items", headers=auth)).json()["items"]
                assert (await client.post(api + "/vault/reveal", headers=auth, json=reveal_body)).status_code == 409
                assert (await client.post(api + "/vault/versions", headers=auth, json={"entry_id": head["id"]})).status_code == 409
                print("PASS real T4 HUD + SQLite: preview makes no migration; approval archives both versions, preserves ciphertext/key/receipts and blocks value/history access", flush=True)

                await page.get_by_role("button", name="Archived entries", exact=True).click()
                await page.get_by_role("button", name="Preview restore archived entry · T2", exact=True).wait_for()
                await expect(page.get_by_role("button", name="Preview single-entry reveal", exact=True)).to_have_count(0)
                await page.get_by_label("Review date for " + label, exact=True).fill(future)
                await page.get_by_role("button", name="Preview review date change", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_text("Manual review date updated. No automatic deletion is enabled.", exact=True).wait_for()
                archived = (await client.get(api + "/vault/archived", headers=auth)).json()["items"][0]
                assert archived["lifecycle"]["archived"] and archived["lifecycle"]["review_on"] == future
                assert len(query("SELECT * FROM entries")) == 1 and len(query("SELECT * FROM entry_versions")) == 1
                await page.get_by_role("button", name="Preview restore archived entry · T2", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_text("Archived entry restored. All encrypted versions preserved.", exact=True).wait_for()
                assert (await client.post(api + "/vault/reveal", headers=auth, json=dict(reveal_body, approval_id=old_preview["approval_id"]))).status_code == 403
                await page.get_by_role("button", name="Active entries", exact=True).click()
                await page.get_by_role("button", name="Correct entry", exact=True).click()
                await page.get_by_label("Private value", exact=True).fill(values[2])
                await page.get_by_role("button", name="Stage encrypted correction · preview save", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_text("Encrypted correction saved and verified. Every prior version is preserved.", exact=True).wait_for()
                await page.get_by_role("button", name="Preview single-entry reveal", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await expect(page.get_by_label("Revealed private value")).to_have_text(values[2])
                print("PASS real T2 HUD: archived review changes preserve data, restoration invalidates old approvals, and format-3 corrections/reveals work", flush=True)
                await page.get_by_role("button", name="Lock and clear display", exact=True).click()
                await expect(page.get_by_label("Revealed private value")).to_have_count(0)
                for _ in range(50):
                    if not (await client.get(api + "/vault/status", headers=headers)).json()["display_shield"]:
                        break
                    await asyncio.sleep(0.1)
                else:
                    raise AssertionError("Private display acknowledgement failed")
                await page.screenshot(path=str(runtime / "vault-lifecycle-locked.png"))
                assert not errors, "Production HUD raised a JavaScript error"
                await browser.close()

            stop(backend)
            backend = start()
            await ready()
            auth = dict(headers, **{"X-Jarvis-Vault-Client": uuid.uuid4().hex})
            state = (await client.get(api + "/vault/status", headers=headers)).json()
            preview = (await client.post(api + "/vault/unlock", headers=auth, json={"expected_state": state["state"]})).json()
            assert (await client.post(api + f"/approvals/{preview['approval_id']}/decision", headers=headers, json={"decision": "approve"})).status_code == 200
            credential = (await client.post(api + "/vault/unlock", headers=auth, json={"expected_state": state["state"], "approval_id": preview["approval_id"]})).json()
            auth["X-Jarvis-Vault"] = credential["capability"]
            head = (await client.get(api + "/vault/items", headers=auth)).json()["items"][0]
            assert head["sequence"] == 3 and head["lifecycle"]["review_on"] == future and head["lifecycle"]["count"] == 3
            assert not head["lifecycle"]["review_due"] and not head["lifecycle"]["archived"]
            history = (await client.post(api + "/vault/versions", headers=auth, json={"entry_id": head["id"]})).json()
            assert len(history["versions"]) == 3
            assert (await client.post(api + "/vault/lock", headers=auth, json={})).status_code == 200
            stop(backend)
            for path in [*runtime.rglob("*.db*"), runtime / "backend.log"]:
                raw = path.read_bytes()
                assert all(marker.encode() not in raw for marker in [label, *values]), "Private marker escaped encrypted storage"
            print("PASS real restart: lifecycle, review date and three content versions persist; no automatic deletion occurred", flush=True)
            print("PASS real privacy: all disposable labels/values absent from database and backend-log bytes", flush=True)
    finally:
        stop(backend)
        assets.shutdown()
        log.close()


if __name__ == "__main__":
    asyncio.run(main())
