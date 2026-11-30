"""Intelligent field mapping, validation, dynamic controls, and submission guards (synthetic fixtures)."""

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

from backend.forms.live import LiveForms
from backend.forms.live_schema import target_url
from backend.forms.mapper import map_form_fields
from backend.forms.validator import validate_planned_mappings
from backend.security import private_mode
from backend.tests.test_personal_center import client as client
from backend.tests.test_personal_center import personal_db as personal_db
from backend.tests.test_vault import approved, unlock
from backend.tests.test_vault import vault_env as vault_env
from backend.vault.crypto import VaultError
from backend.vault.service import digest

NEW_LIVE_ROUTES = ["map", "validate", "pause", "resume", "state"]


@pytest.mark.parametrize("path", NEW_LIVE_ROUTES)
def test_new_live_routes_auth_and_matrix(client, path):
    route = "/vault/live/" + path
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(encoding="utf-8")
    assert f"POST {route}" in matrix
    client.headers.pop("Authorization")
    assert client.post(route, json={}).status_code == 401


def test_target_url_allows_benign_query_and_spa_hash_while_rejecting_sensitive():
    url, origin = target_url("https://admissions.example.edu/apply?program=cs&year=2027")
    assert origin == "https://admissions.example.edu"
    url2, origin2 = target_url("https://portal.example.edu/#/application/step1")
    assert origin2 == "https://portal.example.edu"
    with pytest.raises(VaultError):
        target_url("https://example.org/form?token=secret123")
    with pytest.raises(VaultError):
        target_url("https://example.org/form#plainfragment")


def _synthetic_profile() -> list[dict[str, Any]]:
    return [
        {"field_key": "personal.legal_name", "value": "AARAV SHARMA", "sensitive": False, "verification_status": "verified", "auto_reuse": True, "requires_confirmation": False},
        {"field_key": "personal.preferred_name", "value": "Aaru", "sensitive": False, "verification_status": "verified", "auto_reuse": False, "requires_confirmation": True},
        {"field_key": "personal.dob", "value": "14-09-2011", "sensitive": False, "verification_status": "verified", "auto_reuse": True, "requires_confirmation": False},
        {"field_key": "personal.gender", "value": "Male", "sensitive": False, "verification_status": "verified", "auto_reuse": True, "requires_confirmation": False},
        {"field_key": "personal.email", "value": "aarav.test@example.invalid", "sensitive": False, "verification_status": "verified", "auto_reuse": True, "requires_confirmation": False},
        {"field_key": "personal.student_mobile", "value": "9000011111", "sensitive": False, "verification_status": "verified", "auto_reuse": True, "requires_confirmation": False},
        {"field_key": "family.parent_mobile", "value": "9000022222", "sensitive": False, "verification_status": "verified", "auto_reuse": True, "requires_confirmation": False},
        {"field_key": "personal.present_locality", "value": "Sample Nagar", "sensitive": False, "verification_status": "verified", "auto_reuse": True, "requires_confirmation": False},
        {"field_key": "personal.present_pin", "value": "221001", "sensitive": False, "verification_status": "verified", "auto_reuse": True, "requires_confirmation": False},
        {"field_key": "education.class10.board", "value": "CBSE", "sensitive": False, "verification_status": "verified", "auto_reuse": True, "requires_confirmation": False},
        {"field_key": "education.class10.percentage", "value": "89.2%", "sensitive": False, "verification_status": "verified", "auto_reuse": True, "requires_confirmation": False},
        {"field_key": "education.class12.school_name", "value": "Sample Senior Academy", "sensitive": False, "verification_status": "verified", "auto_reuse": True, "requires_confirmation": False},
        {"field_key": "education.class12.school_district", "value": "District One", "sensitive": False, "verification_status": "conflicted", "auto_reuse": False, "requires_confirmation": True, "discrepancy": {"alternate_value": "District Two", "alternate_source": "note", "note": "School district differs across sources"}},
        {"field_key": "education.explored_exams", "value": "JEE, SAT", "sensitive": False, "verification_status": "verified", "auto_reuse": False, "requires_confirmation": True, "never_auto_claim_qualification": True},
        {"field_key": "additional.annual_family_income", "value": "250000", "masked_value": "XX0000", "sensitive": True, "verification_status": "verified", "auto_reuse": False, "requires_confirmation": True},
        {"field_key": "identity.aadhaar_number", "value": "9999 8888 7777", "masked_value": "XXXX-XXXX-7777", "sensitive": True, "verification_status": "verified", "auto_reuse": False, "requires_confirmation": True},
    ]


