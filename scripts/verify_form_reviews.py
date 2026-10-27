"""Real HTTP/browser/HUD/restart acceptance on an owned local fixture; no user website."""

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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import psutil
from playwright.async_api import async_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
HANDOFF = "--handoff" in sys.argv
REVISIONS = "--revisions" in sys.argv or HANDOFF
runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / (("forms-handoff-" if HANDOFF else "forms-revisions-" if REVISIONS else "forms-live-") + uuid.uuid4().hex)
runtime.mkdir(parents=True)
os.environ["JARVIS_DATA_DIR"] = str(runtime / "data")
os.environ["JARVIS_SECRETS_DIR"] = str(runtime / "secrets")

from backend.core.config import get_settings  # noqa: E402
from backend.desktop.runtime import AssetHandler, AssetServer  # noqa: E402

# These are deliberately harmless test values in an owned fixture, not production data.
FORM = '''<!doctype html><html><head><title>Owned form acceptance</title></head><body>
<form method="post" action="/submit" oninput="window.edits++;fetch('/autosave',{method:'POST',body:'event'})" onsubmit="window.submissions++">
<label for="name">Full name</label><input id="name" name="full_name" value="ExistingFixtureName" required>
<label for="language">Preferred language</label><select id="language" required><option value="en">English</option><option value="hi">Hindi</option></select>
<label for="course">Course</label><input id="course" value="ExistingFixtureCourse" required>
<label for="email">Email</label><input id="email" type="email" value="existing@example.invalid" required>
<label for="consent">I accept the declaration</label><input id="consent" type="checkbox" required>
<label for="upload">Attachment</label><input id="upload" type="file"><button type="submit">Submit fixture</button></form>
<script>window.edits=0;window.submissions=0;setInterval(()=>fetch('/probe',{method:'POST',body:JSON.stringify({name:document.querySelector('#name').value,language:document.querySelector('#language').value,course:document.querySelector('#course').value,consent:document.querySelector('#consent').checked,edits:window.edits,submissions:window.submissions})}),200);</script></body></html>'''
state: dict = {"last": None, "autosaves": 0, "submits": 0, "gets": 0}


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def do_GET(self) -> None:
        body = FORM.encode("utf-8") if self.path == "/form" else b""
        if self.path == "/form":
            state["gets"] += 1
        self.send_response(200 if body else 204)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        data = self.rfile.read(min(4096, int(self.headers.get("Content-Length", "0"))))
        if self.path == "/probe":
            state["last"] = json.loads(data)
        elif self.path == "/autosave":
            state["autosaves"] += 1
        elif self.path == "/submit":
            state["submits"] += 1
        self.send_response(204)
        self.end_headers()


