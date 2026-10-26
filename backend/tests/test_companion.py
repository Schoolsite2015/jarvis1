"""Real isolated SQLite/auth/broker checks; model calls explicitly mocked."""

import asyncio
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.brain.ollama import OllamaChatResponse, ollama_provider
from backend.companion import CompanionService, companion_service
from backend.core.config import get_settings
from backend.security.auth import rate_limiter
from backend.storage.audit import audit_manager
from backend.storage.database import DatabaseManager


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(companion_service, "db", DatabaseManager(tmp_path / "companion.sqlite3", auto_migrate=False))
    monkeypatch.setattr(companion_service, "pairing", None)
    monkeypatch.setattr(companion_service, "active", {})
    monkeypatch.setattr(get_settings().security, "kill_switch_active", False)
    monkeypatch.setattr(audit_manager, "db", DatabaseManager(tmp_path / "audit.db"))
    monkeypatch.setattr(ollama_provider, "is_reachable", AsyncMock(return_value=True))
    monkeypatch.setattr(ollama_provider, "list_models", AsyncMock(return_value=[]))
    rate_limiter._failures.clear()
    result = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    result.headers["Authorization"] = "Bearer " + get_settings().security.session_token
    yield result
    rate_limiter._failures.clear()


def approved(client: TestClient, path: str, body: dict[str, Any]) -> Any:
    preview = client.post(path, json=body)
    assert preview.status_code == 200, preview.text
    data = preview.json()
    assert data["requires_confirmation"]
    assert client.post(f"/approvals/{data['approval_id']}/decision", json={"decision": "approve"}).status_code == 200
    return client.post(path, json=dict(body, approval_id=data["approval_id"]))


def enrolled(client: TestClient) -> tuple[dict[str, Any], str]:
    result = approved(client, "/companion/pairings", {"name": "Test phone"})
    assert result.status_code == 200
    code = result.json()["code"]
    response = client.post("/companion/device/enroll", headers={"Authorization": "Bearer " + code}, json={})
    assert response.status_code == 200, response.text
    return response.json(), code


@pytest.mark.parametrize("method,path", [
    ("GET", "/companion/devices"), ("POST", "/companion/pairings"), ("POST", "/companion/revoke"),
    ("POST", "/companion/device/enroll"), ("GET", "/companion/device/status"), ("POST", "/companion/device/chat")])
def test_routes_require_auth_and_matrix(client, method, path):
    unauth = TestClient(client.app, base_url="http://127.0.0.1:8000")
    assert unauth.request(method, path, json={}).status_code == 401
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(encoding="utf-8")
    assert method + " " + path in matrix


def test_pairing_requires_exact_approval_and_single_use_code(client):
    pending = client.post("/companion/pairings", json={"name": "Test phone"}).json()
    assert companion_service.pairing is None
    client.post(f"/approvals/{pending['approval_id']}/decision", json={"decision": "approve"})
    assert client.post("/companion/pairings", json={"name": "Other phone", "approval_id": pending["approval_id"]}).status_code == 403
    data, code = enrolled(client)
    assert data["scope"] == "chat_only"
    assert client.post("/companion/device/enroll", json={}, headers={"Authorization": "Bearer " + code}).status_code == 401
    assert data["token"].encode() not in companion_service.db.db_path.read_bytes()
    assert client.get("/companion/devices").json()[0]["name"] == "Test phone"


