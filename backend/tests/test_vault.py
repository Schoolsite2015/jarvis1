"""Real Windows DPAPI/SQLite tests with disposable, noncredential markers only."""

import asyncio
import json
import os
import time
import uuid
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from backend.api import vault as api
from backend.computer_use.browser import BrowserController
from backend.computer_use.screen import ScreenCapturer
from backend.computer_use.uia import UIAController
from backend.core.config import get_settings
from backend.operator.adapters.secure_blocklist import is_window_blocked
from backend.operator.adapters.windows_ocr import windows_ocr
from backend.operator.computer import ComputerOperator
from backend.security import private_mode
from backend.security.confirmation import confirmation_broker
from backend.security.kill_switch import kill_switch
from backend.storage.audit import audit_manager
from backend.tests.test_personal_center import client as client
from backend.tests.test_personal_center import personal_db as personal_db
from backend.tools.allowlist import SecurityValidationError, allowlist_manager
from backend.tools.builtin.files import CopyFileTool, is_sensitive_path
from backend.tools.executor import tool_executor
from backend.vault import service
from backend.vault.crypto import VaultError, dpapi
from backend.vault.service import VaultService
from backend.vault.store import VaultStore, safe_path


@pytest.fixture(autouse=True)
def vault_env(monkeypatch):
    root = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("vault-" + uuid.uuid4().hex)
    vault = VaultService(VaultStore(root / "private_vault/vault.db"))
    monkeypatch.setattr(api, "vault", vault)
    monkeypatch.setattr(service, "vault", vault)
    monkeypatch.setattr(private_mode, "clients", set())
    monkeypatch.setattr(private_mode, "active_browser_operations", 0)
    monkeypatch.setattr(private_mode, "storage_unavailable", False)
    yield vault
    vault.revoke()
    private_mode.clients.clear()


def approved(client, path, body) -> tuple[Any, dict[str, Any]]:
    preview = client.post(path, json=body)
    assert preview.status_code == 200
    ticket = preview.json()
    assert ticket["requires_confirmation"]
    assert client.post(f"/approvals/{ticket['approval_id']}/decision", json={"decision": "approve"}).status_code == 200
    request = dict(body, approval_id=ticket["approval_id"])
    return client.post(path, json=request), request


def unlock(client) -> tuple[dict[str, Any], dict[str, Any]]:
    client.headers["X-Jarvis-Vault-Client"] = uuid.uuid4().hex
    state = client.get("/vault/status").json()["state"]
    result, body = approved(client, "/vault/unlock", {"expected_state": state})
    assert result.status_code == 200, result.text
    credential = result.json()
    client.headers["X-Jarvis-Vault"] = credential["capability"]
    return credential, body


def save(client) -> tuple[dict[str, Any], dict[str, Any], str, str]:
    label, value = "DisposableLabel-" + uuid.uuid4().hex, "DisposableValue-" + uuid.uuid4().hex
    staged = client.post("/vault/stage", json={"label": label, "kind": "note", "value": value})
    assert staged.status_code == 200
    args = {k: staged.json()[k] for k in ("draft_id", "record_hash", "lease_id")}
    result, body = approved(client, "/vault/commit", args)
    assert result.status_code == 200, result.text
    return result.json(), body, label, value


ROUTES = [("GET", "/vault/status"), ("POST", "/vault/unlock"), ("POST", "/vault/lock"),
          ("GET", "/vault/items"), ("POST", "/vault/stage"), ("POST", "/vault/commit"), ("POST", "/vault/reveal"), ("POST", "/vault/display-reset")]


@pytest.mark.parametrize("method,path", ROUTES)
def test_every_route_requires_desktop_auth_and_matrix(client, method, path):
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(encoding="utf-8")
    assert method + " " + path in matrix
    client.headers.pop("Authorization")
    assert client.request(method, path, json={} if method == "POST" else None).status_code == 401