def stop_owned(process: subprocess.Popen[str]) -> None:
    owned = []
    if process.poll() is None:
        for child in psutil.Process(process.pid).children(recursive=True):
            try:
                owned.append((child, child.create_time()))
            except psutil.NoSuchProcess:
                pass
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    # Browser helpers belong only to this fresh acceptance backend. Check identity
    # before cleanup, including creation time, to avoid touching reused PIDs.
    waiting = []
    for child, created in owned:
        try:
            if child.is_running() and child.create_time() == created:
                child.terminate()
                waiting.append(child)
        except psutil.NoSuchProcess:
            pass
    _, remaining = psutil.wait_procs(waiting, timeout=5)
    for child in remaining:
        if any(child.pid == candidate.pid and child.create_time() == created for candidate, created in owned):
            child.kill()
    psutil.wait_procs(remaining, timeout=5)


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
    fixture_server = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    assets = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    for server in (fixture_server, assets):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{assets.server_port}"
    target = f"http://127.0.0.1:{fixture_server.server_port}/form"
    backend = start()
    print("REAL isolated runtime:", runtime, flush=True)
    try:
        async with httpx.AsyncClient(timeout=40) as client:
            async def ready() -> None:
                for _ in range(100):
                    try:
                        if (await client.get(api + "/forms/reviews", headers=headers)).status_code == 200:
                            return
                    except httpx.ConnectError:
                        pass
                    await asyncio.sleep(0.2)
                raise RuntimeError("Owned backend unavailable; inspect isolated log")
            async def approved(tool: str, arguments: dict) -> dict:
                body = {"tool_name": tool, "arguments": arguments, "task_id": uuid.uuid4().hex}
                preview = (await client.post(api + "/personal/actions", headers=headers, json=body)).json()
                assert preview["success"] and preview["requires_confirmation"], preview
                await client.post(api + f"/approvals/{preview['approval_id']}/decision", headers=headers,
                    json={"decision": "approve", "reason": "Authorized harmless development acceptance fixture"})
                completed = (await client.post(api + "/personal/actions", headers=headers, json={**body, "approval_id": preview["approval_id"]})).json()
                assert completed["success"] and not completed["requires_confirmation"], completed
                return completed["output"]
            await ready()
            assert (await client.get(api + "/forms/reviews")).status_code == 401
            if REVISIONS:
                assert (await client.post(api + "/forms/reviews/example/revise", json={})).status_code == 401
            name = await approved("remember_memory", {"content": "Vera Shah", "category": "name"})
            await approved("remember_memory", {"content": "Hindi", "category": "language"})
            file = runtime / "course-note.txt"
            file.write_text("Programme: Physics", encoding="utf-8")
            fingerprint = (await client.post(api + "/personal/documents/inspect", headers=headers, json={"source_path": str(file)})).json()
            document = await approved("register_library_document", {"source_path": str(file), "title": "Course note", "category": "education", "expected_sha256": fingerprint["sha256"]})
            await approved("index_library_document", {"document_id": document["id"], "expected_sha256": document["sha256"]})
            navigated = (await client.post(api + "/tools/execute", headers=headers, json={"tool_name": "browser_navigate", "arguments": {"url": target}})).json()
            assert navigated["success"] and navigated["output"]["success"], navigated
            for _ in range(50):
                if state["last"]:
                    break
                await asyncio.sleep(0.1)
            expected = {"name": "ExistingFixtureName", "language": "en", "course": "ExistingFixtureCourse", "consent": False, "edits": 0, "submissions": 0}
            assert state["last"] == expected
            print("PASS real isolated browser: loaded owned loopback fixture; initial field values independently observed", flush=True)
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=True)
                context = await browser.new_context(viewport={"width": 1366, "height": 900}, reduced_motion="reduce")
                await context.add_cookies([{"name": "jarvis_ui", "value": assets.ui_capability, "url": origin, "httpOnly": True, "sameSite": "Strict"}])
                await context.add_init_script("window.pywebview={api:{get_bootstrap:async()=> (" + json.dumps({"api_url": api, "session_token": token}) + ")}};")
                page = await context.new_page()
                errors: list[str] = []
                bodies: list[dict] = []
                handoff_bodies: list[dict] = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                def capture(request) -> None:
                    if request.method == "POST" and request.url == api + "/forms/reviews":
                        bodies.append(json.loads(request.post_data or "{}"))
                    if request.method == "POST" and request.url == api + "/forms/handoffs/apply":
                        handoff_bodies.append(json.loads(request.post_data or "{}"))
                page.on("request", capture)
                await page.goto(origin + "/index.html?desktop=1")
                await page.get_by_text("CORE CONNECTED", exact=True).wait_for(timeout=30000)
                await page.get_by_role("button", name="MEMORY & FILES", exact=True).click()
                await page.get_by_role("button", name="Form Review", exact=True).click()
                await page.get_by_role("button", name="Inspect current JARVIS browser form", exact=True).click()
                await expect(page.get_by_label("Proposed value for Full name", exact=True)).to_have_value("Vera Shah")
                await expect(page.get_by_label("Proposed value for Preferred language", exact=True)).to_have_value("Hindi")
                assert await page.get_by_label("Proposed value for Email", exact=True).count() == 0
                await page.get_by_label("Find mapping sources", exact=True).fill("Physics")
                await page.get_by_role("button", name="Find sources", exact=True).click()
                await page.get_by_label("Source for Course", exact=True).select_option(label="Course note · Lines 1–1")
                await page.get_by_label("Proposed value for Course", exact=True).fill("Physics")
                await page.get_by_role("button", name="Preview local review sheet", exact=True).click()
                preview_region = page.get_by_role("region", name="Approve local form review", exact=True)
                await expect(preview_region).to_contain_text("Course: Physics")
                assert (await client.get(api + "/forms/reviews", headers=headers)).json() == []
                await preview_region.scroll_into_view_if_needed()
                await page.screenshot(path=str(runtime / "form-review-preview.png"))
                await page.get_by_role("button", name="Approve local review", exact=True).click()
                await page.get_by_text("Review saved locally. The source form is unchanged.", exact=True).wait_for()
                sheet = (await client.get(api + "/forms/reviews", headers=headers)).json()[0]
                replay = (await client.post(api + "/forms/reviews", headers=headers, json=bodies[-1])).json()
                assert replay["duplicate"] and replay["output"]["id"] == sheet["id"]
                assert state["last"] == expected and state["autosaves"] == 0 and state["submits"] == 0
                print("PASS real HUD/broker: sourced name/language/course; exact approval saved one review; duplicate delivery unchanged", flush=True)
                await approved("update_memory", {"memory_id": name["id"], "content": "Vera Rao", "category": "name"})
                file.write_text("Programme: Chemistry", encoding="utf-8")
                await page.get_by_role("button", name="Recheck saved sources", exact=True).click()
                detail = page.get_by_role("region", name="Saved review detail", exact=True)
                await expect(detail).to_contain_text("Full name: changed_or_unavailable")
                await expect(detail).to_contain_text("Course: changed_or_unavailable")
                await detail.scroll_into_view_if_needed()
                await page.screenshot(path=str(runtime / "form-review-rechecked.png"))
                child = None
                handoff_result = None
                if REVISIONS:
                    def original_bytes() -> str:
                        with sqlite3.connect(runtime / "data/jarvis.db") as connection:
                            return str(connection.execute("SELECT review_json FROM form_reviews WHERE id=?", (sheet["id"],)).fetchone()[0])
                    before = original_bytes()
                    await page.get_by_role("button", name="Revise this sheet", exact=True).click()
                    await expect(page.get_by_label("Proposed value for Full name", exact=True)).to_have_value("")
                    await expect(page.get_by_label("Proposed value for Course", exact=True)).to_have_value("")
                    await expect(page.get_by_label("Proposed value for Preferred language", exact=True)).to_have_value("Hindi")
                    editor = page.get_by_role("region", name="Proposed field mappings", exact=True)
                    await expect(editor).to_contain_text("historical schema")
                    await expect(editor).to_contain_text("Full name: Saved source or value changed")
                    await expect(editor).to_contain_text("Course: Saved source or value changed")
                    fingerprint = (await client.post(api + "/personal/documents/inspect", headers=headers, json={"source_path": str(file)})).json()
                    await approved("index_library_document", {"document_id": document["id"], "expected_sha256": fingerprint["sha256"]})
                    await page.get_by_label("Find mapping sources", exact=True).fill("Vera Rao")
                    await page.get_by_role("button", name="Find sources", exact=True).click()
                    await page.get_by_label("Source for Full name", exact=True).select_option(label="Saved name fact")
                    await expect(page.get_by_label("Proposed value for Full name", exact=True)).to_have_value("Vera Rao")
                    await page.get_by_label("Find mapping sources", exact=True).fill("Chemistry")
                    await page.get_by_role("button", name="Find sources", exact=True).click()
                    await page.get_by_label("Source for Course", exact=True).select_option(label="Course note · Lines 1–1")
                    await page.get_by_label("Proposed value for Course", exact=True).fill("Chemistry")
                    await page.get_by_label("Proposed value for Preferred language", exact=True).fill("")
                    await page.get_by_role("button", name="Preview local review sheet", exact=True).click()
                    changes = page.get_by_role("region", name="Revision changes", exact=True)
                    await expect(changes).to_contain_text("Full name: changed")
                    await expect(changes).to_contain_text("Course: changed")
                    await expect(changes).to_contain_text("Preferred language: removed")
                    await expect(changes).to_contain_text("Before: Vera Shah")
                    await expect(changes).to_contain_text("After: Vera Rao")
                    assert len((await client.get(api + "/forms/reviews", headers=headers)).json()) == 1
                    await page.get_by_role("button", name="Deny review", exact=True).click()
                    await page.get_by_text("Denied. No review was saved.", exact=True).wait_for()
                    assert len((await client.get(api + "/forms/reviews", headers=headers)).json()) == 1 and original_bytes() == before
                    await page.get_by_role("button", name="Preview local review sheet", exact=True).click()
                    await expect(changes).to_contain_text("Course: changed")
                    await changes.scroll_into_view_if_needed()
                    await page.screenshot(path=str(runtime / "revision-preview.png"))
                    await page.get_by_role("button", name="Approve local review", exact=True).click()
                    await page.get_by_text("Revised sheet saved as a new version. The original sheet and source form are unchanged.", exact=True).wait_for()
                    summaries = (await client.get(api + "/forms/reviews", headers=headers)).json()
                    assert len(summaries) == 2
                    child = next(item for item in summaries if item["parent_review_id"] == sheet["id"])
                    replay = (await client.post(api + "/forms/reviews", headers=headers, json=bodies[-1])).json()
                    assert replay["duplicate"] and replay["output"]["id"] == child["id"]
                    assert original_bytes() == before
                    await page.get_by_role("button", name="Open original " + sheet["id"], exact=True).click()
                    await expect(detail).to_contain_text("Full name: Vera Shah")
                    await page.get_by_role("button", name="Open derived version " + child["id"], exact=True).click()
                    await expect(detail).to_contain_text("Full name: Vera Rao")
                    await expect(detail).to_contain_text("Course: Chemistry")
                    await detail.scroll_into_view_if_needed()
                    await page.screenshot(path=str(runtime / "revision-lineage.png"))
                    assert state["last"] == expected and state["autosaves"] == 0 and state["submits"] == 0
                    print("PASS real revision HUD: stale values excluded; fresh sources explicitly selected; before/after changes and removal reviewed", flush=True)
                    print("PASS real revision broker/disk: denial saved nothing; approval/replay created one linked version; original SQLite review bytes unchanged", flush=True)
                if HANDOFF:
                    assert child is not None
                    assert (await client.post(api + "/forms/handoffs/prepare", json={"review_id": child["id"]})).status_code == 401
                    await page.get_by_role("button", name="Match current local target", exact=True).click()
                    selection = page.get_by_role("region", name="Sandbox field selection", exact=True)
                    await expect(selection).to_contain_text("Full name: Vera Rao")
                    await expect(selection).to_contain_text("Course: Chemistry")
                    assert state["gets"] == 1
                    await page.get_by_role("button", name="Preview sandbox handoff", exact=True).click()
                    handoff_preview = page.get_by_role("region", name="Approve sandbox handoff", exact=True)
                    await expect(handoff_preview).to_contain_text(target)
                    await expect(handoff_preview).to_contain_text("source tab stays unchanged")
                    assert (await client.get(api + "/forms/handoffs", headers=headers)).json() == []
                    await page.get_by_role("button", name="Deny sandbox handoff", exact=True).click()
                    await page.get_by_text("Denied. No sandbox created or fields written.", exact=True).wait_for()
                    assert state["gets"] == 1
                    await page.get_by_role("button", name="Preview sandbox handoff", exact=True).click()
                    await expect(handoff_preview).to_contain_text("Course: Chemistry")
                    await handoff_preview.scroll_into_view_if_needed()
                    await page.screenshot(path=str(runtime / "handoff-preview.png"))
                    await page.get_by_role("button", name="Approve sandbox handoff", exact=True).click()
                    await page.get_by_text("Selected fields verified in a separate local sandbox. The source tab stays unchanged; network and submission remain blocked.", exact=True).wait_for(timeout=30000)
                    history = (await client.get(api + "/forms/handoffs", headers=headers)).json()
                    assert len(history) == 1 and history[0]["status"] == "verified_in_sandbox"
                    handoff_result = history[0]
                    replay = (await client.post(api + "/forms/handoffs/apply", headers=headers, json=handoff_bodies[-1])).json()
                    assert replay["duplicate"] and replay["output"]["id"] == handoff_result["id"]
                    await page.get_by_role("button", name="Recheck sandbox values", exact=True).click()
                    result_region = page.get_by_role("region", name="Sandbox handoff result", exact=True)
                    await expect(result_region).to_contain_text("Live sandbox: verified")
                    await expect(result_region).to_contain_text("2 fields verified")
                    with sqlite3.connect(runtime / "data/jarvis.db") as connection:
                        row = connection.execute("SELECT snapshot_json,result_json FROM form_handoffs WHERE id=?", (handoff_result["id"],)).fetchone()
                        snapshot = json.loads(row[0])
                        assert [item["value"] for item in snapshot["before"]] == ["ExistingFixtureName", "ExistingFixtureCourse"]
                        assert "existing@example.invalid" not in row[0]
                    assert original_bytes() == before and state["last"] == expected
                    assert state["gets"] == 2 and state["autosaves"] == 0 and state["submits"] == 0
                    await result_region.scroll_into_view_if_needed()
                    await page.screenshot(path=str(runtime / "handoff-result.png"))
                    print("PASS real handoff HUD/broker: exact local target and values reviewed; denial fetched nothing; approval and replay produced one sandbox operation", flush=True)
                    print("PASS real handoff verification: selected values read back from sandbox; pre-write SQLite snapshot retained; original review bytes and source inputs unchanged", flush=True)
                    print("PASS independent fixture network: one approved additional HTML GET; zero autosaves, zero submissions; no source-tab edits", flush=True)
                assert not errors, errors
                await browser.close()
            old_pid = backend.pid
            stop_owned(backend)
            backend = start()
            await ready()
            reopened = (await client.get(api + f"/forms/reviews/{sheet['id']}?verify=true", headers=headers)).json()
            assert backend.pid != old_pid and len(reopened["mappings"]) == 3
            assert reopened["mappings"][0]["value"] == "Vera Shah"
            unavailable = (await client.post(api + "/forms/inspect", headers=headers, json={"mode": "browser"})).json()
            assert not unavailable["success"] and "unavailable" in unavailable["error"]
            if REVISIONS:
                assert child is not None
                persisted = (await client.get(api + f"/forms/reviews/{child['id']}?verify=true", headers=headers)).json()
                assert persisted["parent_review_id"] == sheet["id"] and len(persisted["mappings"]) == 2
                assert all(item["status"] == "current" for item in persisted["source_statuses"])
                assert reopened["derived_reviews"][0]["id"] == child["id"]
                revision = (await client.post(api + f"/forms/reviews/{child['id']}/revise", headers=headers, json={})).json()
                assert revision["success"] and revision["output"]["mode"] == "saved"
                unavailable = (await client.post(api + "/forms/inspect", headers=headers, json={"mode": "browser"})).json()
                assert not unavailable["success"] and "unavailable" in unavailable["error"]
                print("PASS real revision restart: original/child lineage and exact citations persisted; historical revision loads without reopening browser", flush=True)
            if HANDOFF:
                assert handoff_result is not None
                historical = (await client.get(api + f"/forms/handoffs/{handoff_result['id']}?verify=true", headers=headers)).json()
                assert historical["status"] == "verified_in_sandbox" and historical["live_status"] == "sandbox_unavailable"
                replay = (await client.post(api + "/forms/handoffs/apply", headers=headers, json=handoff_bodies[-1])).json()
                assert replay["duplicate"] and state["gets"] == 2
                print("PASS real handoff restart: result and snapshot persisted; sandbox unavailable honestly reported; replay did not reopen or fetch target", flush=True)
            print("PASS real restart: saved review/citations retained; changed sources reported; stale browser not reopened", flush=True)
            print("PASS independent source check: values unchanged; zero edit events, zero autosaves, zero form submissions; zero HUD browser errors", flush=True)
            print("SCREENSHOTS", runtime / "form-review-preview.png", runtime / "form-review-rechecked.png", flush=True)
            if REVISIONS:
                print("REVISION SCREENSHOTS", runtime / "revision-preview.png", runtime / "revision-lineage.png", flush=True)
            if HANDOFF:
                print("HANDOFF SCREENSHOTS", runtime / "handoff-preview.png", runtime / "handoff-result.png", flush=True)
    finally:
        stop_owned(backend)
        assets.shutdown()
        fixture_server.shutdown()
        log.close()


if __name__ == "__main__":
    asyncio.run(main())
