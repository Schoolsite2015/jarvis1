"""Immutable history acceptance with real DPAPI/SQLite and disposable markers."""

import json
import time
import uuid
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest

from backend.core.config import get_settings
from backend.security.confirmation import confirmation_broker
from backend.security.kill_switch import kill_switch
from backend.storage.audit import audit_manager
from backend.tests.test_personal_center import client as client
from backend.tests.test_personal_center import personal_db as personal_db
from backend.tests.test_vault import approved, save, unlock
from backend.tests.test_vault import vault_env as vault_env
from backend.vault.crypto import VaultError
from backend.vault.history import VaultHistory

ROUTES = ["/vault/versions", "/vault/versions/stage", "/vault/versions/commit", "/vault/versions/restore"]


def stage(client, head, credential, label=None, value=None) -> tuple[dict[str, Any], str, str]:
    label = label or "CorrectionLabel-" + uuid.uuid4().hex
    value = value or "CorrectionValue-" + uuid.uuid4().hex
    response = client.post("/vault/versions/stage", json={"entry_id": head["id"], "record_hash": head["record_hash"],
        "lease_id": credential["lease_id"], "label": label, "kind": "note", "value": value})
    assert response.status_code == 200
    return {key: response.json()[key] for key in ("draft_id", "record_hash", "lease_id")}, label, value


def correct(client, head, credential) -> tuple[dict[str, Any], str, str]:
    draft, label, value = stage(client, head, credential)
    response, _ = approved(client, "/vault/versions/commit", draft)
    assert response.status_code == 200
    return response.json(), label, value


def restore_args(head, source, credential) -> dict[str, str]:
    return {"entry_id": head["id"], "record_hash": head["record_hash"], "source_id": source["id"],
            "source_hash": source["record_hash"], "lease_id": credential["lease_id"]}


def reveal(client, row, credential) -> str:
    response, _ = approved(client, "/vault/reveal", {"entry_id": row["id"], "record_hash": row["record_hash"], "lease_id": credential["lease_id"]})
    assert response.status_code == 200
    return str(response.json()["value"])


@pytest.mark.parametrize("path", ROUTES)
def test_auth_and_matrix(client, path):
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(encoding="utf-8")
    assert "POST " + path in matrix
    client.headers.pop("Authorization")
    assert client.post(path, json={}).status_code == 401


def test_m7_store_reads_and_denied_preview_never_migrate(client, vault_env):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    raw_original = vault_env.store.rows()[0]
    versions = client.post("/vault/versions", json={"entry_id": original["id"]}).json()
    assert len(versions["versions"]) == 1 and versions["versions"][0]["sequence"] == 1
    assert "value" not in json.dumps(versions) and "label" not in json.dumps(versions)
    draft, _, _ = stage(client, original, credential)
    preview = client.post("/vault/versions/commit", json=draft).json()
    confirmation_broker.decide(preview["approval_id"], False)
    assert client.post("/vault/versions/commit", json=dict(draft, approval_id=preview["approval_id"])).status_code == 403
    with vault_env.store.connect() as connection:
        assert not VaultHistory.schema(connection)
        assert connection.execute("SELECT format FROM vault_meta").fetchone()[0] == 1
    assert vault_env.store.rows() == [raw_original]


def test_correction_restore_and_historical_reveal_preserve_original_ciphertext(client, vault_env):
    credential, _ = unlock(client)
    original, _, original_label, original_value = save(client)
    before = vault_env.store.rows()[0]
    corrected, label, value = correct(client, original, credential)
    assert corrected["sequence"] == 2 and corrected["root_id"] == original["id"]
    catalog = client.get("/vault/items").json()["items"]
    assert len(catalog) == 1 and catalog[0]["id"] == corrected["id"] and catalog[0]["label"] == label
    assert reveal(client, corrected, credential) == value
    assert reveal(client, original, credential) == original_value
    restored, used = approved(client, "/vault/versions/restore", restore_args(corrected, original, credential))
    assert restored.status_code == 200
    head = restored.json()
    assert head["sequence"] == 3 and head["restored_id"] == original["id"] and head["parent_id"] == corrected["id"]
    assert reveal(client, head, credential) == original_value
    assert client.get("/vault/items").json()["items"][0]["label"] == original_label
    versions = client.post("/vault/versions", json={"entry_id": head["id"]}).json()["versions"]
    assert [version["sequence"] for version in versions] == [3, 2, 1]
    assert versions[0]["current"] and not versions[1]["current"]
    assert vault_env.store.rows() == [before]
    assert client.post("/vault/versions/restore", json=used).status_code in (403, 409)
    with vault_env.store.connect() as connection:
        snapshots = connection.execute("SELECT preimage FROM version_changes ORDER BY created").fetchall()
        assert len(snapshots) == 2
        assert json.loads(snapshots[0][0])["value_cipher"] == before["value_cipher"].hex()
        assert json.loads(snapshots[0][0])["_store_format"] == 1
        assert json.loads(snapshots[1][0])["_store_format"] == 2
        assert connection.execute("SELECT format FROM vault_meta").fetchone()[0] == 2


