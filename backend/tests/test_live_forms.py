"""Private HTTP/DPAPI tests and explicitly owned Chromium fixtures, not public-site acceptance."""

import asyncio
import base64
import json
import secrets
import uuid
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest
from playwright.async_api import async_playwright

from backend.assistant.local_commands import run_local_command
from backend.core.config import get_settings
from backend.forms.live import LiveForms, live_forms
from backend.forms.live_schema import target_url
from backend.security import private_mode
from backend.security.confirmation import confirmation_broker
from backend.tests.test_personal_center import client as client
from backend.tests.test_personal_center import personal_db as personal_db
from backend.tests.test_vault import approved, unlock
from backend.tests.test_vault import vault_env as vault_env
from backend.vault.crypto import VaultError
from backend.vault.service import digest

PATHS = ["documents/stage", "documents/commit", "documents/list", "documents/extract", "open", "inspect", "prepare", "execute", "close"]


@pytest.mark.parametrize("path", PATHS)
def test_auth_and_matrix(client, path):
    route = "/vault/live/" + path
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(encoding="utf-8")
    assert "POST " + route in matrix
    client.headers.pop("Authorization")
    assert client.post(route, json={}).status_code == 401


@pytest.mark.parametrize("url", ["http://example.org/form", "https://127.0.0.1/form", "https://a:b@example.org/form", "https://example.org/form?private=value", "https://example.org/form#data", "https://example.org:8080/form", "https://bitwarden.com/form", "https://example.org/login", "file:///private", "javascript:alert(1)"])
def test_unsafe_targets(url):
    with pytest.raises(VaultError):
        target_url(url)


def test_private_upload_save_extraction_and_no_plaintext(client, vault_env, personal_db):
    unlock(client)
    marker = "Disposable document name " + uuid.uuid4().hex
    raw = ("Full name: " + marker + "\nDate of birth: 2000-10-29\n").encode()
    stage = client.post("/vault/live/documents/stage", json={"name": "sample.txt", "bytes": base64.b64encode(raw).decode()})
    assert stage.status_code == 200 and stage.headers["cache-control"] == "no-store"
    draft = stage.json()
    assert raw.decode() not in repr(vault_env.document_drafts)
    result, used = approved(client, "/vault/live/documents/commit", draft)
    assert result.status_code == 200
    assert client.post("/vault/live/documents/commit", json=used).status_code == 409
    docs = client.post("/vault/live/documents/list", json={}).json()["documents"]
    assert docs == [{"document_id": draft["document_id"], "name": "sample.txt"}]
    extracted = client.post("/vault/live/documents/extract", json={"document_id": draft["document_id"]})
    assert extracted.status_code == 200 and extracted.json()["available"]
    assert extracted.json()["candidates"][0]["value"] == marker
    for path in (vault_env.store.path, personal_db.db_path):
        assert marker.encode() not in path.read_bytes()
    assert client.post("/vault/lock", json={}).status_code == 200
    assert client.post("/vault/live/documents/extract", json={"document_id": draft["document_id"]}).status_code == 409


@pytest.mark.parametrize("payload", [{"name": "../escape.txt", "bytes": "YQ=="}, {"name": "bad.exe", "bytes": "YQ=="}, {"name": "x.txt", "bytes": "invalid"}, {"name": "x.txt", "bytes": ""}])
def test_invalid_uploads_and_private_error_no_echo(client, payload):
    unlock(client)
    response = client.post("/vault/live/documents/stage", json=payload)
    assert response.status_code == 409
    assert payload["name"] not in response.text


def test_exact_t3_keeps_private_preview_out_of_generic_broker(client, monkeypatch, personal_db):
    credential, _ = unlock(client)
    private = "Disposable selected private text"
    preview = {"description": "Exact real action", "origin": "https://form.example", "mode": "fill", "count": 1, "action_label": private,
               "private_preview": [{"label": "Name", "value": private}]}
    monkeypatch.setattr(live_forms, "plan", AsyncMock(side_effect=lambda *a: dict(preview)))
    monkeypatch.setattr(get_settings().security, "autonomy_level", "Turbo")
    monkeypatch.setattr(confirmation_broker, "check_scoped_trust", lambda *a: True)
    args = {"session_id": "session", "session_access": "owned-only", "plan_id": "plan", "plan_hash": "hash", "lease_id": credential["lease_id"]}
    result = client.post("/vault/live/execute", json=args)
    assert result.status_code == 200
    ticket = confirmation_broker.get_approval(result.json()["approval_id"])
    assert ticket and ticket.tier.value == "T3"
    assert private not in ticket.model_dump_json() and private.encode() not in personal_db.db_path.read_bytes()
    assert result.json()["private_preview"][0]["value"] == private
    assert client.post("/vault/live/execute", json=dict(args, approval_id=ticket.id)).status_code == 403
    confirmation_broker.decide(ticket.id, False)
    assert client.post("/vault/live/execute", json=dict(args, approval_id=ticket.id)).status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize("text", ["JARVIS, fill my application form.", "Complete my registration form using Aadhaar 1234 5678 9123.", "fill my form https://www.selenium.dev/selenium/web/web-form.html"])
