"""Review-only tests using harmless generated facts, documents, and form markup."""

import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.computer_use.browser import browser_controller
from backend.core.config import get_settings
from backend.forms.review import form_reviews
from backend.forms.schema import inspect_markup, target_value
from backend.security.confirmation import confirmation_broker
from backend.security.permissions import AutonomyLevel
from backend.storage.memories import memory_manager
from backend.storage.personal import document_fingerprint
from backend.tests.test_personal_center import apply
from backend.tests.test_personal_center import client as client
from backend.tests.test_personal_center import personal_db as personal_db
from backend.tools.executor import tool_executor

FORM = '<form><label for="name">Full name</label><input id="name" name="full_name" required maxlength="80"><label for="language">Preferred language</label><select id="language" required><option value="en">English</option><option value="hi">Hindi</option></select><label for="email">Email</label><input id="email" type="email" required><label for="consent">I accept the declaration</label><input id="consent" type="checkbox" required></form>'


@pytest.fixture(autouse=True)
def isolated_inspections(monkeypatch):
    monkeypatch.setattr(form_reviews, "inspections", {})
    monkeypatch.setattr(browser_controller, "_page", None)


def inspect(client: TestClient, markup: str = FORM) -> dict[str, Any]:
    result = client.post("/forms/inspect", json={"mode": "pasted", "markup": markup}).json()
    assert result["success"], result
    return dict(result["output"])


def preview_review(client: TestClient, inspection: dict[str, Any], mappings: list[dict[str, Any]]) -> dict[str, Any]:
    body = {"inspection_id": inspection["inspection_id"], "mappings": mappings, "task_id": uuid.uuid4().hex}
    result = client.post("/forms/reviews", json=body).json()
    assert result["success"] and result["requires_confirmation"], result
    client.post(f"/approvals/{result['approval_id']}/decision", json={"decision": "approve"})
    return dict(body, approval_id=result["approval_id"])


@pytest.mark.parametrize("method,path,body", [
    ("POST", "/forms/inspect", {"mode": "pasted", "markup": FORM}),
    ("POST", "/forms/sources", {"query": "name"}),
    ("POST", "/forms/reviews", {"inspection_id": "missing", "mappings": [{"field_id": "f0"}]}),
    ("GET", "/forms/reviews", None),
    ("GET", "/forms/reviews/example", None),
])
def test_form_routes_require_auth_and_matrix_entry(personal_db, method, path, body):
    from pathlib import Path

    unauth = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    assert unauth.request(method, path, json=body).status_code == 401
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(encoding="utf-8")
    assert method + " " + path.replace("/example", "/{review_id}") in matrix


@pytest.mark.asyncio
async def test_exact_local_review_approval_duplicates_sources_and_restart_reopening(client, personal_db):
    from backend.forms.review import FormReviews

    apply(client, "remember_memory", {"content": "Vera Shah", "category": "name"})
    apply(client, "remember_memory", {"content": "Hindi", "category": "language"})
    snapshot = inspect(client)
    assert len(snapshot["suggestions"]) == 2
    initial = client.post("/forms/reviews", json={"inspection_id": snapshot["inspection_id"], "mappings": snapshot["suggestions"]}).json()
    assert initial["requires_confirmation"] and client.get("/forms/reviews").json() == []
    body = preview_review(client, snapshot, snapshot["suggestions"])
    saved = client.post("/forms/reviews", json=body).json()
    assert saved["success"] and not saved["requires_confirmation"]
    sheet = saved["output"]
    assert sheet["review_only"] and sheet["mappings"][1]["value"] == "hi"
    assert sheet["mappings"][1]["source"]["quote"] == "Hindi"
    assert sheet["unmapped_required"] == ["Email", "I accept the declaration"]
    for _ in range(10):
        assert client.post("/forms/reviews", json=body).json()["duplicate"]
    assert len(client.get("/forms/reviews").json()) == 1
    rows = await personal_db.fetch_all("SELECT * FROM personal_revisions WHERE resource='form_reviews'")
    assert len(rows) == 1
    reopened = await FormReviews().get(sheet["id"], verify=True)
    assert all(item["status"] == "current" for item in reopened["source_statuses"])
    audits = await personal_db.fetch_all("SELECT details FROM audit_logs WHERE action LIKE '%save_form_review%'")
    assert audits and all("Vera Shah" not in row["details"] and "Hindi" not in row["details"] for row in audits)