def test_stale_approved_drafts_cannot_fork_or_replace_new_head(client, vault_env):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    first, _, _ = stage(client, original, credential)
    second, _, _ = stage(client, original, credential)
    pending = client.post("/vault/versions/commit", json=second).json()
    confirmation_broker.decide(pending["approval_id"], True)
    response, used = approved(client, "/vault/versions/commit", first)
    assert response.status_code == 200
    assert client.post("/vault/versions/commit", json=dict(second, approval_id=pending["approval_id"])).status_code == 409
    assert client.post("/vault/versions/commit", json=used).status_code in (403, 409)
    assert len(client.post("/vault/versions", json={"entry_id": original["id"]}).json()["versions"]) == 2


def test_cross_entry_restore_and_current_source_are_rejected(client):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    foreign, _, _, _ = save(client)
    corrected, _, _ = correct(client, original, credential)
    for source in (foreign, corrected):
        assert client.post("/vault/versions/restore", json=restore_args(corrected, source, credential)).status_code == 409


def test_create_and_correction_channels_cannot_be_confused(client):
    credential, _ = unlock(client)
    original, create_used, _, _ = save(client)
    correction, _, _ = stage(client, original, credential)
    assert client.post("/vault/commit", json=correction).status_code == 409
    assert client.post("/vault/versions/commit", json={key: create_used[key] for key in ("draft_id", "record_hash", "lease_id")}).status_code == 409


def test_approval_arguments_and_audit_snapshots_have_no_plaintext(client, vault_env, personal_db):
    credential, _ = unlock(client)
    original, _, original_label, original_value = save(client)
    draft, label, value = stage(client, original, credential)
    pending = client.post("/vault/versions/commit", json=draft).json()
    ticket = confirmation_broker.get_approval(pending["approval_id"])
    assert ticket
    encoded = json.dumps(ticket.model_dump(mode="json"))
    assert all(marker not in encoded for marker in (label, value, credential["capability"]))
    confirmation_broker.decide(ticket.id, True)
    assert client.post("/vault/versions/commit", json=dict(draft, approval_id=ticket.id)).status_code == 200
    with personal_db.get_connection() as connection:
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    for path in [*vault_env.store.path.parent.glob("*.db*"), *personal_db.db_path.parent.glob("*.db*")]:
        raw = path.read_bytes()
        assert all(marker.encode() not in raw for marker in (label, value, original_label, original_value))


@pytest.mark.parametrize("column,changed", [("root_id", "wrong"), ("parent_id", "wrong"), ("parent_hash", "wrong"),
    ("sequence", 3), ("action", "restore"), ("restored_id", "wrong"), ("restored_hash", "wrong"),
    ("created", "wrong"), ("title_cipher", b"damaged"), ("value_cipher", b"damaged")])
def test_tampering_fails_closed_without_historical_plaintext(client, vault_env, column, changed):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    corrected, _, _ = correct(client, original, credential)
    with vault_env.store.connect() as connection:
        connection.execute(f"UPDATE entry_versions SET {column}=? WHERE id=?", (changed, corrected["id"]))
    assert client.get("/vault/items").status_code == 403
    assert client.post("/vault/versions", json={"entry_id": original["id"]}).status_code == 409


@pytest.mark.parametrize("mutation", ["DELETE FROM entry_versions", "DELETE FROM version_changes", "UPDATE version_changes SET preimage='damaged'"])
def test_missing_history_or_snapshot_does_not_silently_roll_back(client, vault_env, mutation):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    correct(client, original, credential)
    with vault_env.store.connect() as connection:
        connection.execute(mutation)
    assert client.get("/vault/items").status_code == 403


