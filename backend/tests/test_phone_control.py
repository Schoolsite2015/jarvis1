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
from backend.phone_control import (
    ALL_ACTIONS,
    BASE_ACTIONS,
    PhoneAction,
    PhoneControl,
    phone_control,
)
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


def grant(client: TestClient, device: str, actions: list[str] | None = None) -> str:
    body: dict[str, Any] = {"device_id": device, "enabled": True}
    if actions is not None:
        body["actions"] = actions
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


def test_legacy_grant_does_not_acquire_back_even_when_new_phone_advertises_it(client):
    device, headers = enroll(client)
    phone_control.initialize()
    con = phone_control.db.get_connection()
    try:
        con.execute("INSERT INTO grants VALUES(?,?,?)", (device, "legacy-review", 1))
        con.commit()
    finally:
        con.close()
    assert phone_control.grant(device)["actions"] == list(BASE_ACTIONS)
    assert session(client, headers, supported_actions=list(ALL_ACTIONS)).json()["active"]
    response = client.post("/companion/control/command", json={"device_id": device, "action": "navigate_back"}).json()
    assert response["status"] == "permission_required" and "outside" in response["message"]
    assert session(client, headers, start=False, supported_actions=list(ALL_ACTIONS)).json()["task"] is None
    request = PhoneAction(device_id=device, session_id="test-session", grant_revision="legacy-review", task_id=uuid.uuid4().hex, action="navigate_back")
    with pytest.raises(PermissionError, match="outside"):
        asyncio.run(phone_control.queue(request))


def test_scope_schema_extension_snapshots_existing_grants_before_change(tmp_path):
    import sqlite3

    store = DatabaseManager(tmp_path / "legacy.sqlite3", auto_migrate=False)
    with store.get_connection() as con:
        con.execute("CREATE TABLE grants (device_id TEXT PRIMARY KEY, revision TEXT NOT NULL, enabled INTEGER NOT NULL)")
        con.execute("INSERT INTO grants VALUES('legacy-device','approved-legacy',1)")
        con.commit()
    migrated = PhoneControl(store)
    assert migrated.grant("legacy-device")["actions"] == list(BASE_ACTIONS)
    backups = list((tmp_path / "backups").glob("phone_control_before_scopes_*.sqlite3"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as con:
        assert con.execute("SELECT revision,enabled FROM grants").fetchone() == ("approved-legacy", 1)
        assert con.execute("SELECT 1 FROM sqlite_master WHERE name='grant_actions'").fetchone() is None
    migrated.grant("legacy-device")
    assert len(list((tmp_path / "backups").glob("phone_control_before_scopes_*.sqlite3"))) == 1


def test_grant_approval_cannot_be_reused_with_expanded_actions(client):
    device, _ = enroll(client)
    body = {"device_id": device, "enabled": True}
    preview = client.post("/companion/control/grant", json=body).json()
    client.post(f"/approvals/{preview['approval_id']}/decision", json={"decision": "approve"})
    changed = client.post("/companion/control/grant", json={**body, "approval_id": preview["approval_id"], "actions": list(ALL_ACTIONS)})
    assert changed.status_code == 403
    assert not phone_control.grant(device)["enabled"]
    correct = client.post("/companion/control/grant", json={**body, "approval_id": preview["approval_id"]})
    assert correct.status_code == 200
    assert phone_control.grant(device)["actions"] == list(BASE_ACTIONS)


@pytest.mark.parametrize("verified", [False, True])
def test_back_needs_both_exact_grant_and_matching_phone_capability(client, verified):
    device, headers = enroll(client)
    grant(client, device, list(ALL_ACTIONS))
    assert session(client, headers).json()["active"]  # Old APK remains compatible with its three actions.
    refused = client.post("/companion/control/command", json={"device_id": device, "action": "navigate_back"}).json()
    assert refused["status"] == "permission_required" and "does not support" in refused["message"]
    assert not session(client, headers, start=False, supported_actions=list(ALL_ACTIONS)).json()["active"]
    assert session(client, headers, "navigation-session", supported_actions=list(ALL_ACTIONS)).json()["active"]
    task = uuid.uuid4().hex
    queued = client.post("/companion/control/command", json={"device_id": device, "action": "navigate_back", "task_id": task}).json()
    assert queued["status"] == "queued"
    leased = session(client, headers, "navigation-session", start=False, supported_actions=list(ALL_ACTIONS)).json()["task"]
    assert leased["action"] == "navigate_back"
    receipt = {"task_id": task, "lease": leased["lease"], "status": "completed", "verified": verified, "detail": "Isolated simulated window transition"}
    response = session(client, headers, "navigation-session", start=False, supported_actions=list(ALL_ACTIONS), receipt=receipt)
    assert response.status_code == 200
    state = client.get("/companion/control").json()[0]
    assert state["actions"] == list(ALL_ACTIONS) and state["supported_actions"] == list(ALL_ACTIONS)
    assert state["tasks"][0]["status"] == ("completed" if verified else "uncertain")


def test_reducing_scope_invalidates_back_lease_and_session(client):
    device, headers = enroll(client)
    grant(client, device, list(ALL_ACTIONS))
    session(client, headers, supported_actions=list(ALL_ACTIONS))
    client.post("/companion/control/command", json={"device_id": device, "action": "navigate_back"})
    assert session(client, headers, start=False, supported_actions=list(ALL_ACTIONS)).json()["task"]
    grant(client, device)  # Exact reviewed reduction to the original three actions.
    assert not session(client, headers, start=False, supported_actions=list(ALL_ACTIONS)).json()["active"]
    state = client.get("/companion/control").json()[0]
    assert state["actions"] == list(BASE_ACTIONS)
    assert state["tasks"][0]["status"] == "uncertain"


def test_unknown_or_corrupt_scopes_fail_closed(client):
    device, headers = enroll(client)
    assert client.post("/companion/control/grant", json={"device_id": device, "enabled": True, "actions": ["shell"]}).status_code == 422
    assert session(client, headers, supported_actions=["tap"]).status_code == 422
    grant(client, device)
    con = phone_control.db.get_connection()
    try:
        con.execute("UPDATE grant_actions SET actions=? WHERE device_id=?", ('["shell"]', device))
        con.commit()
    finally:
        con.close()
    assert phone_control.grant(device)["actions"] == []
    assert not session(client, headers).json()["active"]
