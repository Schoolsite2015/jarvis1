"""Real local HTTP/restart/HUD acceptance using only an owned harmless TXT fixture."""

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
runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("documents-live-" + uuid.uuid4().hex)
runtime.mkdir(parents=True)
os.environ["JARVIS_DATA_DIR"] = str(runtime / "data")
os.environ["JARVIS_SECRETS_DIR"] = str(runtime / "secrets")

from backend.core.config import get_settings  # noqa: E402
from backend.desktop.runtime import AssetHandler, AssetServer  # noqa: E402


async def main() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    token = get_settings().security.session_token
    api = f"http://127.0.0.1:{port}"
    headers = {"Authorization": "Bearer " + token}
    log = (runtime / "backend.log").open("w", encoding="utf-8")

    def start() -> subprocess.Popen[str]:
        return subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.api.app:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=ROOT, stdout=log, stderr=log, text=True, creationflags=subprocess.CREATE_NO_WINDOW)

    def stop(process: subprocess.Popen[str]) -> None:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    assets = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    threading.Thread(target=assets.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{assets.server_port}"
    backend = start()
    print("REAL isolated runtime:", runtime, flush=True)
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            async def ready() -> None:
                for _ in range(80):
                    try:
                        if (await client.get(api + "/personal/center", headers=headers)).status_code == 200:
                            return
                    except httpx.ConnectError:
                        pass
                    await asyncio.sleep(0.2)
                raise RuntimeError("Owned backend unavailable; inspect isolated backend.log")

            async def approved(tool: str, arguments: dict) -> dict:
                body = {"tool_name": tool, "arguments": arguments, "task_id": uuid.uuid4().hex}
                preview = (await client.post(api + "/personal/actions", headers=headers, json=body)).json()
                assert preview["success"] and preview["requires_confirmation"], preview
                response = await client.post(api + f"/approvals/{preview['approval_id']}/decision", headers=headers,
                    json={"decision": "approve", "reason": "Authorized owned development acceptance fixture"})
                assert response.status_code == 200
                body["approval_id"] = preview["approval_id"]
                completed = (await client.post(api + "/personal/actions", headers=headers, json=body)).json()
                assert completed["success"] and not completed["requires_confirmation"], completed
                duplicate = (await client.post(api + "/personal/actions", headers=headers, json=body)).json()
                assert duplicate["duplicate"] and duplicate["output"] == completed["output"]
                return completed["output"]

            async def search(query: str) -> dict:
                result = (await client.post(api + "/personal/documents/search", headers=headers, json={"query": query})).json()
                assert result["success"], result
                return result["output"]

            await ready()
            assert (await client.post(api + "/personal/documents/search", json={"query": "Orbital"})).status_code == 401
            fixture = runtime / "study-notes.txt"
            original = "Orbital mechanics study plan.\nReview circular motion before practice."
            fixture.write_text(original, encoding="utf-8")
            fingerprint = (await client.post(api + "/personal/documents/inspect", headers=headers, json={"source_path": str(fixture)})).json()
            record = await approved("register_library_document", {"source_path": str(fixture), "title": "Study notes",
                "category": "education", "expected_sha256": fingerprint["sha256"]})
            assert not (await search("Orbital"))["results"]
            indexed = await approved("index_library_document", {"document_id": record["id"], "expected_sha256": record["sha256"]})
            assert indexed["chunks"] == 1 and fixture.read_text(encoding="utf-8") == original
            assert (await search("Orbital"))["results"][0]["location"] == "Lines 1–2"
            print("PASS real API/parser: 401 without auth; separate approved ingestion; source-cited text; duplicate replay unchanged", flush=True)
            first_pid = backend.pid
            stop(backend)
            backend = start()
            await ready()
            assert backend.pid != first_pid and (await search("Orbital"))["results"][0]["source_sha256"] == record["sha256"]
            print("PASS real restart: persisted extracted text and FTS5 citations retrieved in a new backend process", flush=True)
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=True)
                context = await browser.new_context(viewport={"width": 1366, "height": 900}, reduced_motion="reduce")
                await context.add_cookies([{"name": "jarvis_ui", "value": assets.ui_capability, "url": origin, "httpOnly": True, "sameSite": "Strict"}])
                await context.add_init_script("window.pywebview={api:{get_bootstrap:async()=> (" + json.dumps({"api_url": api, "session_token": token}) + ")}};")
                page = await context.new_page()
                errors: list[str] = []
                page.on("pageerror", lambda err: errors.append(str(err)))
                await page.goto(origin + "/index.html?desktop=1")
                await page.get_by_text("CORE CONNECTED", exact=True).wait_for(timeout=30000)
                await page.get_by_role("button", name="MEMORY & FILES", exact=True).click()
                search_region = page.get_by_role("region", name="Search document text", exact=True)
                await search_region.get_by_label("Document text query").fill("Orbital")
                await search_region.get_by_role("button", name="Search indexed text", exact=True).click()
                await expect(search_region).to_contain_text("Study notes · Lines 1–2")
                await search_region.scroll_into_view_if_needed()
                await page.screenshot(path=str(runtime / "document-search.png"))
                fixture.write_text("Thermodynamics revised study plan.\nReview heat transfer before practice.", encoding="utf-8")
                await search_region.get_by_role("button", name="Search indexed text", exact=True).click()
                await expect(search_region).to_contain_text("(changed)")
                print("PASS real production HUD: cited results rendered; modified source excluded from search", flush=True)
                catalog = page.get_by_role("region", name="Selected document library", exact=True)
                await catalog.get_by_role("button", name="Preview text reindexing", exact=True).click()
                await page.get_by_role("region", name="Review personal change", exact=True).wait_for()
                before = (await client.get(api + "/personal/center", headers=headers)).json()["documents"][0]
                assert before["sha256"] == record["sha256"]
                await page.get_by_role("button", name="Approve exact change", exact=True).click()
                await page.get_by_role("status").filter(has_text="Indexed").wait_for()
                assert (await search("Thermodynamics"))["results"] and not (await search("Orbital"))["results"]
                await search_region.get_by_label("Document text query").fill("Thermodynamics")
                await search_region.get_by_role("button", name="Search indexed text", exact=True).click()
                await expect(search_region).to_contain_text("Thermodynamics revised study plan")
                await search_region.scroll_into_view_if_needed()
                await page.screenshot(path=str(runtime / "document-reindexed.png"))
                assert not errors, errors
                print("PASS real production HUD: exact reindex approval updated hash/text; old text excluded; zero browser errors", flush=True)
                print("SCREENSHOTS", runtime / "document-search.png", runtime / "document-reindexed.png", flush=True)
                await browser.close()
    finally:
        assets.shutdown()
        stop(backend)
        log.close()


if __name__ == "__main__":
    asyncio.run(main())
