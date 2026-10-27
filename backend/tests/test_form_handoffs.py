"""Harmless local handoff fixtures; real Chromium tests never touch a user website."""

import asyncio
import gzip
import json
import threading
import time
import uuid
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from playwright.async_api import async_playwright

from backend.api.app import create_app
from backend.computer_use.browser import browser_controller
from backend.core.config import get_settings
from backend.forms import handoff as handoff_module
from backend.forms.browser import schema_hash
from backend.forms.handoff import FormHandoffs, digest, form_handoffs
from backend.forms.review import form_reviews
from backend.forms.sandbox import FormSandbox, local_target
from backend.operator import execution
from backend.security.confirmation import confirmation_broker
from backend.security.permissions import AutonomyLevel
from backend.security.taint import taint_tracker
from backend.storage.memories import memory_manager
from backend.tests.test_form_reviews import inspect
from backend.tests.test_form_reviews import isolated_inspections as isolated_inspections
from backend.tests.test_form_revisions import manual, save
from backend.tests.test_personal_center import apply
from backend.tests.test_personal_center import client as client
from backend.tests.test_personal_center import personal_db as personal_db
from backend.tools.executor import tool_executor

FORM = '''<!doctype html><meta charset="utf-8"><form method="post" action="/submit" oninput="window.edits++;fetch('/autosave',{method:'POST',body:'event'})">
<label for="name">Full name</label><input id="name" name="full_name" value="ExistingFixtureName" maxlength="80" required>
<label for="language">Preferred language</label><select id="language" name="language" required><option value="en">English</option><option value="hi">Hindi</option></select>
<label for="course">Course</label><input id="course" name="course" value="ExistingFixtureCourse" required>
<label>Email<input name="email" type="email" required></label><label>Consent<input name="consent" type="checkbox"></label>
<button type="submit">Submit fixture</button></form><script>window.fixtureScriptRan=true;window.edits=0;</script>'''


@pytest.fixture(autouse=True)
def isolated_handoffs(personal_db, monkeypatch):
    for name, value in (("plans", {}), ("sandbox", None), ("live_id", None), ("active_id", None), ("stopped", False)):
        monkeypatch.setattr(form_handoffs, name, value)
    monkeypatch.setattr(execution, "db", personal_db)