def test_status_does_not_create_files(client, vault_env):
    data = client.get("/vault/status")
    assert data.headers["Cache-Control"] == "no-store"
    assert data.json()["state"] == "uninitialized"
    assert not vault_env.store.path.exists()


def test_real_dpapi_roundtrip_and_integrity():
    marker = os.urandom(32)
    wrapped = dpapi(marker)
    assert marker not in wrapped
    assert dpapi(wrapped, decrypt=True) == marker
    with pytest.raises(VaultError):
        dpapi(b"invalid encrypted blob", decrypt=True)


def test_real_save_restart_catalog_reveal_and_no_plaintext_disk_or_audit(client, vault_env, personal_db):
    credential, _ = unlock(client)
    entry, _, label, value = save(client)
    assert value not in json.dumps(vault_env.drafts, default=str)
    assert label not in json.dumps(vault_env.drafts, default=str)
    with vault_env.store.connect() as connection:
        assert connection.execute("SELECT preimage FROM creates").fetchone()[0] is None
    catalog = client.get("/vault/items").json()["items"]
    assert catalog[0]["label"] == label and "value" not in catalog[0]
    body = {"entry_id": entry["id"], "record_hash": entry["record_hash"], "lease_id": credential["lease_id"]}
    result, used = approved(client, "/vault/reveal", body)
    assert result.json()["value"] == value
    assert client.post("/vault/reveal", json=used).status_code == 403
    assert client.post("/vault/lock", json={}).status_code == 200
    assert not private_mode.protected()
    restarted = VaultService(VaultStore(vault_env.store.path))
    api.vault = restarted
    service.vault = restarted
    try:
        new_credential, _ = unlock(client)
        assert new_credential["capability"] != credential["capability"]
        assert client.get("/vault/items").json()["items"][0]["label"] == label
        args = dict(body, lease_id=new_credential["lease_id"])
        result, _ = approved(client, "/vault/reveal", args)
        assert result.json()["value"] == value
        restarted.revoke()
        with personal_db.get_connection() as connection:
            connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        for path in [*vault_env.store.path.parent.glob("*"), *personal_db.db_path.parent.glob("*.db*")]:
            raw = path.read_bytes()
            assert label.encode() not in raw and value.encode() not in raw
    finally:
        restarted.revoke()


def test_approvals_are_exact_single_use_even_in_turbo(client, vault_env, monkeypatch):
    monkeypatch.setattr(get_settings().security, "autonomy_level", "Turbo")
    credential, used_unlock = unlock(client)
    assert client.post("/vault/unlock", json=used_unlock).status_code in (403, 409)
    entry, used_save, _, _ = save(client)
    assert client.post("/vault/commit", json=used_save).status_code == 403
    with vault_env.store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == 1
    args = {"entry_id": entry["id"], "record_hash": entry["record_hash"], "lease_id": credential["lease_id"]}
    ticket = client.post("/vault/reveal", json=args).json()
    confirmation_broker.decide(ticket["approval_id"], True)
    assert client.post("/vault/reveal", json=dict(args, record_hash="0" * 64, approval_id=ticket["approval_id"])).status_code == 409
    assert client.post("/vault/reveal", json=dict(args, approval_id=ticket["approval_id"])).status_code == 200


def test_denied_approval_and_expired_draft_cannot_save(client, vault_env):
    unlock(client)
    draft = client.post("/vault/stage", json={"label": "Temporary", "kind": "note", "value": "Discarded"}).json()
    args = {k: draft[k] for k in ("draft_id", "record_hash", "lease_id")}
    ticket = client.post("/vault/commit", json=args).json()
    confirmation_broker.decide(ticket["approval_id"], False)
    assert client.post("/vault/commit", json=dict(args, approval_id=ticket["approval_id"])).status_code == 403
    vault_env.lease["deadline"] = time.monotonic() - 1
    assert client.get("/vault/items").status_code == 403
    assert not vault_env.drafts and vault_env.lease is None
    assert private_mode.protected()
    assert client.post("/vault/lock", json={}).status_code == 200
    assert not private_mode.protected()