def test_intelligent_mapper_enforces_guardrails():
    inspection = {
        "url": "https://admissions.example.edu/apply",
        "schema_hash": "hash1",
        "fields": [
            {"field_id": "f0", "label": "Candidate Name", "name": "cname", "type": "text", "required": True, "blocked_reason": ""},
            {"field_id": "f1", "label": "Parent Mobile Number", "name": "pmob", "type": "tel", "required": True, "blocked_reason": ""},
            {"field_id": "f2", "label": "Mobile Number", "name": "mob", "type": "tel", "required": True, "blocked_reason": ""},
            {"field_id": "f3", "label": "Date of Birth", "name": "dob", "type": "date", "required": True, "blocked_reason": ""},
            {"field_id": "f4", "label": "House Number / Street", "name": "house", "type": "text", "required": True, "blocked_reason": ""},
            {"field_id": "f5", "label": "Class 10 Percentage", "name": "pct10", "type": "text", "required": True, "blocked_reason": ""},
            {"field_id": "f6", "label": "Class 12 School District", "name": "dist12", "type": "text", "required": True, "blocked_reason": ""},
            {"field_id": "f7", "label": "JEE Score / Rank", "name": "jee_score", "type": "text", "required": False, "blocked_reason": ""},
            {"field_id": "f8", "label": "Any Chronic Health Condition?", "name": "health", "type": "text", "required": False, "blocked_reason": ""},
            {"field_id": "f9", "label": "Annual Family Income", "name": "income", "type": "text", "required": True, "blocked_reason": ""},
            {"field_id": "f10", "label": "Aadhaar Number", "name": "aadhaar", "type": "text", "required": True, "blocked_reason": ""},
            {"field_id": "f11", "label": "Upload Class 10 Marksheet", "name": "doc10", "type": "file", "accept": ".pdf", "required": True, "blocked_reason": ""},
        ],
    }
    docs_meta = [
        {"document_id": "d12", "name": "marksheet_final.pdf", "doc_type": "class12_marksheet", "mime_type": "application/pdf", "verification_status": "verified"},
    ]
    mapped = map_form_fields(inspection, _synthetic_profile(), docs_meta)
    by_fid = {m["field_id"]: m for m in mapped["mappings"]}

    assert by_fid["f0"]["proposed_value"] == "AARAV SHARMA"  # Never "Aaru"
    assert by_fid["f1"]["proposed_value"] == "9000022222"  # Parent mobile only
    assert by_fid["f2"]["status"] == "ambiguous"  # Student vs Parent mobile clarified
    assert by_fid["f3"]["proposed_value"] == "2011-09-14"  # DD-MM-YYYY -> YYYY-MM-DD for type=date
    assert by_fid["f4"]["status"] == "missing"  # Never invents house number
    assert by_fid["f5"]["proposed_value"] == "89.2%"
    assert by_fid["f6"]["status"] == "needs_confirmation" and by_fid["f6"]["discrepancy"] is not None
    assert by_fid["f7"]["status"] == "interest_not_qualification"
    assert by_fid["f8"]["status"] == "missing" and by_fid["f8"]["ask_fresh"] is True
    assert by_fid["f9"]["status"] == "needs_confirmation" and by_fid["f9"]["proposed_value"] == ""
    assert by_fid["f10"]["status"] == "needs_confirmation" and by_fid["f10"]["masked_value"] == "XXXX-XXXX-7777" and by_fid["f10"]["proposed_value"] == ""
    assert by_fid["f11"]["status"] == "missing"  # Never selects class12_marksheet for Class 10 slot!