@pytest.mark.parametrize("markup", [
    '<form><input type="password" value="ignored-fixture"></form>',
    '<form><input name="otp" type="text"></form>',
    '<form><input autocomplete="cc-number"></form>',
    '<form><input name="generic" style="-webkit-text-security:disc"></form>',
    '<form><iframe src="https://example.invalid"></iframe><input name="name"></form>',
])
def test_protected_forms_are_refused_without_snapshots_or_values(client, markup):
    result = client.post("/forms/inspect", json={"mode": "pasted", "markup": markup}).json()
    assert not result["success"]
    assert form_reviews.inspections == {}
    assert "ignored-fixture" not in str(result)


def test_existing_values_scripts_hidden_fields_and_markup_are_not_captured(client):
    sentinel = "DoNotCaptureExistingValue"
    markup = f'<form><input type="hidden" name="csrf" value="{sentinel}"><label>Notes<textarea name="notes">{sentinel}<input name="fake"></textarea></label><label>Choice<select name="choice"><option value="one" selected>One</option></select></label><input name="name" value="{sentinel}"><script>fetch("https://example.invalid/{sentinel}")</script></form>'
    snapshot = inspect(client, markup)
    assert sentinel not in json.dumps(snapshot)
    assert len(snapshot["fields"]) == 3
    assert snapshot["fields"][0]["label"] == "Notes"
    assert snapshot["fields"][1]["label"] == "Choice"
    assert "fake" not in json.dumps(snapshot)
    assert all("value" not in field for field in snapshot["fields"])


def test_private_custom_disabled_and_file_controls_remain_manual(client):
    snapshot = inspect(client, '<form><input name="address"><input name="attachment" type="file"><input name="custom" pattern="(a+)+"><input name="fixed" readonly><input name="normal"></form>')
    assert all(field["blocked_reason"] for field in snapshot["fields"][:4])
    bad = client.post("/forms/reviews", json={"inspection_id": snapshot["inspection_id"], "mappings": [{"field_id": "f0", "kind": "manual", "quote": "Harmless fixture"}]}).json()
    assert not bad["success"] and "manual handling" in bad["error"]


@pytest.mark.asyncio
async def test_changed_expired_unapproved_or_archived_memory_cannot_be_used(client, personal_db):
    record = apply(client, "remember_memory", {"content": "Vera Shah", "category": "name"})
    snapshot = inspect(client)
    body = preview_review(client, snapshot, snapshot["suggestions"])
    await memory_manager.update_memory(record["id"], content="Vera Rao")
    result = client.post("/forms/reviews", json=body).json()
    assert not result["success"] and client.get("/forms/reviews").json() == []
    for values in ({"expires_at": (datetime.now(UTC) - timedelta(days=1)).isoformat()}, {"user_approved": False}, {"archived": True}):
        await memory_manager.update_memory(record["id"], **values)
        assert inspect(client)["suggestions"] == []


@pytest.mark.asyncio
async def test_document_quote_is_exact_and_rechecked_before_save_and_on_saved_review(client, tmp_path):
    file = tmp_path / "course.txt"
    file.write_text("Programme: Physics", encoding="utf-8")
    document = apply(client, "register_library_document", {"source_path": str(file), "title": "Course note", "category": "education", "expected_sha256": document_fingerprint(str(file))["sha256"]})
    apply(client, "index_library_document", {"document_id": document["id"], "expected_sha256": document["sha256"]})
    candidates = client.post("/forms/sources", json={"query": "Physics"}).json()["output"]["candidates"]
    candidate = candidates[0]
    snapshot = inspect(client, '<form><label>Course<input name="course"></label></form>')
    mapping = {"field_id": "f0", **{key: candidate[key] for key in ("kind", "source_id", "source_hash")}, "quote": "Physics"}
    invalid = client.post("/forms/reviews", json={"inspection_id": snapshot["inspection_id"], "mappings": [{**mapping, "quote": "Invented course"}]}).json()
    assert not invalid["success"]
    body = preview_review(client, snapshot, [mapping])
    saved = client.post("/forms/reviews", json=body).json()["output"]
    assert saved["mappings"][0]["source"]["location"] == "Lines 1–1"
    next_body = preview_review(client, snapshot, [mapping])
    file.write_text("Programme: Chemistry", encoding="utf-8")
    assert not client.post("/forms/reviews", json=next_body).json()["success"]
    checked = client.get(f"/forms/reviews/{saved['id']}?verify=true").json()
    assert checked["source_statuses"][0]["status"] == "changed_or_unavailable"
    assert checked["mappings"][0]["value"] == "Physics"