def test_five_wrong_guesses_disable_the_code(client):
    code = approved(client, "/companion/pairings", {"name": "Test phone"}).json()["code"]
    for _ in range(5):
        assert client.post("/companion/device/enroll", json={}, headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.post("/companion/device/enroll", json={}, headers={"Authorization": "Bearer " + code}).status_code == 401


def test_expiry_and_denial_fail_closed(client):
    code = approved(client, "/companion/pairings", {"name": "Test phone"}).json()["code"]
    assert companion_service.pairing is not None
    companion_service.pairing["expires"] = 0
    assert not companion_service.valid_code(code)
    pending = client.post("/companion/pairings", json={"name": "Another phone"}).json()
    client.post(f"/approvals/{pending['approval_id']}/decision", json={"decision": "deny"})
    assert client.post("/companion/pairings", json={"name": "Another phone", "approval_id": pending["approval_id"]}).status_code == 403


def test_device_token_cannot_control_desktop_or_approve_actions(client):
    data, _ = enrolled(client)
    headers = {"Authorization": "Bearer " + data["token"]}
    for method, path in [("GET", "/status"), ("GET", "/companion/devices"), ("POST", "/companion/pairings"),
                         ("POST", "/approvals/example/decision"), ("POST", "/tools/execute")]:
        rate_limiter._failures.clear()
        assert client.request(method, path, headers=headers, json={}).status_code == 401
    assert client.get("/companion/device/status", headers=headers).json()["scope"] == "chat_only"
    assert client.get("/companion/device/status", headers=headers).json()["model_available"] is False
    assert client.get("/companion/device/status").status_code == 401


def test_revocation_is_confirmed_durable_and_immediate(client):
    data, _ = enrolled(client)
    pending = client.post("/companion/revoke", json={"device_id": data["device_id"]}).json()
    assert pending["requires_confirmation"]
    headers = {"Authorization": "Bearer " + data["token"]}
    assert client.get("/companion/device/status", headers=headers).status_code == 200
    assert approved(client, "/companion/revoke", {"device_id": data["device_id"]}).status_code == 200
    assert client.get("/companion/device/status", headers=headers).status_code == 401
    assert client.get("/companion/devices").json()[0]["revoked_at"]


async def test_new_service_restores_credential_and_revocation_from_real_sqlite(tmp_path):
    database = DatabaseManager(tmp_path / "durable.sqlite3", auto_migrate=False)
    first = CompanionService(database)
    device = await first.enroll(first.issue_code("Test phone"))
    second = CompanionService(database)
    assert await second.authenticate(device["token"])
    await second.revoke(device["device_id"])
    assert await CompanionService(database).authenticate(device["token"]) is None


async def test_two_simultaneous_enrollments_cannot_replay_one_code(tmp_path):
    service = CompanionService(DatabaseManager(tmp_path / "single-use.sqlite3", auto_migrate=False))
    code = service.issue_code("Test phone")
    results = await asyncio.gather(service.enroll(code), service.enroll(code), return_exceptions=True)
    assert sum(isinstance(result, dict) for result in results) == 1
    assert sum(isinstance(result, PermissionError) for result in results) == 1


def test_clock_real_model_mock_and_stop_are_explicit(client, monkeypatch):
    data, _ = enrolled(client)
    headers = {"Authorization": "Bearer " + data["token"]}
    model = AsyncMock(return_value=OllamaChatResponse(content="Explicitly mocked reply", model="test"))
    monkeypatch.setattr(ollama_provider, "chat", model)
    result = client.post("/companion/device/chat", json={"text": "What time is it?"}, headers=headers)
    assert result.json()["source"] == "system_clock"
    model.assert_not_called()
    result = client.post("/companion/device/chat", json={"text": "Explain RAM"}, headers=headers)
    assert result.json()["source"] == "local_model"
    assert model.call_args.kwargs["model"] == result.json()["model"]
    assert "CHAT ONLY" in model.call_args.kwargs["messages"][0]["content"]
    get_settings().security.kill_switch_active = True
    assert client.post("/companion/device/chat", json={"text": "time"}, headers=headers).status_code == 423


async def test_global_stop_cancels_active_companion_request():
    from backend.api.websocket import stop_command_tasks

    started = asyncio.Event()
    async def work() -> None:
        started.set()
        await asyncio.Event().wait()
    task = asyncio.create_task(work())
    await started.wait()
    companion_service.active[task] = "test-device"
    try:
        await stop_command_tasks()
        assert task.cancelled()
    finally:
        companion_service.active.pop(task, None)