def test_validator_checks_cross_page_and_duplicate_submission():
    inspection = {
        "url": "https://university.example.edu/apply",
        "page_title": "University Admission Form",
        "heading": "Step 2",
        "schema_hash": "h2",
        "already_submitted_notice": False,
        "fields": [
            {"field_id": "f0", "label": "PIN Code", "name": "pin", "type": "text", "required": True, "blocked_reason": ""},
            {"field_id": "f1", "label": "Email", "name": "email", "type": "email", "required": True, "blocked_reason": ""},
        ],
    }
    res = validate_planned_mappings(
        inspection,
        [
            {"field_id": "f0", "value": "22100", "vault_field_key": "personal.present_pin", "raw_digest": "new"},
            {"field_id": "f1", "value": "bad-email", "vault_field_key": "personal.email", "raw_digest": "e2"},
        ],
        session_history={"personal.present_pin": {"raw_digest": "old"}},
        submitted_signatures={"https://university.example.edu/apply::h2"},
    )
    assert not res["valid"]
    assert res["consequential"] is True
    assert len(res["errors"]) >= 2  # Duplicate submission + bad email
    assert len(res["warnings"]) >= 2  # 5-digit PIN + cross-page mismatch


COMPLEX_HTML = """
<h1>University Admission Portal</h1>
<form action="/submit" method="post">
  <fieldset><legend>Gender</legend>
    <label><input type="radio" name="gender" value="M" required> Male</label>
    <label><input type="radio" name="gender" value="F" required> Female</label>
  </fieldset>
  <label>Exam Status
    <select name="status" id="exam-status" onchange="if(this.value==='passed'){const d=document.getElementById('cond-wrap'); if(!d.querySelector('input')){d.innerHTML='<label>Passing Year<input name=pyear required></label>';}}">
      <option value="">Choose</option>
      <option value="appearing">Appearing</option>
      <option value="passed">Passed</option>
    </select>
  </label>
  <div id="cond-wrap"></div>
  <label>Skills<select name="skills" multiple><option value="cs">CS</option><option value="ai">AI</option><option value="bio">Bio</option></select></label>
  <label>Aadhaar Number<input name="aadhaar" required></label>
  <label for="hidden-file" style="display:inline-block;padding:4px;border:1px solid #000">Upload Marksheet</label>
  <input id="hidden-file" type="file" name="marksheet" accept=".txt,.pdf" style="display:none">
  <button type="submit">Submit Application</button>
</form>
"""