def test_ambiguous_saved_facts_are_not_suggested_and_inspections_expire(client):
    apply(client, "remember_memory", {"content": "Vera Shah", "category": "name"})
    apply(client, "remember_memory", {"content": "Vera Rao", "category": "name"})
    snapshot = inspect(client)
    assert not snapshot["suggestions"]
    form_reviews.inspections[snapshot["inspection_id"]]["created"] = time.monotonic() - 301
    result = client.post("/forms/reviews", json={"inspection_id": snapshot["inspection_id"], "mappings": [{"field_id": "f0", "kind": "manual", "quote": "Vera"}]}).json()
    assert not result["success"] and "expired" in result["error"]


def test_field_constraints_select_translation_and_bounded_payloads(client):
    fields = inspect_markup('<form><input name="score" type="number" min="0" max="100"><input name="exam" type="date"><select name="language"><option value="en">English</option><option value="hi">Hindi</option><option value="x" disabled>Disabled</option></select></form>')
    assert target_value(fields[0], "75") == "75"
    assert target_value(fields[1], "2026-10-26") == "2026-10-26"
    assert target_value(fields[2], "Hindi") == "hi"
    for field, value in ((fields[0], "101"), (fields[0], "NaN"), (fields[1], "01/02/2026"), (fields[2], "Disabled")):
        with pytest.raises(ValueError):
            target_value(field, value)
    assert client.post("/forms/inspect", json={"mode": "pasted", "markup": "x" * 32001}).status_code == 422
    with pytest.raises(ValueError, match="30"):
        inspect_markup("<form>" + '<input name="x">' * 31 + "</form>")
    zero_length = inspect_markup('<form><input name="empty" maxlength="0"></form>')[0]
    assert zero_length["blocked_reason"] and zero_length["max_length"] == 0


@pytest.mark.asyncio
async def test_save_is_exact_approved_under_turbo_and_deny_or_argument_tampering_cannot_save(client, personal_db, monkeypatch):
    snapshot = inspect(client)
    arguments = {"inspection_id": snapshot["inspection_id"], "mappings": [{"field_id": "f0", "kind": "manual", "quote": "Harmless fixture"}]}
    monkeypatch.setattr(confirmation_broker, "check_scoped_trust", lambda *args: True)
    result = await tool_executor.execute_tool("save_form_review", arguments, autonomy_level=AutonomyLevel.TURBO, is_turbo_scoped=True, confirmed=True)
    assert result.requires_confirmation
    assert result.untrusted_output
    client.post(f"/approvals/{result.approval_id}/decision", json={"decision": "deny"})
    denied = await tool_executor.execute_tool("save_form_review", arguments, approval_id=result.approval_id)
    assert not denied.success
    body = preview_review(client, snapshot, arguments["mappings"])
    body["mappings"][0]["quote"] = "Different value"
    assert not client.post("/forms/reviews", json=body).json()["success"]
    assert await personal_db.fetch_all("SELECT * FROM form_reviews") == []


@pytest.mark.asyncio
async def test_protected_values_validation_errors_and_audits_do_not_retain_secrets(client, personal_db):
    snapshot = inspect(client)
    forbidden = "my password is " + uuid.uuid4().hex
    result = client.post("/forms/reviews", json={"inspection_id": snapshot["inspection_id"], "mappings": [{"field_id": "f0", "kind": "manual", "quote": forbidden}]}).json()
    assert not result["success"] and forbidden not in str(result)
    invalid = client.post("/forms/reviews", json={"inspection_id": snapshot["inspection_id"], "mappings": [{"field_id": "f0", "kind": "bad-kind", "quote": forbidden}]}).json()
    assert not invalid["success"] and forbidden not in str(invalid)
    for table, column in (("audit_logs", "details"), ("form_reviews", "review_json")):
        rows = await personal_db.fetch_all(f"SELECT {column} FROM {table}")
        assert all(forbidden not in row[column] for row in rows)
    assert await personal_db.fetch_all("SELECT * FROM form_reviews") == []


def test_missing_browser_is_unavailable_and_never_starts_or_navigates(client, monkeypatch):
    start = AsyncMock()
    monkeypatch.setattr(browser_controller, "_ensure_browser", start)
    result = client.post("/forms/inspect", json={"mode": "browser"}).json()
    assert not result["success"] and "unavailable" in result["error"]
    start.assert_not_called()