@pytest.fixture
def owned_target():
    state: dict[str, Any] = {"html": FORM, "gets": [], "posts": 0, "mode": "html", "cookies": []}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            state["gets"].append(self.path)
            state["cookies"].append(self.headers.get("Cookie"))
            body = state["html"].encode("utf-8")
            if state["mode"] == "gzip":
                body = gzip.compress(body)
            self.send_response(302 if state["mode"] == "redirect" else 200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            if state["mode"] == "gzip":
                self.send_header("Content-Encoding", "gzip")
            if state["mode"] == "redirect":
                self.send_header("Location", "/other")
            self.end_headers()
            with suppress(BrokenPipeError, ConnectionResetError):
                self.wfile.write(body)

        def do_POST(self):
            state["posts"] += 1
            self.send_response(204)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/form", state
    server.shutdown()
    server.server_close()


@pytest.fixture
async def source_page(owned_target, monkeypatch):
    url, _ = owned_target
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        context = await browser.new_context()
        await context.add_cookies([{"name": "fixture_only", "value": "HarmlessFixtureCookie", "url": url}])
        page = await context.new_page()
        await page.goto(url)
        monkeypatch.setattr(browser_controller, "_page", page)
        yield page
        await form_handoffs.stop()
        await browser.close()


async def real_review(client: TestClient) -> dict[str, Any]:
    snapshot = await form_reviews.inspect("browser")
    args = {"inspection_id": snapshot["inspection_id"], "mappings": [manual("f0", "Vera Shah"), manual("f1", "Hindi"), manual("f2", "Physics")]}
    preview = await tool_executor.execute_tool("save_form_review", args)
    assert preview.requires_confirmation
    client.post(f"/approvals/{preview.approval_id}/decision", json={"decision": "approve"})
    saved = await tool_executor.execute_tool("save_form_review", args, approval_id=preview.approval_id)
    assert saved.success, saved.error
    return dict(saved.output)


async def approved_handoff(client: TestClient, review: dict[str, Any]) -> tuple[dict[str, Any], str]:
    plan = await form_handoffs.prepare(review["id"])
    args = {"handoff_id": plan["handoff_id"], "plan_hash": plan["plan_hash"], "field_ids": [item["field_id"] for item in plan["mappings"]]}
    preview = await tool_executor.execute_tool("apply_form_handoff", args)
    assert preview.requires_confirmation and preview.untrusted_output
    assert preview.preview is not None
    assert preview.preview["target_url"] == plan["target_url"]
    client.post(f"/approvals/{preview.approval_id}/decision", json={"decision": "approve"})
    return args, str(preview.approval_id)


@pytest.fixture
def api_plan(client, monkeypatch):
    snapshot = inspect(client, FORM)
    review = save(client, snapshot, [manual("f0", "Vera Shah"), manual("f1", "Hindi")])
    url = "http://127.0.0.1:18765/form"
    page = SimpleNamespace(url=url)
    monkeypatch.setattr(handoff_module, "inspect_browser", AsyncMock(return_value={"page": page, "fields": snapshot["fields"], "schema_hash": schema_hash(snapshot["fields"], url + "#form=0")}))
    plan = client.post("/forms/handoffs/prepare", json={"review_id": review["id"]}).json()
    assert plan["success"], plan
    return plan["output"]


@pytest.mark.parametrize("method,path,body", [
    ("POST", "/forms/handoffs/prepare", {"review_id": "example"}),
    ("POST", "/forms/handoffs/apply", {"handoff_id": "example", "plan_hash": "a" * 64, "field_ids": ["f0"]}),
    ("POST", "/forms/handoffs/stop", {}),
    ("GET", "/forms/handoffs", None),
    ("GET", "/forms/handoffs/example", None),
])
def test_handoff_routes_require_auth_and_matrix_entry(personal_db, method, path, body):
    unauth = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    assert unauth.request(method, path, json=body).status_code == 401
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(encoding="utf-8")
    assert f"{method} {path.replace('/example', '/{handoff_id}')}" in matrix


@pytest.mark.parametrize("url", ["https://example.com/form", "http://localhost:18765/form", "http://127.0.0.2:18765/form", "http://127.0.0.1/form", "http://127.0.0.1:80/form", "http://127.0.0.1:18765/form?code=fixture", "http://127.0.0.1:18765/form#fragment", "http://user@127.0.0.1:18765/form", "file:///C:/fixture.html"])
def test_only_literal_query_free_local_static_targets(url):
    with pytest.raises(ValueError):
        local_target(url)


@pytest.mark.asyncio
async def test_api_denial_tamper_replay_and_turbo_non_bypass(client, api_plan, monkeypatch):
    args = {key: api_plan[key] for key in ("handoff_id", "plan_hash")}
    args["field_ids"] = ["f0"]
    monkeypatch.setattr(confirmation_broker, "check_scoped_trust", lambda *args: True)
    preview = await tool_executor.execute_tool("apply_form_handoff", args, autonomy_level=AutonomyLevel.TURBO, is_turbo_scoped=True, confirmed=True)
    assert preview.requires_confirmation
    client.post(f"/approvals/{preview.approval_id}/decision", json={"decision": "deny"})
    assert not (await tool_executor.execute_tool("apply_form_handoff", args, approval_id=preview.approval_id)).success
    execute = AsyncMock(return_value={"id": api_plan["handoff_id"], "status": "test_stub_no_browser_action"})
    monkeypatch.setattr(form_handoffs, "apply", execute)
    preview = client.post("/forms/handoffs/apply", json=args).json()
    assert preview["requires_confirmation"]
    client.post(f"/approvals/{preview['approval_id']}/decision", json={"decision": "approve"})
    tampered = client.post("/forms/handoffs/apply", json={**args, "field_ids": ["f1"], "approval_id": preview["approval_id"]}).json()
    assert not tampered["success"]
    approved = {**args, "approval_id": preview["approval_id"]}
    assert client.post("/forms/handoffs/apply", json=approved).json()["success"]
    for _ in range(5):
        assert client.post("/forms/handoffs/apply", json=approved).json()["duplicate"]
    execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_plan_expiry_bounds_taint_and_full_wipe(client, api_plan, personal_db):
    turn = uuid.uuid4().hex
    loaded = await tool_executor.execute_tool("prepare_form_handoff", {"review_id": api_plan["review_id"]}, turn_id=turn)
    assert loaded.success and loaded.untrusted_output and taint_tracker.is_tainted(turn)
    for _ in range(12):
        await form_handoffs.prepare(api_plan["review_id"])
    assert len(form_handoffs.plans) == 10
    fresh = list(form_handoffs.plans.values())[-1]
    fresh["created"] = time.monotonic() - 301
    args = {"handoff_id": fresh["handoff_id"], "plan_hash": fresh["plan_hash"], "field_ids": ["f0"]}
    result = client.post("/forms/handoffs/apply", json=args).json()
    assert not result["success"] and "expired" in result["error"]
    assert await personal_db.fetch_all("SELECT * FROM operator_command_receipts")
    await memory_manager.wipe_system_data(scope="everything", delete_backups=False)
    assert await personal_db.fetch_all("SELECT * FROM operator_command_receipts") == []
    assert await personal_db.fetch_all("SELECT * FROM form_handoffs") == []


@pytest.mark.asyncio
async def test_real_fields_snapshot_script_network_isolation_and_durable_replay(client, personal_db, source_page, owned_target, monkeypatch):
    url, state = owned_target
    review = await real_review(client)
    review_before = await personal_db.fetch_one("SELECT * FROM form_reviews WHERE id=?", (review["id"],))
    args, approval = await approved_handoff(client, review)
    assert len(state["gets"]) == 1
    original_write = FormSandbox.write

    async def verify_snapshot_then_write(sandbox, form, field, value):
        row = await personal_db.fetch_one("SELECT * FROM form_handoffs WHERE id=?", (args["handoff_id"],))
        assert row and row["snapshot_json"] and row["status"] == "snapshotted"
        await original_write(sandbox, form, field, value)

    monkeypatch.setattr(FormSandbox, "write", verify_snapshot_then_write)
    completed = await tool_executor.execute_tool("apply_form_handoff", args, approval_id=approval)
    assert completed.success and completed.output["status"] == "verified_in_sandbox", completed
    assert await personal_db.fetch_one("SELECT * FROM form_reviews WHERE id=?", (review["id"],)) == review_before
    sandbox = form_handoffs.sandbox
    assert sandbox and sandbox.page and sandbox.page is not source_page
    assert await sandbox.page.locator("#name").input_value() == "Vera Shah"
    assert await sandbox.page.locator("#language").input_value() == "hi"
    assert await sandbox.page.locator("#course").input_value() == "Physics"
    assert await sandbox.page.evaluate("typeof window.fixtureScriptRan") == "undefined"
    assert await source_page.evaluate("window.fixtureScriptRan") is True
    assert await source_page.locator("#name").input_value() == "ExistingFixtureName"
    assert await source_page.locator("#language").input_value() == "en"
    assert await source_page.evaluate("window.edits") == 0
    assert state["posts"] == 0 and state["gets"] == ["/form", "/form"]
    assert state["cookies"] == ["fixture_only=HarmlessFixtureCookie", None]
    assert await sandbox.page.evaluate("fetch('/blocked',{method:'POST',body:'fixture'}).then(()=>false).catch(()=>true)") is True
    await sandbox.page.locator("form").evaluate("node => node.noValidate=true")
    await sandbox.page.locator("button[type=submit]").click()
    assert state["posts"] == 0 and len(state["gets"]) == 2
    checked = await form_handoffs.get(args["handoff_id"], verify=True)
    assert checked["live_status"] == "verified" and checked["snapshot_saved"]
    replay = await form_handoffs.apply(args)
    assert replay["duplicate"] and replay["status"] == "verified_in_sandbox" and len(state["gets"]) == 2
    await sandbox.page.locator("#name").fill("Changed fixture value")
    assert (await form_handoffs.get(args["handoff_id"], verify=True))["live_status"] == "changed"
    resumed = await FormHandoffs().get(args["handoff_id"], verify=True)
    assert resumed["live_status"] == "sandbox_unavailable" and resumed["result"]["mappings"][0]["value"] == "Vera Shah"
    await form_handoffs.stop()
    assert not source_page.is_closed() and (await form_handoffs.get(args["handoff_id"], verify=True))["live_status"] == "sandbox_unavailable"


@pytest.mark.asyncio
async def test_source_tab_drift_blocks_before_fetch(client, source_page, owned_target):
    _, state = owned_target
    review = await real_review(client)
    args, approval = await approved_handoff(client, review)
    await source_page.locator("#name").evaluate("node => node.required=false")
    result = await tool_executor.execute_tool("apply_form_handoff", args, approval_id=approval)
    assert not result.success and "changed" in str(result.error)
    assert len(state["gets"]) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["memory", "review"])