def test_wrong_capability_and_foreign_display_cannot_release_shield(client, vault_env):
    unlock(client)
    original = client.headers["X-Jarvis-Vault"]
    client.headers["X-Jarvis-Vault"] = "wrong"
    assert client.get("/vault/items").status_code == 403
    assert client.post("/vault/lock", json={}).status_code == 403
    assert private_mode.protected()
    client.headers["X-Jarvis-Vault"] = original
    assert client.post("/vault/lock", json={}).status_code == 200


def test_kill_zeroes_key_revokes_drafts_but_preserves_display_shield(client, vault_env):
    unlock(client)
    key = vault_env.lease["key"]
    kill_switch.halt()
    assert not any(key) and vault_env.lease is None
    assert private_mode.protected()
    assert client.get("/vault/items").status_code == 403
    assert client.post("/vault/lock", json={}).status_code == 200


@pytest.mark.parametrize("column", ["title_cipher", "value_cipher", "title_nonce", "value_nonce", "created", "id"])
def test_authenticated_envelope_rejects_tampering(client, vault_env, column):
    credential, _ = unlock(client)
    entry, _, _, _ = save(client)
    with vault_env.store.connect() as connection:
        connection.execute(f"UPDATE entries SET {column}=?", ("tampered" if column in {"created", "id"} else b"tampered",))
    row = vault_env.store.rows()[0]
    args = {"entry_id": row["id"], "record_hash": vault_env.store.metadata(row)["record_hash"], "lease_id": credential["lease_id"]}
    if column.startswith("value"):
        result, _ = approved(client, "/vault/reveal", args)
        assert result.status_code == 409
    else:
        assert client.get("/vault/items").status_code == 403


def test_root_tamper_does_not_reset_existing_store(client, vault_env):
    unlock(client)
    client.post("/vault/lock", json={})
    with vault_env.store.connect() as connection:
        connection.execute("UPDATE vault_meta SET check_cipher=?", (b"broken",))
    state = client.get("/vault/status").json()["state"]
    result, _ = approved(client, "/vault/unlock", {"expected_state": state})
    assert result.status_code == 409
    assert vault_env.lease is None
    with vault_env.store.connect() as connection:
        assert connection.execute("SELECT check_cipher FROM vault_meta").fetchone()[0] == b"broken"