@pytest.mark.asyncio
async def test_playwright_complex_controls_conditional_fields_pause_and_guardian_gate(client, vault_env):
    cred, _ = unlock(client)
    # Seed synthetic Aadhaar and sample file in Vault
    stage_p = client.post("/vault/profile/stage", json={"fields": json.dumps([{"field_key": "identity.aadhaar_number", "value": "9999 8888 7777"}])})
    approved(client, "/vault/profile/commit", {"draft_id": stage_p.json()["draft_id"], "draft_hash": stage_p.json()["draft_hash"], "lease_id": cred["lease_id"]})
    sample = b"Marksheet sample bytes"
    stage_d = client.post("/vault/live/documents/stage", json={"name": "class10.txt", "bytes": base64.b64encode(sample).decode(), "doc_type": "class10_marksheet"})
    doc_id = stage_d.json()["document_id"]
    approved(client, "/vault/live/documents/commit", stage_d.json())

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        context = await browser.new_context()
        page = await context.new_page()
        await page.route("https://university.example/**", lambda req: req.fulfill(status=200, content_type="text/html", body=COMPLEX_HTML))
        await page.goto("https://university.example/apply")

        manager = LiveForms()
        owner = client.headers["X-Jarvis-Vault-Client"]
        cap = client.headers["X-Jarvis-Vault"]
        token = secrets.token_urlsafe(32)
        display, display_cap = uuid.uuid4().hex, secrets.token_urlsafe(32)
        vault_env.store.claim_display(display, digest(display_cap))
        vault_env.displays[display] = digest(display_cap)
        private_mode.clients.add(display)
        job = {
            "id": uuid.uuid4().hex, "client": owner, "access_hash": digest(token), "identity": vault_env.lease["identity"],
            "origin": "https://university.example", "url": page.url, "page": page, "browser": browser, "context": context,
            "vault": vault_env, "display_client": display, "display_cap": display_cap, "controller": AsyncMock(),
            "close_lock": asyncio.Lock(), "status": "ready", "workflow_step": "ready", "paused": False,
            "blocked": 0, "allow_navigation": False, "allow_post": False, "verified": None, "uploads": {},
            "filled_fields": {}, "session_history": {}, "submitted_signatures": set(),
        }
        manager.job = job
        args = {"session_id": job["id"], "session_access": token}
        try:
            # 1. Pause/Resume enforcement
            manager.pause(owner, args)
            with pytest.raises(VaultError, match="paused"):
                await manager.prepare(vault_env, owner, cap, dict(args, mode="fill", mappings=json.dumps([{"field_id": "f0", "value": True}])))
            manager.resume(owner, args)

            # 2. Fill radio + select + multiselect + Aadhaar vault ref + hidden file input + conditional field trigger
            insp = await manager.inspect(job)
            status_fid = next(f["field_id"] for f in insp["fields"] if f["name"] == "status")
            skills_fid = next(f["field_id"] for f in insp["fields"] if f["name"] == "skills")

            # Batch triggers conditional field on status="passed" before skills/aadhaar
            p1 = await manager.prepare(
                vault_env, owner, cap,
                dict(args, mode="fill", mappings=json.dumps([
                    {"field_id": "f0", "value": True},
                    {"field_id": status_fid, "value": "passed"},
                    {"field_id": skills_fid, "value": ["cs", "ai"]},
                ])),
            )
            r1 = await manager.plan(vault_env, owner, cap, dict(args, **p1), uuid.uuid4().hex)
            assert r1["status"] == "conditional_fields_detected"
            assert any(f["name"] == "pyear" for f in r1["new_fields"])

            # 3. Inspect newly revealed field & fill remaining including hidden file & Aadhaar vault ref
            insp2 = await manager.inspect(job)
            pyear_fid = next(f["field_id"] for f in insp2["fields"] if f["name"] == "pyear")
            skills_fid2 = next(f["field_id"] for f in insp2["fields"] if f["name"] == "skills")
            aadhaar_fid2 = next(f["field_id"] for f in insp2["fields"] if f["name"] == "aadhaar")
            file_fid2 = next(f["field_id"] for f in insp2["fields"] if f["name"] == "marksheet")

            p2 = await manager.prepare(
                vault_env, owner, cap,
                dict(args, mode="fill", mappings=json.dumps([
                    {"field_id": pyear_fid, "value": "2025"},
                    {"field_id": skills_fid2, "value": ["cs", "ai"]},
                    {"field_id": aadhaar_fid2, "value": "", "vault_field_key": "identity.aadhaar_number"},
                    {"field_id": file_fid2, "value": "", "document_id": doc_id},
                ])),
            )
            preview = await manager.plan(vault_env, owner, cap, dict(args, **p2))
            aadhaar_prev = next(p for p in preview["private_preview"] if p["field_id"] == aadhaar_fid2)
            assert aadhaar_prev["value"] == "XXXX-XXXX-7777"  # Masked in preview!

            r2 = await manager.plan(vault_env, owner, cap, dict(args, **p2), uuid.uuid4().hex)
            assert r2["status"] == "filled_verify_application_state"
            assert await page.locator('[name="aadhaar"]').input_value() == "9999 8888 7777"
            assert await page.locator('[name="pyear"]').input_value() == "2025"

            # 4. Consequential submission requires guardian confirmation and prevents duplicates
            submit_aid = next(a["action_id"] for a in insp2["actions"] if "Submit" in a["label"])
            with pytest.raises(VaultError, match="guardian"):
                await manager.prepare(vault_env, owner, cap, dict(args, mode="submit", action_id=submit_aid, mappings="[]"))
            sub_plan = await manager.prepare(vault_env, owner, cap, dict(args, mode="submit", action_id=submit_aid, mappings="[]", guardian_confirmed="true"))
            sub_res = await manager.plan(vault_env, owner, cap, dict(args, **sub_plan), uuid.uuid4().hex)
            assert sub_res["status"] == "submission_action_executed_review_site_result"
            with pytest.raises(VaultError, match="Duplicate submission"):
                await manager.prepare(vault_env, owner, cap, dict(args, mode="submit", action_id=submit_aid, mappings="[]", guardian_confirmed="true"))
        finally:
            await manager.close_job(job)
