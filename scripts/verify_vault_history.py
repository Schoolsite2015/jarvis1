"""Real production HUD + HTTP + DPAPI/SQLite acceptance for immutable versions."""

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
from pathlib import Path

import httpx
from playwright.async_api import async_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("vault-history-live-" + uuid.uuid4().hex)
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
    store = runtime / "secrets/private_vault/vault.db"

    def query(sql):
        with closing(sqlite3.connect(store)) as connection:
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
    labels = ["Disposable original " + uuid.uuid4().hex[:12], "Disposable correction " + uuid.uuid4().hex[:12]]
    values = ["Disposable original value " + uuid.uuid4().hex, "Disposable correction value " + uuid.uuid4().hex]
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
            for path in ("/versions", "/versions/stage", "/versions/commit", "/versions/restore"):
                assert (await client.post(api + "/vault" + path, json={})).status_code == 401
            print("PASS real HTTP: four new version routes reject unauthenticated requests", flush=True)
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch()
                context = await browser.new_context(viewport={"width": 1440, "height": 1100})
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
                await page.get_by_label("Entry label", exact=True).fill(labels[0])
                await page.get_by_label("Private value", exact=True).fill(values[0])
                await page.get_by_role("button", name="Stage encrypted entry · preview save", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_text("Encrypted entry saved and verified.", exact=True).wait_for()
                original = query("SELECT * FROM entries")
                master = query("SELECT * FROM vault_meta")
                assert not query("SELECT name FROM sqlite_master WHERE name='entry_versions'")

                await page.get_by_role("button", name="Correct entry", exact=True).click()
                await expect(page.get_by_label("Private value", exact=True)).to_have_value("")
                await page.get_by_label("Entry label", exact=True).fill(labels[1])
                await page.get_by_label("Private value", exact=True).fill(values[1])
                await page.get_by_role("button", name="Stage encrypted correction · preview save", exact=True).click()
                await page.get_by_role("dialog", name="Vault exact approval").wait_for()
                assert not query("SELECT name FROM sqlite_master WHERE name='entry_versions'")
                await expect(page.get_by_label("Private value", exact=True)).to_have_value("")
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_text("Encrypted correction saved and verified. Every prior version is preserved.", exact=True).wait_for()
                corrected = query("SELECT * FROM entry_versions")[0]
                assert corrected["sequence"] == 2 and query("SELECT * FROM entries") == original
                updated_master = query("SELECT * FROM vault_meta")
                assert updated_master[0]["format"] == 2
                assert {key: value for key, value in updated_master[0].items() if key != "format"} == {key: value for key, value in master[0].items() if key != "format"}
                snapshot = json.loads(query("SELECT preimage FROM version_changes")[0]["preimage"])
                assert snapshot["value_cipher"] == original[0]["value_cipher"].hex()
                print("PASS real HUD + SQLite: legacy root remains byte-identical; correction approval atomically adds version 2 and its ciphertext preimage", flush=True)

                await page.get_by_role("button", name="Preview single-entry reveal", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await expect(page.get_by_label("Revealed private value")).to_have_text(values[1])
                await page.get_by_role("button", name="Hide now", exact=True).click()
                await page.get_by_role("button", name="View encrypted version history", exact=True).click()
                history = page.get_by_role("region", name="Vault version history")
                await history.wait_for()
                text = await history.inner_text()
                assert all(value not in text for value in values + labels)
                await page.get_by_role("button", name="Preview reveal version 1", exact=True).click()
                await expect(page.get_by_label("Revealed private value")).to_have_count(0)
                await expect(page.get_by_role("dialog", name="Vault exact approval")).to_contain_text("Reveal version 1 · historical")
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await expect(page.get_by_label("Revealed private value")).to_have_text(values[0])
                await page.get_by_role("button", name="Hide now", exact=True).click()
                await page.get_by_role("button", name="Preview restore version 1", exact=True).click()
                await page.get_by_role("dialog", name="Vault exact approval").wait_for()
                assert len(query("SELECT * FROM entry_versions")) == 1
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_text("Historical version restored as a new encrypted version. Every prior version is preserved.", exact=True).wait_for()
                versions = query("SELECT * FROM entry_versions ORDER BY sequence")
                assert len(versions) == 2 and versions[1]["sequence"] == 3
                assert versions[1]["restored_id"] == original[0]["id"] and versions[0] == corrected
                assert query("SELECT * FROM entries") == original
                assert len(query("SELECT * FROM version_changes")) == 2
                await page.get_by_role("button", name="Preview single-entry reveal", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await expect(page.get_by_label("Revealed private value")).to_have_text(values[0])
                print("PASS real HUD: metadata-only history, separately approved historical reveal, and exact restore append version 3 without replacing versions 1 or 2", flush=True)
                await page.get_by_role("button", name="Lock and clear display", exact=True).click()
                await expect(page.get_by_label("Revealed private value")).to_have_count(0)
                for _ in range(50):
                    if not (await client.get(api + "/vault/status", headers=headers)).json()["display_shield"]:
                        break
                    await asyncio.sleep(0.1)
                else:
                    raise AssertionError("Locked HUD did not acknowledge clearing private content")
                await page.screenshot(path=str(runtime / "vault-history-locked.png"))
                assert not errors, "Production HUD raised a JavaScript error"
                await browser.close()

            stop(backend)
            backend = start()
            await ready()
            auth = dict(headers, **{"X-Jarvis-Vault-Client": uuid.uuid4().hex})

            async def approve(path, arguments):
                preview = (await client.post(api + path, headers=auth, json=arguments)).json()
                assert preview["requires_confirmation"]
                assert (await client.post(api + f"/approvals/{preview['approval_id']}/decision", headers=headers, json={"decision": "approve"})).status_code == 200
                body = dict(arguments, approval_id=preview["approval_id"])
                result = await client.post(api + path, headers=auth, json=body)
                assert result.status_code == 200
                return result.json(), body

            state = (await client.get(api + "/vault/status", headers=headers)).json()
            access, _ = await approve("/vault/unlock", {"expected_state": state["state"]})
            auth["X-Jarvis-Vault"] = access["capability"]
            head = (await client.get(api + "/vault/items", headers=auth)).json()["items"][0]
            assert head["sequence"] == 3 and head["label"] == labels[0]
            history = (await client.post(api + "/vault/versions", headers=auth, json={"entry_id": head["id"]})).json()
            assert [row["sequence"] for row in history["versions"]] == [3, 2, 1]
            revealed, used = await approve("/vault/reveal", {"entry_id": head["id"], "record_hash": head["record_hash"], "lease_id": access["lease_id"]})
            assert revealed["value"] == values[0]
            assert (await client.post(api + "/vault/reveal", headers=auth, json=used)).status_code == 403
            stale = {"entry_id": original[0]["id"], "record_hash": "stale", "source_id": corrected["id"], "source_hash": "stale", "lease_id": access["lease_id"]}
            assert (await client.post(api + "/vault/versions/restore", headers=auth, json=stale)).status_code == 409
            assert (await client.post(api + "/vault/lock", headers=auth, json={})).status_code == 200
            stop(backend)
            for path in [*runtime.rglob("*.db*"), runtime / "backend.log"]:
                raw = path.read_bytes()
                assert all(marker.encode() not in raw for marker in labels + values), "Private marker escaped encrypted storage"
            print("PASS real restart + HTTP: version 3 and complete lineage persist; stale restore and reveal replay are rejected", flush=True)
            print("PASS real privacy: all disposable labels/values absent from runtime database and backend-log bytes", flush=True)
    finally:
        stop(backend)
        assets.shutdown()
        log.close()


if __name__ == "__main__":
    asyncio.run(main())
