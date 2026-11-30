"""Production HUD/HTTP/DPAPI/SQLite selected-field handoff and restart acceptance."""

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
runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("vault-handoff-live-" + uuid.uuid4().hex)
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
    labels = {kind: "Disposable " + kind + " " + uuid.uuid4().hex[:12] for kind in ("identity", "contact", "note")}
    values = {kind: "Disposable private " + kind + " " + uuid.uuid4().hex for kind in labels}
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
            for path in ("/vault/handoff/prepare", "/vault/handoff/deliver"):
                assert (await client.post(api + path, json={})).status_code == 401
            assert (await client.get(api + "/vault/handoff/receipts")).status_code == 401
            print("PASS real HTTP: all private handoff routes reject missing desktop authentication", flush=True)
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
                for kind in labels:
                    await page.get_by_label("Entry label", exact=True).fill(labels[kind])
                    await page.get_by_label("Entry kind", exact=True).select_option(kind)
                    await page.get_by_label("Private value", exact=True).fill(values[kind])
                    await page.get_by_role("button", name="Stage encrypted entry · preview save", exact=True).click()
                    await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                    await page.get_by_text("Encrypted entry saved and verified.", exact=True).wait_for()
                original = query("SELECT * FROM entries")
                master = query("SELECT * FROM vault_meta")
                for kind in ("contact", "note"):
                    await page.get_by_label(kind + " sandbox source", exact=True).select_option(label=labels[kind])
                async with page.expect_request(lambda request: request.method == "POST" and request.url == api + "/vault/handoff/prepare") as pending_request:
                    await page.get_by_role("button", name="Preview selected private handoff · T2", exact=True).click()
                request = await pending_request.value
                # Observe only this owned disposable HUD's credentials; never print them.
                auth = dict(headers, **{"X-Jarvis-Vault": request.headers["x-jarvis-vault"], "X-Jarvis-Vault-Client": request.headers["x-jarvis-vault-client"]})
                await page.get_by_role("dialog", name="Vault exact approval").wait_for()
                assert not query("SELECT name FROM sqlite_master WHERE name='private_handoffs'")
                await page.get_by_role("button", name="Deny", exact=True).click()
                await expect(page.get_by_title("Private local sandbox")).to_have_count(0)
                assert not query("SELECT name FROM sqlite_master WHERE name='private_handoffs'")
                await page.get_by_role("button", name="Preview selected private handoff · T2", exact=True).click()
                dialog = page.get_by_role("dialog", name="Vault exact approval")
                await expect(dialog).to_contain_text("value masked")
                preview_text = await dialog.inner_text()
                assert all(value not in preview_text for value in values.values())
                async with page.expect_response(lambda response: response.request.method == "POST" and response.url == api + "/vault/handoff/deliver" and "approval_id" in json.loads(response.request.post_data)) as delivered:
                    await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                response = await delivered.value
                delivery = await response.json()
                used = json.loads(response.request.post_data)
                assert response.headers["cache-control"] == "no-store"
                assert {field["slot"]: field["value"] for field in delivery["fields"]} == {kind: values[kind] for kind in ("contact", "note")}
                assert delivery["status"] == "released_to_hud"
                assert (await client.post(api + "/vault/handoff/deliver", headers=auth, json=used)).status_code == 409
                frame = page.frame_locator('iframe[title="Private local sandbox"]')
                await page.get_by_text("Verified in this private sandbox by separate DOM read-back. Server receipt records delivery only.", exact=True).wait_for()
                for kind in labels:
                    await expect(frame.locator("#" + kind)).to_have_value(values[kind] if kind != "identity" else "")
                    await expect(frame.locator("#" + kind)).to_have_attribute("type", "text")
                    await expect(frame.locator("#" + kind)).to_have_attribute("readonly", "")
                assert await page.get_by_title("Private local sandbox").get_attribute("sandbox") == "allow-same-origin"
                assert await frame.locator("form,script,a,button,iframe").count() == 0
                csp = await frame.locator('meta[http-equiv="Content-Security-Policy"]').get_attribute("content")
                assert "default-src 'none'" in csp and "form-action 'none'" in csp and "connect-src 'none'" in csp
                seen = []
                page.on("request", lambda req: seen.append(req.url) if "private-handoff-network-probe" in req.url else None)
                # Explicit owned fixture probe: Chromium must deny a network attempt from the frame.
                blocked = await frame.locator("body").evaluate("async target => { try { await fetch(target); return false; } catch { return true; } }", f"http://127.0.0.1:{assets.server_port}/private-handoff-network-probe")
                assert blocked and not seen
                assert (await client.get(api + "/vault/status", headers=headers)).json()["display_shield"]
                assert query("SELECT * FROM entries") == original and query("SELECT * FROM vault_meta") == master
                assert len(query("SELECT * FROM private_handoffs")) == 1
                assert {row["tier"] for row in query("SELECT tier FROM audit_logs WHERE action='vault_private_handoff'", runtime / "data/jarvis.db")} == {"T2"}
                await page.get_by_role("button", name="Review handoff receipts", exact=True).click()
                claims_section = page.get_by_label("Historical handoff claims", exact=True)
                await claims_section.wait_for()
                await expect(page.get_by_label("Current sandbox DOM status", exact=True)).to_contain_text("verified")
                await expect(claims_section).to_contain_text("claimed_before_delivery")
                await expect(claims_section).to_contain_text("Verified in currently open HUD sandbox (live session only)")
                claims_text = await claims_section.inner_text()
                assert all(value not in claims_text for value in values.values())
                print("PASS real T2 HUD + Chromium: exact selected current fields delivered once, native values verified; unselected field blank; denial wrote nothing; source ciphertext unchanged", flush=True)
                print("PASS real containment: fixed readonly text fields, script/form-disabled iframe, CSP network probe denied, private display shield retained", flush=True)
                await frame.locator("#note").evaluate("input => input.value = 'Disposable changed fixture'")
                await page.get_by_role("button", name="Recheck private sandbox", exact=True).click()
                await page.get_by_text("Private sandbox changed or unavailable; fields cleared.", exact=True).wait_for()
                for kind in labels:
                    await expect(frame.locator("#" + kind)).to_have_value("")
                await page.get_by_role("button", name="Clear private sandbox now", exact=True).click()
                await expect(page.get_by_label("Current sandbox DOM status", exact=True)).to_contain_text("cleared")
                await expect(claims_section).not_to_contain_text("Verified in currently open HUD sandbox")
                # A fresh exact-approved delivery exercises the actual ten-second clear.
                await page.get_by_role("button", name="Preview selected private handoff · T2", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_text("Verified in this private sandbox by separate DOM read-back. Server receipt records delivery only.", exact=True).wait_for()
                await expect(page.get_by_title("Private local sandbox")).to_have_count(0, timeout=12_000)
                # Third delivery: lock must remove the frame before acknowledging the durable latch.
                await page.get_by_role("button", name="Preview selected private handoff · T2", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_text("Verified in this private sandbox by separate DOM read-back. Server receipt records delivery only.", exact=True).wait_for()
                await page.get_by_role("button", name="Lock and clear display", exact=True).click()
                await expect(page.get_by_title("Private local sandbox")).to_have_count(0)
                for _ in range(50):
                    if not (await client.get(api + "/vault/status", headers=headers)).json()["display_shield"]:
                        break
                    await asyncio.sleep(0.1)
                else:
                    raise AssertionError("Private display acknowledgement failed")
                await page.screenshot(path=str(runtime / "vault-handoff-locked.png"))
                assert not errors, "Production HUD raised a JavaScript error"
                await browser.close()
                print("PASS real read-back and clearing: changed field detected, all values cleared, ten-second timeout removed sandbox, lock acknowledged only after private display removal", flush=True)
            stop(backend)
            backend = start()
            await ready()
            assert len(query("SELECT * FROM private_handoffs")) == 3
            assert (await client.post(api + "/vault/handoff/deliver", headers=auth, json=used)).status_code == 409
            # Unlock after restart cleanly via Chromium and verify prior receipts stay clearly separate from DOM verification.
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
                await page.get_by_role("button", name="Unlock · preview", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                await page.get_by_role("button", name="Review handoff receipts", exact=True).wait_for()
                await page.get_by_role("button", name="Review handoff receipts", exact=True).click()
                restarted_claims = page.get_by_label("Historical handoff claims", exact=True)
                await restarted_claims.wait_for()
                await expect(page.get_by_label("Current sandbox DOM status", exact=True)).to_contain_text("inactive")
                await expect(restarted_claims).to_contain_text("Recorded server claims: 3 / 500")
                await expect(restarted_claims).to_contain_text("Prior session or after restart")
                await expect(restarted_claims).to_contain_text("Not verified by historical server claim")
                await expect(restarted_claims).not_to_contain_text("Verified in currently open HUD sandbox")
                restarted_text = await restarted_claims.inner_text()
                assert all(value not in restarted_text for value in values.values())
                await page.get_by_role("button", name="Lock and clear display", exact=True).click()
                for _ in range(50):
                    if not (await client.get(api + "/vault/status", headers=headers)).json()["display_shield"]:
                        break
                    await asyncio.sleep(0.1)
                else:
                    raise AssertionError("Private display acknowledgement failed after restart")
                assert not errors, "Production HUD raised a JavaScript error after restart"
                await browser.close()
            stop(backend)
            for path in [*runtime.rglob("*.db*"), runtime / "backend.log"]:
                raw = path.read_bytes()
                assert all(marker.encode() not in raw for marker in [*labels.values(), *values.values()]), "Private marker escaped encrypted storage"
            print("PASS real restart/privacy: three encrypted claims persist, old delivery cannot resume, all private labels/values absent from database and backend-log bytes", flush=True)
    finally:
        stop(backend)
        assets.shutdown()
        log.close()


if __name__ == "__main__":
    asyncio.run(main())