def test_no_history_value_decryption_during_restore_preview(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    corrected, _, _ = correct(client, original, credential)
    actual = vault_env.store.decrypt
    parts = []

    def tracked(identity, key, row, part):
        parts.append(part)
        return actual(identity, key, row, part)

    monkeypatch.setattr(vault_env.store, "decrypt", tracked)
    preview = client.post("/vault/versions/restore", json=restore_args(corrected, original, credential))
    assert preview.status_code == 200 and preview.json()["requires_confirmation"]
    assert "value" not in parts


def test_restore_approval_does_not_transfer_to_changed_head(client):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    corrected, _, _ = correct(client, original, credential)
    arguments = restore_args(corrected, original, credential)
    pending = client.post("/vault/versions/restore", json=arguments).json()
    confirmation_broker.decide(pending["approval_id"], True)
    correct(client, corrected, credential)
    assert client.post("/vault/versions/restore", json=dict(arguments, approval_id=pending["approval_id"])).status_code == 409


def test_turbo_and_wrong_capability_cannot_bypass_approval(client, monkeypatch):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    draft, _, _ = stage(client, original, credential)
    monkeypatch.setattr(get_settings().security, "autonomy_level", "Turbo")
    pending = client.post("/vault/versions/commit", json=draft).json()
    assert pending["requires_confirmation"]
    assert client.post("/vault/versions/commit", json=dict(draft, approval_id=pending["approval_id"])).status_code == 403
    client.headers["X-Jarvis-Vault"] = "wrong"
    assert client.post("/vault/versions", json={"entry_id": original["id"]}).status_code == 409


@pytest.mark.parametrize("expired", [False, True])
def test_expiry_and_stop_revoke_correction_drafts(client, vault_env, expired):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    draft, _, _ = stage(client, original, credential)
    if expired:
        vault_env.lease["deadline"] = time.monotonic() - 1
    else:
        kill_switch.halt()
    assert client.post("/vault/versions/commit", json=draft).status_code == 409
    assert not vault_env.drafts


def test_audit_failure_blocks_correction_before_schema_write(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    draft, _, _ = stage(client, original, credential)
    pending = client.post("/vault/versions/commit", json=draft).json()
    confirmation_broker.decide(pending["approval_id"], True)
    monkeypatch.setattr(audit_manager, "log_audit", AsyncMock(side_effect=OSError("unavailable")))
    assert client.post("/vault/versions/commit", json=dict(draft, approval_id=pending["approval_id"])).status_code == 409
    with vault_env.store.connect() as connection:
        assert not VaultHistory.schema(connection)


def test_version_capacity_rejects_without_overwriting_history(client):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    head = original
    for _ in range(19):
        head, _, _ = correct(client, head, credential)
        # Committed encrypted drafts count against the M7 per-lease RAM bound.
        # Re-unlock periodically, retaining persistent history but no old draft capabilities.
        if head["sequence"] in (9, 17):
            assert client.post("/vault/lock", json={}).status_code == 200
            credential, _ = unlock(client)
    response = client.post("/vault/versions/stage", json={"entry_id": head["id"], "record_hash": head["record_hash"], "lease_id": credential["lease_id"], "label": "Extra", "kind": "note", "value": "Extra"})
    assert response.status_code == 409
    assert len(client.post("/vault/versions", json={"entry_id": head["id"]}).json()["versions"]) == 20


def test_duplicate_durable_receipt_verifies_written_version(client, vault_env):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    draft, _, _ = stage(client, original, credential)
    result, _ = approved(client, "/vault/versions/commit", draft)
    row = vault_env.drafts[draft["draft_id"]]["row"]
    lease = vault_env.lease
    assert VaultHistory(vault_env.store).commit(draft["draft_id"], row, lease["identity"], lease["key"]) == result.json()


def test_invalid_private_correction_is_never_echoed(client):
    unlock(client)
    response = client.post("/vault/versions/stage", json={"entry_id": "x", "record_hash": "x", "lease_id": "x", "label": {"private": "never echo this"}, "kind": "note", "value": "never echo this"})
    assert response.status_code == 400 and "never echo this" not in response.text


def test_failed_verification_rolls_back_schema_append_snapshot_and_format(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    original_rows = vault_env.store.rows()
    draft, _, _ = stage(client, original, credential)
    history = VaultHistory(vault_env.store)
    actual = history.chain
    calls = 0

    def fail_after_write(*args):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise VaultError("Injected final verification failure")
        return actual(*args)

    monkeypatch.setattr(history, "chain", fail_after_write)
    row = vault_env.drafts[draft["draft_id"]]["row"]
    lease = vault_env.lease
    with pytest.raises(VaultError, match="verification"):
        history.commit(draft["draft_id"], row, lease["identity"], lease["key"])
    with vault_env.store.connect() as connection:
        assert connection.execute("SELECT format FROM vault_meta").fetchone()[0] == 1
        assert not VaultHistory.schema(connection)
    assert vault_env.store.rows() == original_rows


def test_stop_during_final_verification_rolls_back_before_commit(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    draft, _, _ = stage(client, original, credential)
    pending = client.post("/vault/versions/commit", json=draft).json()
    confirmation_broker.decide(pending["approval_id"], True)
    actual = VaultHistory.chain

    def stop_when_appended(self, *args):
        chain = actual(self, *args)
        if len(chain) == 2:
            kill_switch.halt()
        return chain

    monkeypatch.setattr(VaultHistory, "chain", stop_when_appended)
    result = client.post("/vault/versions/commit", json=dict(draft, approval_id=pending["approval_id"]))
    assert result.status_code == 409
    with vault_env.store.connect() as connection:
        assert not VaultHistory.schema(connection)
        assert connection.execute("SELECT format FROM vault_meta").fetchone()[0] == 1
    assert len(vault_env.store.rows()) == 1 and vault_env.lease is None
