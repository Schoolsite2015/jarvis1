"""Integration tests for Desktop Operator REST API endpoints."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.core.config import get_settings


@pytest.fixture
def auth_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("JARVIS_TEST_MODE", "1")
    settings = get_settings()
    orig_token = settings.security.session_token
    test_token = "valid_test_operator_session_token_1234567890!"
    settings.security.session_token = test_token

    app = create_app()
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    client.headers = {"Authorization": f"Bearer {test_token}"}
    try:
        yield client
    finally:
        settings.security.session_token = orig_token


def test_operator_contacts_api_lifecycle(auth_client: TestClient):
    # 1. Add contact
    res = auth_client.post(
        "/operator/contacts",
        json={
            "name": "Karan Singhania",
            "phone_e164": "+919123456789",
            "aliases": ["karan", "bro"],
            "notes": "Office colleague",
        },
    )
    assert res.status_code == 200
    contact_data = res.json()
    assert contact_data["name"] == "Karan Singhania"
    contact_id = contact_data["id"]

    # 2. List contacts
    res_list = auth_client.get("/operator/contacts")
    assert res_list.status_code == 200
    all_contacts = res_list.json()
    assert any(c["id"] == contact_id for c in all_contacts)

    # 3. Delete contact
    res_del = auth_client.delete(f"/operator/contacts/{contact_id}")
    assert res_del.status_code == 200
    assert res_del.json()["success"] is True


def test_operator_trust_grants_api_lifecycle(auth_client: TestClient, tmp_path: Path):
    # 1. Create grant
    res = auth_client.post(
        "/operator/grants",
        json={
            "scope_type": "folder",
            "scope_target": str(tmp_path),
            "duration_hours": 2.0,
            "max_tier": "T2",
        },
    )
    assert res.status_code == 200
    grant_data = res.json()
    assert grant_data["scope_type"] == "folder"
    grant_id = grant_data["id"]

    # 2. List active grants
    res_list = auth_client.get("/operator/grants")
    assert res_list.status_code == 200
    grants = res_list.json()
    assert any(g["id"] == grant_id for g in grants)

    # 3. Revoke grant
    res_rev = auth_client.post(f"/operator/grants/{grant_id}/revoke", json={})
    assert res_rev.status_code == 200
    assert res_rev.json()["success"] is True


def test_operator_artifacts_and_workflows_api(auth_client: TestClient):
    # List artifacts
    res_art = auth_client.get("/operator/artifacts")
    assert res_art.status_code == 200
    assert isinstance(res_art.json(), list)

    # List workflows
    res_wf = auth_client.get("/operator/workflows")
    assert res_wf.status_code == 200
    assert isinstance(res_wf.json(), list)

    # WhatsApp rate limits
    res_wa = auth_client.get("/operator/whatsapp/limits")
    assert res_wa.status_code == 200
    wa_data = res_wa.json()
    assert "hourly_limit" in wa_data
    assert "daily_limit" in wa_data


def test_operator_command_api(auth_client: TestClient):
    res = auth_client.post(
        "/operator/command",
        json={"prompt": "Send WhatsApp message to Rahul"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "clarification_needed"
    assert "message" in data["missing_slots"]
