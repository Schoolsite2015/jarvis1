"""Real auth/broker/SQLite protocol tests; simulated phone receipts, no physical UI claim."""

import asyncio
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.companion import companion_service
from backend.core.config import get_settings
from backend.phone_control import PhoneAction, phone_control
from backend.security.taint import taint_tracker
from backend.storage.database import DatabaseManager


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        companion_service, "db", DatabaseManager(tmp_path / "companion.sqlite3", auto_migrate=False)
    )
    monkeypatch.setattr(companion_service, "pairing", None)
    monkeypatch.setattr(
        phone_control, "db", DatabaseManager(tmp_path / "phone_control.sqlite3", auto_migrate=False)
    )
    monkeypatch.setattr(phone_control, "sessions", {})
    monkeypatch.setattr(get_settings().security, "kill_switch_active", False)
    monkeypatch.setattr(get_settings().security, "autonomy_level", "Balanced")
    result = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    result.headers["Authorization"] = "Bearer " + get_settings().security.session_token
    return result


def enroll(client: TestClient) -> tuple[str, dict[str, str]]:
    code = companion_service.issue_code("Controlled test phone")
    data = client.post(
        "/companion/device/enroll", json={}, headers={"Authorization": "Bearer " + code}
    ).json()
    return data["device_id"], {"Authorization": "Bearer " + data["token"]}


def grant(client: TestClient, device: str) -> str:
    body = {"device_id": device, "enabled": True}
    preview = client.post("/companion/control/grant", json=body).json()
    assert preview["requires_confirmation"]
    client.post(f"/approvals/{preview['approval_id']}/decision", json={"decision": "approve"})
    response = client.post(
        "/companion/control/grant", json={**body, "approval_id": preview["approval_id"]}
    )
    assert response.status_code == 200, response.text
    return str(preview["approval_id"])