async def test_natural_request_no_private_values_to_chat(text):
    result = await run_local_command(text, uuid.uuid4().hex)
    assert result and result[1]["private_form_input"] and result[1]["output"]["navigate_to"] == "live_form"
    assert "1234" not in str(result)


FIRST = '''<form action="/submit" method="post"><label>Full name<input name="name" required></label><label>Email<input name="email" type="email" required></label><label>Date picker<input name="date" onkeyup="window.dateValue=this.value" onblur="this.value=window.dateValue||''"></label><label>Course<select name="course"><option value="a">Alpha</option><option value="b">Beta</option></select></label><label>Consent declaration<input name="agree" type="checkbox" required></label><button type="button" onclick="location.href='/second'">Next</button><button type="submit">Submit</button></form>'''
SECOND = '<form><label>Grade<input name="grade" required></label><button type="button">Continue</button></form>'


@pytest.fixture
async def real_fixture(client, vault_env):
    credential, _ = unlock(client)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        context = await browser.new_context()
        page = await context.new_page()
        requests = []

        async def route(request):
            requests.append((request.request.url, request.request.method))
            await request.fulfill(status=200, content_type="text/html", body=SECOND if request.request.url.endswith("/second") else FIRST)

        await page.route("https://forms.example/**", route)
        await page.goto("https://forms.example/first")
        manager = LiveForms()
        owner = client.headers["X-Jarvis-Vault-Client"]
        token = secrets.token_urlsafe(32)
        display, display_cap = uuid.uuid4().hex, secrets.token_urlsafe(32)
        vault_env.store.claim_display(display, digest(display_cap))
        vault_env.displays[display] = digest(display_cap)
        private_mode.clients.add(display)
        job = {"id": uuid.uuid4().hex, "client": owner, "access_hash": digest(token), "identity": vault_env.lease["identity"], "origin": "https://forms.example", "url": page.url,
               "page": page, "browser": browser, "context": context, "vault": vault_env, "display_client": display, "display_cap": display_cap,
               "controller": AsyncMock(), "close_lock": asyncio.Lock(), "status": "ready", "blocked": 0, "allow_navigation": False, "allow_post": False, "verified": None, "uploads": {}}
        manager.job = job
        args = {"session_id": job["id"], "session_access": token}
        try:
            yield manager, job, args, credential, requests
        finally:
            await manager.close_job(job)


async def prepare(manager, vault, client, args, mappings, mode="fill", action_id="") -> dict[str, Any]:
    plan = await manager.prepare(vault, client.headers["X-Jarvis-Vault-Client"], client.headers["X-Jarvis-Vault"], dict(args, mappings=json.dumps(mappings), mode=mode, action_id=action_id))
    return dict(args, **plan)


async def execute(manager, vault, client, args) -> dict[str, Any]:
    return dict(await manager.plan(vault, client.headers["X-Jarvis-Vault-Client"], client.headers["X-Jarvis-Vault"], args, uuid.uuid4().hex))


@pytest.mark.asyncio
async def test_real_fixture_validation_recovery_snapshot_and_no_replay(real_fixture, client, vault_env):
    manager, job, args, _, _ = real_fixture
    mappings = [{"field_id": "f0", "value": "Disposable name"}, {"field_id": "f1", "value": "invalid-email"}, {"field_id": "f2", "value": "10/29/2026"}, {"field_id": "f3", "value": "Beta"}, {"field_id": "f4", "value": True}]
    plan = await prepare(manager, vault_env, client, args, mappings)
    assert await job["page"].locator('[name="name"]').input_value() == ""
    result = await execute(manager, vault_env, client, plan)
    assert result["status"] == "needs_correction"
    assert not result["fields"][1]["valid"]
    assert await job["page"].locator('[name="date"]').input_value() == "10/29/2026"
    assert await job["page"].locator('[name="course"]').input_value() == "b"
    with pytest.raises(VaultError):
        await execute(manager, vault_env, client, plan)
    corrected = await prepare(manager, vault_env, client, args, [{"field_id": "f1", "value": "practice@example.invalid"}])
    assert (await execute(manager, vault_env, client, corrected))["status"] == "filled_verify_application_state"
    assert b"Disposable name" not in vault_env.store.path.read_bytes()
    with vault_env.store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM private_form_operations").fetchone()[0] == 2