async def test_changed_source_or_saved_review_blocks_before_fetch(client, personal_db, source_page, owned_target, change):
    _, state = owned_target
    fact = apply(client, "remember_memory", {"content": "Vera Shah", "category": "name"})
    snapshot = await form_reviews.inspect("browser")
    args = {"inspection_id": snapshot["inspection_id"], "mappings": snapshot["suggestions"]}
    preview = await tool_executor.execute_tool("save_form_review", args)
    client.post(f"/approvals/{preview.approval_id}/decision", json={"decision": "approve"})
    saved = await tool_executor.execute_tool("save_form_review", args, approval_id=preview.approval_id)
    args, approval = await approved_handoff(client, saved.output)
    if change == "memory":
        await memory_manager.update_memory(fact["id"], content="Vera Rao")
    else:
        await personal_db.execute_query("UPDATE form_reviews SET source_label=? WHERE id=?", ("Changed fixture", saved.output["id"]))
    result = await tool_executor.execute_tool("apply_form_handoff", args, approval_id=approval)
    assert not result.success and "changed" in str(result.error).lower()
    assert len(state["gets"]) == 1 and form_handoffs.sandbox is None


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["password", "schema", "redirect", "oversized", "gzip", "sensitive_value"])
async def test_changed_fetched_target_is_discarded_without_writes(client, personal_db, source_page, owned_target, change):
    _, state = owned_target
    review = await real_review(client)
    args, approval = await approved_handoff(client, review)
    sentinel = "my password is " + uuid.uuid4().hex
    if change == "password":
        state["html"] = FORM.replace('<input id="name"', '<input type="password" id="name"')
    elif change == "schema":
        state["html"] = FORM.replace('maxlength="80"', 'maxlength="10"')
    elif change == "redirect":
        state["mode"] = "redirect"
    elif change == "oversized":
        state["html"] = FORM + " " * 262_145
    elif change == "gzip":
        state["mode"] = "gzip"
    else:
        state["html"] = FORM.replace("ExistingFixtureName", sentinel)
    result = await tool_executor.execute_tool("apply_form_handoff", args, approval_id=approval)
    assert result.output["status"] == "aborted" and result.output["verified_fields"] == []
    row = await personal_db.fetch_one("SELECT * FROM form_handoffs WHERE id=?", (args["handoff_id"],))
    assert row and row["snapshot_json"] is None and sentinel not in json.dumps(row)
    assert await source_page.locator("#name").input_value() == "ExistingFixtureName"
    assert state["posts"] == 0 and state["gets"] == ["/form", "/form"]


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["write", "kill", "stop"])
async def test_partial_failure_and_stop_never_replay_or_continue(client, personal_db, source_page, owned_target, monkeypatch, failure):
    _, state = owned_target
    review = await real_review(client)
    args, approval = await approved_handoff(client, review)
    original = FormSandbox.write
    writes = []

    async def controlled_write(sandbox, form, field, value):
        writes.append(field["field_id"])
        if failure == "write" and len(writes) == 2:
            raise ValueError("Owned test failure")
        await original(sandbox, form, field, value)
        if failure == "kill":
            get_settings().security.kill_switch_active = True
        elif failure == "stop":
            form_handoffs.stopped = True

    monkeypatch.setattr(FormSandbox, "write", controlled_write)
    result = await tool_executor.execute_tool("apply_form_handoff", args, approval_id=approval)
    assert result.output["status"] == "aborted"
    assert len(writes) == (2 if failure == "write" else 1)
    get_settings().security.kill_switch_active = False
    replay = await form_handoffs.apply(args)
    assert replay["duplicate"] and replay["status"] == "aborted" and len(state["gets"]) == 2
    assert form_handoffs.sandbox is not None and form_handoffs.sandbox.page is None and state["posts"] == 0
    assert await source_page.locator("#name").input_value() == "ExistingFixtureName"
    row = await personal_db.fetch_one("SELECT * FROM form_handoffs WHERE id=?", (args["handoff_id"],))
    assert row and json.loads(row["snapshot_json"])["before"][0]["value"] == "ExistingFixtureName"