def session(
    client: TestClient,
    headers: Any,
    identifier: str = "test-session",
    start: bool = True,
    **extra: Any,
) -> Any:
    return client.post(
        "/companion/device/control/poll",
        headers=headers,
        json={"session_id": identifier, "start": start, "ready": True, **extra},
    )


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/companion/control"),
        ("POST", "/companion/control/grant"),
        ("POST", "/companion/control/command"),
        ("POST", "/companion/control/stop"),
        ("POST", "/companion/device/control/poll"),
    ],
)
def test_auth_and_documented_route_matrix(client, method, path):
    headers = {"Authorization": ""}
    assert (
        client.request(
            method, path, headers=headers, json={} if method == "POST" else None
        ).status_code
        == 401
    )
    assert path in (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(
        encoding="utf-8"
    )


def test_chat_pairing_does_not_grant_control_or_desktop_authority(client):
    device, headers = enroll(client)
    assert not session(client, headers).json()["active"]
    assert client.get("/companion/control", headers=headers).status_code == 401
    assert session(client, client.headers).status_code == 401
    assert client.get("/companion/control").json()[0]["enabled"] is False
    result = client.post(
        "/companion/control/command",
        json={"device_id": device, "action": "launch_app", "query": "Browser"},
    ).json()
    assert result["status"] == "permission_required"


def test_grant_is_exact_single_use_and_requires_phone_opt_in(client, monkeypatch):
    device, headers = enroll(client)
    monkeypatch.setattr(get_settings().security, "autonomy_level", "Turbo")
    approval = grant(client, device)
    assert (
        client.post(
            "/companion/control/grant",
            json={"device_id": device, "enabled": True, "approval_id": approval},
        ).status_code
        == 403
    )
    assert not session(client, headers, start=False).json()["active"]
    assert session(client, headers).json()["active"]
    expires = phone_control.sessions[device]["expires"]
    assert session(client, headers).json()["active"]
    assert phone_control.sessions[device]["expires"] == expires


def test_leases_are_not_replayed_and_receipts_are_device_bound(client):
    device, headers = enroll(client)
    grant(client, device)
    session(client, headers)
    body = {
        "device_id": device,
        "action": "launch_app",
        "query": "Browser",
        "task_id": uuid.uuid4().hex,
    }
    first = client.post("/companion/control/command", json=body).json()
    duplicate = client.post("/companion/control/command", json=body).json()
    assert first["status"] == "queued" and duplicate["duplicate"]
    lease = session(client, headers, start=False).json()["task"]
    assert lease["task_id"] == body["task_id"]
    assert session(client, headers, start=False).json()["task"] is None
    receipt = {
        "task_id": lease["task_id"],
        "lease": lease["lease"],
        "status": "completed",
        "verified": True,
        "detail": "Controlled simulated device verification",
    }
    assert (
        session(client, headers, start=False, receipt={**receipt, "lease": "wrong"}).status_code
        == 409
    )
    _, other = enroll(client)
    assert not session(client, other, receipt=receipt).json()["active"]
    assert session(client, headers, start=False, receipt=receipt).status_code == 200
    assert session(client, headers, start=False, receipt=receipt).status_code == 200
    own = next(d for d in client.get("/companion/control").json() if d["device_id"] == device)
    assert own["tasks"][0]["status"] == "completed"


def test_stop_revoke_and_backend_restart_do_not_restore_a_session(client):
    device, headers = enroll(client)
    grant(client, device)
    session(client, headers)
    client.post("/companion/control/command", json={"device_id": device, "action": "navigate_home"})
    lease = session(client, headers, start=False).json()["task"]
    client.post("/companion/control/stop", json={"device_id": device})
    assert not session(client, headers, start=False).json()["active"]
    assert client.get("/companion/control").json()[0]["tasks"][0]["status"] == "uncertain"
    session(client, headers)
    phone_control.sessions.clear()  # A real process restart loses all opt-in session state.
    assert not session(client, headers, start=False).json()["active"]
    assert lease


def test_stale_phone_stop_cannot_cancel_a_new_session(client):
    device, headers = enroll(client)
    grant(client, device)
    session(client, headers, "old")
    session(client, headers, "new")
    session(client, headers, "old", start=False, ready=False)
    assert session(client, headers, "new", start=False).json()["active"]


def test_taint_and_ask_everything_require_broker_before_queue(client, monkeypatch):
    device, headers = enroll(client)
    grant(client, device)
    session(client, headers)
    for tainted in (False, True):
        task = uuid.uuid4().hex
        monkeypatch.setattr(
            get_settings().security, "autonomy_level", "Balanced" if tainted else "Ask-Everything"
        )
        if tainted:
            taint_tracker.mark_tainted(task, "external_test_document", "Untrusted test input")
        body = {"device_id": device, "task_id": task, "action": "launch_app", "query": "Browser"}
        result = client.post("/companion/control/command", json=body).json()
        assert result["status"] == "waiting_approval"
        assert session(client, headers, start=False).json()["task"] is None
        taint_tracker.clear_turn(task)


def test_expiry_refuses_old_tasks_and_unverified_success(client):
    device, headers = enroll(client)
    grant(client, device)
    session(client, headers)
    task = uuid.uuid4().hex
    client.post(
        "/companion/control/command",
        json={"device_id": device, "task_id": task, "action": "navigate_home"},
    )
    lease = session(client, headers, start=False).json()["task"]
    receipt = {
        "task_id": task,
        "lease": lease["lease"],
        "status": "completed",
        "verified": False,
        "detail": "No OS observation",
    }
    session(client, headers, start=False, receipt=receipt)
    assert client.get("/companion/control").json()[0]["tasks"][0]["status"] == "uncertain"
    phone_control.sessions[device]["expires"] = 0
    assert not session(client, headers, start=False).json()["active"]


def test_unimplemented_actions_and_oversized_receipts_are_refused(client):
    device, headers = enroll(client)
    for action in ("tap", "type_text", "send_message", "call", "delete", "shell"):
        assert (
            client.post(
                "/companion/control/command", json={"device_id": device, "action": action}
            ).status_code
            == 422
        )
    receipt = {
        "task_id": "x",
        "lease": "x",
        "status": "completed",
        "verified": True,
        "detail": "x",
        "apps": [{"label": "Test fixture", "package": "test.fixture"}] * 26,
    }
    assert session(client, headers, receipt=receipt).status_code == 422


@pytest.mark.asyncio
async def test_twenty_concurrent_deliveries_create_one_phone_task(client):
    # Fixture is synchronous; service concurrency is exercised on its real SQLite store.
    device = "controlled-concurrency-device"
    await phone_control.set_grant(device, True, "none")
    await phone_control.poll(device, "session", True, True, None)
    revision = phone_control.grant(device)["revision"]
    request = PhoneAction(
        device_id=device,
        session_id="session",
        grant_revision=revision,
        task_id=uuid.uuid4().hex,
        action="navigate_home",
    )
    # Bypass only the pairing fixture lookup, not the transaction/lease logic.
    results = await asyncio.gather(
        *(asyncio.to_thread(phone_control._queue, request) for _ in range(20))
    )
    assert sum(not result.get("duplicate") for result in results) == 1
    assert (await phone_control.poll(device, "session", False, True, None))["task"]
    assert (await phone_control.poll(device, "session", False, True, None))["task"] is None