@pytest.mark.asyncio
async def test_stop_blocks_save_and_everything_wipe_removes_reviews(client, personal_db):
    snapshot = inspect(client)
    body = preview_review(client, snapshot, [{"field_id": "f0", "kind": "manual", "quote": "Harmless fixture"}])
    get_settings().security.kill_switch_active = True
    assert not client.post("/forms/reviews", json=body).json()["success"]
    get_settings().security.kill_switch_active = False
    body = preview_review(client, snapshot, [{"field_id": "f0", "kind": "manual", "quote": "Harmless fixture"}])
    saved = client.post("/forms/reviews", json=body).json()
    assert saved["success"]
    get_settings().security.kill_switch_active = True
    assert client.get(f"/forms/reviews/{saved['output']['id']}?verify=true").status_code == 409
    get_settings().security.kill_switch_active = False
    await memory_manager.wipe_system_data(scope="everything", delete_backups=False)
    assert await personal_db.fetch_all("SELECT * FROM form_reviews") == []
    assert await personal_db.fetch_all("SELECT * FROM personal_revisions") == []


@pytest.mark.asyncio
async def test_real_browser_dom_metadata_does_not_read_or_fill_values_and_rejects_drift(client, personal_db, monkeypatch):
    from playwright.async_api import async_playwright

    apply(client, "remember_memory", {"content": "Vera Shah", "category": "name"})
    fixture = FORM.replace('name="full_name" required', 'name="full_name" value="ExistingBrowserValue" required')
    fixture = fixture.replace("<form>", '<form onsubmit="window.submissions++;return false" oninput="window.edits++">') + "<script>window.submissions=0;window.edits=0</script>"
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.route("http://127.0.0.1:17999/form", lambda route: route.fulfill(status=200, content_type="text/html", body=fixture))
        await page.goto("http://127.0.0.1:17999/form")
        monkeypatch.setattr(browser_controller, "_page", page)
        snapshot = await form_reviews.inspect("browser")
        assert "ExistingBrowserValue" not in json.dumps(snapshot)
        assert snapshot["suggestions"]
        arguments = {"inspection_id": snapshot["inspection_id"], "mappings": snapshot["suggestions"]}
        prepared = await tool_executor.execute_tool("save_form_review", arguments)
        assert prepared.requires_confirmation and prepared.approval_id
        assert confirmation_broker.decide(prepared.approval_id, True)
        saved = await tool_executor.execute_tool("save_form_review", arguments, approval_id=prepared.approval_id)
        assert saved.success
        assert await page.locator("#name").input_value() == "ExistingBrowserValue"
        assert await page.evaluate("({edits:window.edits, submissions:window.submissions})") == {"edits": 0, "submissions": 0}
        prepared = await tool_executor.execute_tool("save_form_review", arguments)
        assert prepared.approval_id and confirmation_broker.decide(prepared.approval_id, True)
        await page.locator('label[for="name"]').evaluate("el => el.textContent = 'Changed name label'")
        stale = await tool_executor.execute_tool("save_form_review", arguments, approval_id=prepared.approval_id)
        assert not stale.success and stale.error and "changed" in stale.error
        await page.evaluate("() => { const input=document.createElement('input');input.type='password';document.forms[0].append(input) }")
        with pytest.raises(ValueError, match="Protected"):
            await form_reviews.inspect("browser")
        await page.evaluate("() => { document.querySelectorAll('input[type=password]').forEach(el=>el.remove());document.querySelector('#name').style.webkitTextSecurity='disc' }")
        with pytest.raises(ValueError, match="masked"):
            await form_reviews.inspect("browser")
        await browser.close()


def test_option_metadata_cannot_persist_recognizable_credentials():
    fixture = "sk-" + uuid.uuid4().hex
    with pytest.raises(ValueError, match="Sensitive field metadata"):
        inspect_markup(f'<form><select name="language"><option value="{fixture}">English</option></select></form>')


@pytest.mark.asyncio
async def test_review_preview_is_untrusted_and_omitted_from_later_model_context(client):
    from backend.brain.context import ContextBuilder
    from backend.security.taint import DOCUMENT_RESULT_MARKER, taint_tracker

    snapshot = inspect(client)
    turn = uuid.uuid4().hex
    try:
        result = await tool_executor.execute_tool("save_form_review", {"inspection_id": snapshot["inspection_id"],
            "mappings": [{"field_id": "f0", "kind": "manual", "quote": "Localonlyreviewvalue"}]}, turn_id=turn)
        assert result.requires_confirmation and result.untrusted_output and taint_tracker.is_tainted(turn)
        history = [{"role": "assistant", "content": DOCUMENT_RESULT_MARKER + json.dumps(result.preview)}]
        messages = ContextBuilder().build_chat_messages(history, "Current request")
        assert all("Localonlyreviewvalue" not in message["content"] for message in messages)
    finally:
        taint_tracker.clear_turn(turn)
