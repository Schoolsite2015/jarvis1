"""Real persistence/restart/HUD acceptance with harmless isolated personal records."""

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
sys.path.insert(0, str(ROOT))
runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("personal-live-" + uuid.uuid4().hex)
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

    def start() -> subprocess.Popen[str]:
        return subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.api.app:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT, stdout=log, stderr=log, text=True, creationflags=subprocess.CREATE_NO_WINDOW)

    def stop(process: subprocess.Popen[str]) -> None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)

    server = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    backend = start()
    print("REAL isolated runtime:", runtime, flush=True)
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            async def ready() -> None:
                for _ in range(80):
                    try:
                        result = await client.get(api + "/personal/center", headers=headers)
                        if result.status_code == 200:
                            return
                    except httpx.ConnectError:
                        pass
                    await asyncio.sleep(0.2)
                raise RuntimeError("Personal backend unavailable; inspect isolated backend.log")

            async def save(tool: str, args: dict) -> dict:
                body = {"tool_name": tool, "arguments": args, "task_id": str(uuid.uuid4())}
                response = await client.post(api + "/personal/actions", headers=headers, json=body)
                preview = response.json()
                assert preview["success"] and preview["requires_confirmation"], preview
                approved = await client.post(api + f"/approvals/{preview['approval_id']}/decision", headers=headers,
                    json={"decision": "approve", "reason": "Authorized isolated development acceptance fixture"})
                assert approved.status_code == 200
                body["approval_id"] = preview["approval_id"]
                completed = (await client.post(api + "/personal/actions", headers=headers, json=body)).json()
                assert completed["success"] and not completed["requires_confirmation"], completed
                return completed["output"]

            await ready()
            assert (await client.get(api + "/personal/center")).status_code == 401
            original_preference = "I prefer short step-by-step explanations"
            memory = await save("remember_memory", {"content": original_preference, "category": "communication"})
            fixture = runtime / "acceptance-report.txt"
            fixture.write_text("Harmless selected-document acceptance fixture", encoding="utf-8")
            inspected = (await client.post(api + "/personal/documents/inspect", headers=headers, json={"source_path": str(fixture)})).json()
            document = await save("register_library_document", {"source_path": str(fixture), "title": "Acceptance report",
                "category": "project", "expected_sha256": inspected["sha256"]})
            print("PASS real API: unauthenticated 401; approved preference and exact document reference saved", flush=True)
            old_pid = backend.pid
            stop(backend)
            backend = start()
            await ready()
            assert backend.pid != old_pid
            records = (await client.get(api + "/personal/center", headers=headers)).json()
            assert records["memories"][0]["id"] == memory["id"] and records["memories"][0]["content"] == original_preference
            assert records["documents"][0]["id"] == document["id"]
            recalled = (await client.post(api + "/memories/search", headers=headers, json={"query": "communication preference"})).json()
            assert recalled and recalled[0]["content"] == original_preference
            print("PASS real process restart: persisted preference retrieved by FTS5; document metadata retained", flush=True)
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=True)
                context = await browser.new_context(viewport={"width": 1366, "height": 900}, reduced_motion="reduce")
                await context.add_cookies([{"name": "jarvis_ui", "value": server.ui_capability, "url": origin, "httpOnly": True, "sameSite": "Strict"}])
                await context.add_init_script("window.pywebview={api:{get_bootstrap:async()=> (" + json.dumps({"api_url": api, "session_token": token}) + ")}};")
                page = await context.new_page()
                errors: list[str] = []
                page.on("pageerror", lambda err: errors.append(str(err)))
                await page.goto(origin + "/index.html?desktop=1")
                await page.get_by_text("CORE CONNECTED", exact=True).wait_for(timeout=30000)
                await page.get_by_role("button", name="MEMORY & FILES", exact=True).click()
                await page.get_by_role("heading", name="Memory Center", exact=True).wait_for()
                await expect(page.get_by_role("region", name="Profile and preferences")).to_contain_text(original_preference)
                await page.get_by_role("button", name="Edit memory", exact=True).click()
                corrected = "I prefer concise explanations and numbered steps"
                await page.get_by_label("Memory content", exact=True).fill(corrected)
                await page.get_by_role("button", name="Preview correction").click()
                await page.get_by_role("region", name="Review personal change").wait_for()
                still_original = (await client.get(api + "/personal/center", headers=headers)).json()
                assert still_original["memories"][0]["content"] == original_preference
                await page.get_by_role("button", name="Approve exact change").click()
                await page.get_by_text("Verified local change completed.", exact=True).wait_for()
                await expect(page.get_by_role("region", name="Profile and preferences")).to_contain_text(corrected)
                print("PASS real production HUD: corrected preference saved only after exact approval", flush=True)
                await page.screenshot(path=str(runtime / "memory-center.png"))
                document_region = page.get_by_role("region", name="Selected document library")
                await document_region.get_by_role("button", name="Verify file", exact=True).click()
                verified = (await client.get(api + f"/personal/documents/{document['id']}/verify", headers=headers)).json()
                assert verified["verified"] and verified["status"] == "available"
                fixture.write_text("Changed owned test fixture", encoding="utf-8")
                await document_region.get_by_role("button", name="Verify file", exact=True).click()
                await expect(document_region).to_contain_text("changed")
                await document_region.scroll_into_view_if_needed()
                await page.screenshot(path=str(runtime / "document-catalog.png"))
                assert not errors, errors
                print("PASS real catalog: original hash verified; changed file reported changed; no browser errors", flush=True)
                print("SCREENSHOTS", runtime / "memory-center.png", runtime / "document-catalog.png", flush=True)
                await browser.close()
    finally:
        server.shutdown()
        stop(backend)
        log.close()


if __name__ == "__main__":
    asyncio.run(main())