@pytest.mark.parametrize("data", [{"label": {"private": "must not echo"}}, {"label": "x", "kind": "invalid", "value": "must not echo"}, {"value": "must not echo", "unexpected": "anything"}])
def test_private_validation_errors_never_echo_input(client, data):
    unlock(client)
    response = client.post("/vault/stage", json=data)
    assert response.status_code == 400
    assert "must not echo" not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_audit_failure_blocks_plaintext_delivery(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    entry, _, _, _ = save(client)
    args = {"entry_id": entry["id"], "record_hash": entry["record_hash"], "lease_id": credential["lease_id"]}
    ticket = client.post("/vault/reveal", json=args).json()
    confirmation_broker.decide(ticket["approval_id"], True)
    monkeypatch.setattr(audit_manager, "log_audit", AsyncMock(side_effect=OSError("unavailable")))
    result = client.post("/vault/reveal", json=dict(args, approval_id=ticket["approval_id"]))
    assert result.status_code == 409


def test_private_paths_are_filtered_and_cloud_redirects_rejected(vault_env, tmp_path):
    assert is_sensitive_path(vault_env.store.path)
    with pytest.raises(SecurityValidationError, match="Private vault storage"):
        allowlist_manager.validate_folder_path(vault_env.store.path.parent)
    for path in [Path.home() / "Documents/private_vault/vault.db", Path(os.environ["LOCALAPPDATA"]) / "OneDrive/private_vault/vault.db", Path(os.environ["LOCALAPPDATA"]) / "x/../vault.db"]:
        with pytest.raises(VaultError):
            safe_path(path)


@pytest.mark.asyncio
async def test_generic_copy_cannot_export_private_store(client, vault_env, tmp_path):
    unlock(client)
    save(client)
    target = tmp_path / "exported.db"
    with pytest.raises(SecurityValidationError, match="Private vault storage"):
        await CopyFileTool().execute(source_path=str(vault_env.store.path), destination_path=str(target))
    assert not target.exists()


def test_capture_and_uia_are_blocked_before_native_calls(client, vault_env, monkeypatch):
    unlock(client)
    grab = Mock(side_effect=AssertionError("native capture must not execute"))
    monkeypatch.setattr("backend.computer_use.screen.ImageGrab.grab", grab)
    capture = ScreenCapturer(vault_env.store.path.parent / "shots")
    assert capture.capture_full_screen() == (None, 0, 0)
    assert capture.capture_window() == (None, {})
    assert capture.detect_elements() == []
    assert windows_ocr.capture_window_and_ocr(0)["status"] == "unavailable"
    assert is_window_blocked("JARVIS")
    with pytest.raises(private_mode.PrivateDisplayError):
        UIAController().list_windows()
    with pytest.raises(private_mode.PrivateDisplayError):
        ComputerOperator.read_text(None)
    assert not grab.called


@pytest.mark.asyncio
async def test_browser_and_tool_entry_points_cannot_bypass_private_display(client, vault_env):
    unlock(client)
    with pytest.raises(private_mode.PrivateDisplayError):
        await BrowserController().extract_data()
    result = await tool_executor.execute_tool("screenshot", {})
    assert not result.success and result.error and "private vault" in result.error


@pytest.mark.asyncio
async def test_inflight_browser_work_blocks_unlock_until_finished(vault_env, monkeypatch):
    monkeypatch.setattr(get_settings().security, "kill_switch_active", False)
    entered, release = asyncio.Event(), asyncio.Event()

    @private_mode.browser_shield
    async def pending():
        entered.set()
        await release.wait()

    task = asyncio.create_task(pending())
    await entered.wait()
    with pytest.raises(VaultError, match="browser operations"):
        vault_env.unlock(uuid.uuid4().hex, "uninitialized")
    assert not vault_env.store.path.exists()
    release.set()
    await task
    assert private_mode.active_browser_operations == 0


def test_ciphertext_receipt_deduplicates_create(client, vault_env):
    unlock(client)
    entry, used, _, _ = save(client)
    row = vault_env.drafts[used["draft_id"]]["row"]
    assert vault_env.store.commit(used["draft_id"], row) == entry
    assert len(vault_env.store.rows()) == 1
    with vault_env.store.connect() as connection:
        connection.execute("UPDATE entries SET value_cipher=?", (b"damaged",))
    with pytest.raises(VaultError, match="verification"):
        vault_env.store.commit(used["draft_id"], row)


def test_old_expiry_callback_cannot_revoke_new_session(client, vault_env):
    original, _ = unlock(client)
    assert client.post("/vault/lock", json={}).status_code == 200
    current, _ = unlock(client)
    vault_env.expire(original["lease_id"])
    assert vault_env.lease["id"] == current["lease_id"]
    assert client.get("/vault/items").status_code == 200


def test_new_client_does_not_unshield_previous_display(client, vault_env):
    original, _ = unlock(client)
    old_client = client.headers["X-Jarvis-Vault-Client"]
    current, _ = unlock(client)
    new_client = client.headers["X-Jarvis-Vault-Client"]
    assert private_mode.clients == {old_client, new_client}
    assert client.post("/vault/lock", json={}).status_code == 200
    assert private_mode.protected()
    assert vault_env.lease is None
    vault_env.lock(old_client, original["capability"])
    assert not private_mode.protected()
    assert current["capability"] != original["capability"]


def test_incomplete_store_never_gets_reset(client, vault_env):
    vault_env.store.path.parent.mkdir(parents=True)
    vault_env.store.path.write_bytes(b"incomplete")
    assert not client.get("/vault/status").json()["available"]
    assert vault_env.store.path.read_bytes() == b"incomplete"


def test_private_display_claim_survives_restart_and_own_acknowledgement(client, vault_env):
    credential, _ = unlock(client)
    client_id = client.headers["X-Jarvis-Vault-Client"]
    vault_env.revoke()
    private_mode.clients.clear()  # Simulate the restarted interpreter, with an old HUD still open.
    restarted = VaultService(VaultStore(vault_env.store.path))
    assert restarted.status()["display_shield"]
    assert private_mode.clients == {client_id} and restarted.lease is None
    restarted.lock(client_id, credential["capability"])
    assert not private_mode.protected()
    assert not restarted.store.display_claims()


def test_abandoned_display_recovery_requires_exact_t4_and_keeps_snapshot(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    save(client)
    assert client.post("/vault/display-reset", json={"display_state": vault_env.display_state()}).status_code == 409
    vault_env.revoke()
    state = vault_env.display_state()
    preview = client.post("/vault/display-reset", json={"display_state": state}).json()
    ticket = confirmation_broker.get_approval(preview["approval_id"])
    assert ticket is not None
    assert ticket.tier.value == "T4" and "EVERY old Vault HUD" in preview["preview"]["description"]
    assert credential["capability"] not in json.dumps(ticket.model_dump(mode="json"))
    monkeypatch.setattr(get_settings().security, "autonomy_level", "Turbo")
    assert client.post("/vault/display-reset", json={"display_state": state, "approval_id": ticket.id}).status_code == 403
    confirmation_broker.decide(ticket.id, True)
    assert client.post("/vault/display-reset", json={"display_state": "changed", "approval_id": ticket.id}).status_code == 409
    result = client.post("/vault/display-reset", json={"display_state": state, "approval_id": ticket.id})
    assert result.status_code == 200 and result.json()["cleared"]
    assert not private_mode.protected()
    assert len(vault_env.store.rows()) == 1
    with vault_env.store.connect() as connection:
        assert json.loads(connection.execute("SELECT snapshot FROM display_resets").fetchone()[0])
    assert client.post("/vault/display-reset", json={"display_state": state, "approval_id": ticket.id}).status_code == 409


def test_unicode_validation_never_echoes_private_input(client):
    unlock(client)
    response = client.post("/vault/stage", content=b'{"label":"\\ud800","kind":"note","value":"private"}', headers={"Content-Type": "application/json"})
    assert response.status_code == 400 and "private" not in response.text


def test_runtime_reparse_chain_is_rejected(vault_env):
    import subprocess

    parent = vault_env.store.path.parent.parent
    parent.mkdir(parents=True)
    target = parent / "actual"
    target.mkdir()
    redirect = parent / "redirect"
    # Junction creation is a Windows local test fixture, never a production fallback.
    result = subprocess.run(["powershell.exe", "-NoProfile", "-Command", "New-Item", "-ItemType", "Junction", "-Path", str(redirect), "-Target", str(target)], capture_output=True)
    assert result.returncode == 0
    with pytest.raises(VaultError, match="Redirected"):
        safe_path(redirect / "private_vault/vault.db")


@pytest.mark.asyncio
async def test_general_wipe_preserves_vault_and_revokes_lease(client, vault_env, personal_db):
    from backend.storage.memories import memory_manager

    unlock(client)
    save(client)
    await memory_manager.wipe_system_data(scope="everything", delete_backups=False)
    assert vault_env.lease is None and len(vault_env.store.rows()) == 1
    assert private_mode.protected()