@pytest.mark.asyncio
async def test_real_fixture_multi_page_transition_and_stale_schema(real_fixture, client, vault_env):
    manager, job, args, _, _ = real_fixture
    inspection = await manager.inspect(job)
    next_id = next(a["action_id"] for a in inspection["actions"] if a["label"] == "Next")
    plan = await prepare(manager, vault_env, client, args, [{"field_id": "f0", "value": "Disposable name"}, {"field_id": "f1", "value": "practice@example.invalid"}, {"field_id": "f4", "value": True}], "next", next_id)
    result = await execute(manager, vault_env, client, plan)
    assert result["status"] == "page_changed"
    fields = (await manager.inspect(job))["fields"]
    assert fields[0]["label"] == "Grade" and fields[0]["required"]
    second = await prepare(manager, vault_env, client, args, [{"field_id": "f0", "value": "A"}])
    await job["page"].locator('[name="grade"]').evaluate("e=>e.name='changed'")
    with pytest.raises(VaultError):
        await execute(manager, vault_env, client, second)
    assert await job["page"].locator("input").input_value() == ""


@pytest.mark.asyncio
async def test_next_detects_unmapped_required_fields_without_navigation(real_fixture, client, vault_env):
    manager, job, args, _, requests = real_fixture
    inspection = await manager.inspect(job)
    next_id = next(a["action_id"] for a in inspection["actions"] if a["label"] == "Next")
    plan = await prepare(manager, vault_env, client, args, [{"field_id": "f0", "value": "Disposable name"}], "next", next_id)
    result = await execute(manager, vault_env, client, plan)
    assert result["status"] == "needs_correction"
    assert any(r["field_id"] == "f1" and not r["valid"] for r in result["fields"])
    assert job["page"].url.endswith("/first")
    assert not any(url.endswith("/second") for url, _ in requests)
    assert not job["allow_post"] and not job["allow_navigation"]


@pytest.mark.asyncio
@pytest.mark.parametrize("mutation", ["document.querySelector('button').textContent='Changed action'", "document.querySelector('[name=email]').value='changed@example.invalid'"])
async def test_next_rechecks_action_and_unmapped_values_after_last_input(real_fixture, client, vault_env, mutation):
    manager, job, args, _, _ = real_fixture
    fill = await prepare(manager, vault_env, client, args, [{"field_id": "f0", "value": "Disposable name"}, {"field_id": "f1", "value": "practice@example.invalid"}, {"field_id": "f4", "value": True}])
    await execute(manager, vault_env, client, fill)
    await job["page"].locator('[name="name"]').evaluate("(e,script)=>e.addEventListener('input',()=>{ " + mutation + " })")
    inspection = await manager.inspect(job)
    next_id = next(a["action_id"] for a in inspection["actions"] if a["label"] == "Next")
    plan = await prepare(manager, vault_env, client, args, [{"field_id": "f0", "value": "Reviewed change"}], "next", next_id)
    result = await execute(manager, vault_env, client, plan)
    assert result["status"] == "interrupted_no_automatic_retry"
    assert job["page"].url.endswith("/first")
    assert not job["allow_navigation"] and not job["allow_post"]


@pytest.mark.asyncio
@pytest.mark.parametrize("label", ["Pay now", "Delete application", "Sign in"])
async def test_sensitive_actions_cannot_use_form_submission(real_fixture, client, vault_env, label):
    manager, job, args, _, _ = real_fixture
    await job["page"].locator("button").first.evaluate("(e,label)=>e.textContent=label", label)
    inspection = await manager.inspect(job)
    action = next(a["action_id"] for a in inspection["actions"] if a["label"] == label)
    with pytest.raises(VaultError, match="manual handling"):
        await prepare(manager, vault_env, client, args, [], "submit", action)


@pytest.mark.asyncio
async def test_final_submit_requires_separate_snapshot_and_fresh_contents(real_fixture, client, vault_env):
    manager, job, args, _, requests = real_fixture
    fill = await prepare(manager, vault_env, client, args, [{"field_id": "f0", "value": "Disposable name"}, {"field_id": "f1", "value": "practice@example.invalid"}, {"field_id": "f4", "value": True}])
    await execute(manager, vault_env, client, fill)
    inspection = await manager.inspect(job)
    submit = next(a["action_id"] for a in inspection["actions"] if a["label"] == "Submit")
    with pytest.raises(VaultError):
        await prepare(manager, vault_env, client, args, [], "next", submit)
    ticket = await prepare(manager, vault_env, client, args, [], "submit", submit)
    assert not any(method == "POST" for _, method in requests)
    await job["page"].locator('[name="name"]').fill("Changed after preview")
    with pytest.raises(VaultError):
        await execute(manager, vault_env, client, ticket)
    assert not any(method == "POST" for _, method in requests)
    refreshed = await prepare(manager, vault_env, client, args, [], "submit", submit)
    result = await execute(manager, vault_env, client, refreshed)
    assert result["status"] == "submission_action_executed_review_site_result"
    assert any(method == "POST" for _, method in requests)


@pytest.mark.asyncio
async def test_browser_latch_survives_vault_lock_then_confirmed_close(real_fixture, client, vault_env):
    manager, job, args, _, _ = real_fixture
    assert client.post("/vault/lock", json={}).status_code == 200
    assert private_mode.protected()
    result = await manager.close(client.headers["X-Jarvis-Vault-Client"], args)
    assert result["closed"] and not private_mode.protected()