@pytest.mark.asyncio
async def test_cancelled_operation_is_recorded_and_never_restarted(client, personal_db, source_page, owned_target, monkeypatch):
    _, state = owned_target
    args, approval = await approved_handoff(client, await real_review(client))
    started = asyncio.Event()

    async def interrupted_write(*args):
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(FormSandbox, "write", interrupted_write)
    task = asyncio.create_task(tool_executor.execute_tool("apply_form_handoff", args, approval_id=approval))
    await asyncio.wait_for(started.wait(), timeout=10)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    row = await personal_db.fetch_one("SELECT * FROM form_handoffs WHERE id=?", (args["handoff_id"],))
    assert row and row["status"] == "interrupted"
    replay = await form_handoffs.apply(args)
    assert replay["duplicate"] and replay["status"] == "interrupted" and len(state["gets"]) == 2


@pytest.mark.asyncio
async def test_preclaimed_uncertain_operation_is_not_executed(client, personal_db, api_plan):
    args = {"handoff_id": api_plan["handoff_id"], "plan_hash": api_plan["plan_hash"], "field_ids": ["f0"]}
    request_hash = digest({"plan_hash": api_plan["plan_hash"], "field_ids": ["f0"]})
    await personal_db.execute_query("INSERT INTO form_handoffs(id,review_id,request_hash,status,created_at,updated_at) VALUES(?,?,?,?,?,?)", (api_plan["handoff_id"], api_plan["review_id"], request_hash, "claimed", "fixture", "fixture"))
    result = await form_handoffs.apply(args)
    assert result["duplicate"] and result["status"] == "in_progress_or_interrupted"
    assert form_handoffs.sandbox is None


@pytest.mark.asyncio
async def test_unconfirmed_close_is_reported_and_full_wipe_does_not_start(client, personal_db, monkeypatch):
    fact = apply(client, "remember_memory", {"content": "Hindi", "category": "language"})
    sandbox = FormSandbox(lambda: False)
    monkeypatch.setattr(sandbox, "context", SimpleNamespace(close=AsyncMock(side_effect=RuntimeError("Owned close failure"))))
    form_handoffs.sandbox = sandbox
    assert not await sandbox.close()
    assert (await form_handoffs.stop())["status"] == "stop_unconfirmed"
    with pytest.raises(RuntimeError, match="wipe was not started"):
        await memory_manager.wipe_system_data(scope="everything", delete_backups=False)
    assert await personal_db.fetch_one("SELECT id FROM memories WHERE id=?", (fact["id"],))
