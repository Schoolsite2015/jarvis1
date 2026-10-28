"""Real DPAPI/SQLite lifecycle tests using disposable noncredential entries."""

import json
import time
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest

from backend.core.config import get_settings
from backend.scheduler.time_utils import now_in_tz
from backend.security.confirmation import confirmation_broker
from backend.security.kill_switch import kill_switch
from backend.storage.audit import audit_manager
from backend.tests.test_personal_center import client as client
from backend.tests.test_personal_center import personal_db as personal_db
from backend.tests.test_vault import approved, save, unlock
from backend.tests.test_vault import vault_env as vault_env
from backend.tests.test_vault_history import correct, restore_args, stage
from backend.vault.crypto import VaultError
from backend.vault.lifecycle import VaultLifecycle


def item(client, archived=False) -> dict[str, Any]:
    response = client.get("/vault/archived" if archived else "/vault/items")
    assert response.status_code == 200
    return dict(response.json()["items"][0])


def arguments(head, credential, action="archive", review_on="") -> dict[str, str]:
    result = {"entry_id": head["id"], "record_hash": head["record_hash"], "state_hash": head["lifecycle"]["state_hash"],
              "lease_id": credential["lease_id"], "action": action}
    if action != "restore":
        result["review_on"] = review_on
    return result


def apply(client, body) -> dict[str, Any]:
    response, _ = approved(client, "/vault/lifecycle", body)
    assert response.status_code == 200
    return dict(response.json())


@pytest.mark.parametrize("method,path", [("GET", "/vault/archived"), ("POST", "/vault/lifecycle")])
def test_auth_and_matrix(client, method, path):
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(encoding="utf-8")
    assert method + " " + path in matrix
    client.headers.pop("Authorization")
    assert client.request(method, path, json={} if method == "POST" else None).status_code == 401


def test_reads_and_denied_archive_preview_preserve_legacy_store(client, vault_env):
    credential, _ = unlock(client)
    save(client)
    assert not client.get("/vault/archived").json()["items"]
    head = item(client)
    assert not head["lifecycle"]["archived"] and head["lifecycle"]["count"] == 0
    request = arguments(head, credential)
    preview = client.post("/vault/lifecycle", json=request).json()
    ticket = confirmation_broker.get_approval(preview["approval_id"])
    assert ticket and ticket.tier.value == "T4"
    assert preview["preview"]["upgrades_format"] and preview["preview"]["versions_retained"] == 1
    confirmation_broker.decide(ticket.id, False)
    assert client.post("/vault/lifecycle", json=dict(request, approval_id=ticket.id)).status_code == 403
    with vault_env.store.connect() as connection:
        assert connection.execute("SELECT format FROM vault_meta").fetchone()[0] == 1
        assert not VaultLifecycle.schema(connection)


@pytest.mark.parametrize("with_history", [False, True])
def test_archive_restore_preserves_ciphertext_history_and_key(client, vault_env, with_history):
    credential, _ = unlock(client)
    original, _, label, value = save(client)
    if with_history:
        correct(client, original, credential)
    head = item(client)
    with vault_env.store.connect() as connection:
        roots = [tuple(row) for row in connection.execute("SELECT * FROM entries")]
        master = dict(connection.execute("SELECT * FROM vault_meta").fetchone())
        receipts = [tuple(row) for row in connection.execute("SELECT * FROM version_changes")] if with_history else []
    archived = apply(client, arguments(head, credential))
    assert archived["archived"] and archived["count"] == 1
    assert not client.get("/vault/items").json()["items"]
    row = item(client, True)
    assert row["id"] == head["id"] and "value" not in row
    restored = apply(client, arguments(row, credential, "restore"))
    assert not restored["archived"] and restored["count"] == 2
    assert item(client)["id"] == head["id"]
    with vault_env.store.connect() as connection:
        assert [tuple(row) for row in connection.execute("SELECT * FROM entries")] == roots
        after = dict(connection.execute("SELECT * FROM vault_meta").fetchone())
        assert after["format"] == 3 and {key: val for key, val in after.items() if key != "format"} == {key: val for key, val in master.items() if key != "format"}
        assert [tuple(row) for row in connection.execute("SELECT * FROM version_changes")] == receipts
        if with_history:
            assert [tuple(row) for row in connection.execute("SELECT * FROM version_changes_m8_snapshot")] == receipts
    # Format-3 stores still support new encrypted corrections and history restoration.
    revised, _, _ = correct(client, head, credential)
    restored_version, _ = approved(client, "/vault/versions/restore", restore_args(revised, original, credential))
    assert restored_version.status_code == 200
    result, _ = approved(client, "/vault/reveal", {"entry_id": restored_version.json()["id"], "record_hash": restored_version.json()["record_hash"], "lease_id": credential["lease_id"]})
    assert result.json()["value"] == value


def test_archiving_blocks_every_value_history_and_correction_entry_point(client):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    corrected, _, _ = correct(client, original, credential)
    old_draft, _, _ = stage(client, corrected, credential)
    apply(client, arguments(item(client), credential))
    for selected in (original, corrected):
        assert client.post("/vault/reveal", json={"entry_id": selected["id"], "record_hash": selected["record_hash"], "lease_id": credential["lease_id"]}).status_code == 409
        assert client.post("/vault/versions", json={"entry_id": selected["id"]}).status_code == 409
    assert client.post("/vault/versions/stage", json={"entry_id": corrected["id"], "record_hash": corrected["record_hash"], "lease_id": credential["lease_id"], "label": "Attempt", "kind": "note", "value": "Attempt"}).status_code == 409
    assert client.post("/vault/versions/commit", json=old_draft).status_code == 409
    assert client.post("/vault/versions/restore", json=restore_args(corrected, original, credential)).status_code == 409


def test_archive_cycle_invalidates_prior_reveal_and_restore_approvals(client):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    corrected, _, _ = correct(client, original, credential)
    reveal = {"entry_id": corrected["id"], "record_hash": corrected["record_hash"], "lease_id": credential["lease_id"]}
    restore = restore_args(corrected, original, credential)
    pending_reveal = client.post("/vault/reveal", json=reveal).json()
    pending_restore = client.post("/vault/versions/restore", json=restore).json()
    confirmation_broker.decide(pending_reveal["approval_id"], True)
    confirmation_broker.decide(pending_restore["approval_id"], True)
    apply(client, arguments(item(client), credential))
    apply(client, arguments(item(client, True), credential, "restore"))
    assert client.post("/vault/reveal", json=dict(reveal, approval_id=pending_reveal["approval_id"])).status_code == 403
    assert client.post("/vault/versions/restore", json=dict(restore, approval_id=pending_restore["approval_id"])).status_code == 403


def test_archive_invalidates_all_target_drafts_without_discarding_other_entries(client, vault_env):
    credential, _ = unlock(client)
    original, creation, _, _ = save(client)
    foreign, foreign_creation, _, _ = save(client)
    correction, _, _ = stage(client, original, credential)
    apply(client, arguments(next(row for row in client.get("/vault/items").json()["items"] if row["id"] == original["id"]), credential))
    assert creation["draft_id"] not in vault_env.drafts and correction["draft_id"] not in vault_env.drafts
    assert foreign_creation["draft_id"] in vault_env.drafts
    assert client.get("/vault/items").json()["items"][0]["id"] == foreign["id"]


@pytest.mark.parametrize("action,tier", [("archive", "T4"), ("restore", "T2"), ("review", "T2")])
def test_exact_tiers_never_bypassed_by_turbo_or_trust(client, monkeypatch, action, tier):
    credential, _ = unlock(client)
    save(client)
    if action == "restore":
        apply(client, arguments(item(client), credential))
    monkeypatch.setattr(get_settings().security, "autonomy_level", "Turbo")
    monkeypatch.setattr(confirmation_broker, "check_scoped_trust", lambda *a: True)
    args = arguments(item(client, action == "restore"), credential, action, now_in_tz().date().isoformat())
    preview = client.post("/vault/lifecycle", json=args).json()
    ticket = confirmation_broker.get_approval(preview["approval_id"])
    assert ticket and ticket.tier.value == tier
    assert client.post("/vault/lifecycle", json=dict(args, approval_id=ticket.id)).status_code == 403


def test_stale_head_and_lifecycle_state_do_not_retarget_archive(client):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    body = arguments(item(client), credential)
    preview = client.post("/vault/lifecycle", json=body).json()
    confirmation_broker.decide(preview["approval_id"], True)
    corrected, _, _ = correct(client, original, credential)
    assert client.post("/vault/lifecycle", json=dict(body, approval_id=preview["approval_id"])).status_code == 409
    fresh = arguments(item(client), credential)
    pending = client.post("/vault/lifecycle", json=fresh).json()
    confirmation_broker.decide(pending["approval_id"], True)
    apply(client, arguments(item(client), credential, "review", now_in_tz().date().isoformat()))
    assert client.post("/vault/lifecycle", json=dict(fresh, approval_id=pending["approval_id"])).status_code == 409


def test_exact_review_date_binding_and_due_flag_never_delete_data(client, vault_env):
    credential, _ = unlock(client)
    save(client)
    today = now_in_tz().date()
    body = arguments(item(client), credential, "review", today.isoformat())
    pending = client.post("/vault/lifecycle", json=body).json()
    confirmation_broker.decide(pending["approval_id"], True)
    assert client.post("/vault/lifecycle", json=dict(body, review_on=(today + timedelta(days=1)).isoformat(), approval_id=pending["approval_id"])).status_code == 403
    result = client.post("/vault/lifecycle", json=dict(body, approval_id=pending["approval_id"]))
    assert result.status_code == 200 and result.json()["review_due"]
    assert not result.json()["archived"] and len(vault_env.store.rows()) == 1
    cleared = apply(client, arguments(item(client), credential, "review", ""))
    assert not cleared["review_due"] and cleared["review_on"] == ""
    assert len(vault_env.store.rows()) == 1


def test_archived_review_dates_are_editable_without_value_access(client):
    credential, _ = unlock(client)
    save(client)
    apply(client, arguments(item(client), credential))
    day = now_in_tz().date().isoformat()
    result = apply(client, arguments(item(client, True), credential, "review", day))
    assert result["archived"] and result["review_on"] == day
    restored = apply(client, arguments(item(client, True), credential, "restore"))
    assert restored["review_on"] == day


@pytest.mark.parametrize("column,value", [("cipher", b"tampered"), ("nonce", b"tampered"), ("parent_hash", "tampered"),
    ("sequence", 2), ("root_id", "tampered"), ("operation_id", "tampered"), ("created", "tampered")])
def test_archive_event_tampering_never_reactivates_an_entry(client, vault_env, column, value):
    credential, _ = unlock(client)
    save(client)
    apply(client, arguments(item(client), credential))
    with vault_env.store.connect() as connection:
        connection.execute(f"UPDATE vault_lifecycle SET {column}=?", (value,))
    assert client.get("/vault/items").status_code == 403
    assert client.get("/vault/archived").status_code == 409


@pytest.mark.parametrize("mutation", ["DELETE FROM vault_lifecycle", "DELETE FROM vault_lifecycle_receipts", "UPDATE vault_lifecycle_receipts SET preimage='damaged'"])
def test_missing_archive_record_or_snapshot_fails_closed(client, vault_env, mutation):
    credential, _ = unlock(client)
    save(client)
    apply(client, arguments(item(client), credential))
    with vault_env.store.connect() as connection:
        connection.execute(mutation)
    assert client.get("/vault/items").status_code == 403


def test_failed_migration_verification_rolls_back_rename_and_event(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    correct(client, original, credential)
    before = item(client)
    with vault_env.store.connect() as connection:
        schema = connection.execute("SELECT sql FROM sqlite_master WHERE name='version_changes'").fetchone()[0]
        receipts = [tuple(row) for row in connection.execute("SELECT * FROM version_changes")]
    body = arguments(before, credential)
    pending = client.post("/vault/lifecycle", json=body).json()
    confirmation_broker.decide(pending["approval_id"], True)
    actual = VaultLifecycle.state

    def fail_after_write(self, *args):
        state = actual(self, *args)
        if state["count"]:
            raise VaultError("Injected final readback failure")
        return state

    monkeypatch.setattr(VaultLifecycle, "state", fail_after_write)
    assert client.post("/vault/lifecycle", json=dict(body, approval_id=pending["approval_id"])).status_code == 409
    with vault_env.store.connect() as connection:
        assert connection.execute("SELECT format FROM vault_meta").fetchone()[0] == 2
        assert connection.execute("SELECT sql FROM sqlite_master WHERE name='version_changes'").fetchone()[0] == schema
        assert [tuple(row) for row in connection.execute("SELECT * FROM version_changes")] == receipts
        assert not connection.execute("SELECT name FROM sqlite_master WHERE name IN ('vault_lifecycle','version_changes_m8_snapshot')").fetchall()


def test_stop_during_archive_readback_rolls_back_before_commit(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    save(client)
    body = arguments(item(client), credential)
    pending = client.post("/vault/lifecycle", json=body).json()
    confirmation_broker.decide(pending["approval_id"], True)
    actual = VaultLifecycle.state

    def stop_after_write(self, *args):
        state = actual(self, *args)
        if state["count"]:
            kill_switch.halt()
        return state

    monkeypatch.setattr(VaultLifecycle, "state", stop_after_write)
    assert client.post("/vault/lifecycle", json=dict(body, approval_id=pending["approval_id"])).status_code == 409
    with vault_env.store.connect() as connection:
        assert connection.execute("SELECT format FROM vault_meta").fetchone()[0] == 1
        assert not VaultLifecycle.schema(connection)
    assert vault_env.lease is None


def test_last_lifecycle_slot_is_reserved_for_restoration(client):
    credential, _ = unlock(client)
    save(client)
    today = now_in_tz().date()
    for number in range(48):
        apply(client, arguments(item(client), credential, "review", (today + timedelta(days=number + 1)).isoformat()))
    archive = apply(client, arguments(item(client), credential))
    assert archive["count"] == 49 and archive["archived"]
    assert client.post("/vault/lifecycle", json=arguments(item(client, True), credential, "review", today.isoformat())).status_code == 409
    restored = apply(client, arguments(item(client, True), credential, "restore"))
    assert restored["count"] == 50 and not restored["archived"]
    assert client.post("/vault/lifecycle", json=arguments(item(client), credential)).status_code == 409


def test_no_private_content_in_event_rows_receipts_or_approvals(client, vault_env, personal_db):
    credential, _ = unlock(client)
    _, _, label, value = save(client)
    body = arguments(item(client), credential)
    pending = client.post("/vault/lifecycle", json=body).json()
    ticket = confirmation_broker.get_approval(pending["approval_id"])
    assert ticket
    assert all(marker not in json.dumps(ticket.model_dump(mode="json")) for marker in (label, value, credential["capability"]))
    confirmation_broker.decide(ticket.id, True)
    assert client.post("/vault/lifecycle", json=dict(body, approval_id=ticket.id)).status_code == 200
    with personal_db.get_connection() as connection:
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    for path in [*vault_env.store.path.parent.glob("*.db*"), *personal_db.db_path.parent.glob("*.db*")]:
        raw = path.read_bytes()
        assert label.encode() not in raw and value.encode() not in raw


@pytest.mark.parametrize("expired", [False, True])
def test_wrong_capability_and_expiry_or_stop_block_lifecycle(client, vault_env, expired):
    credential, _ = unlock(client)
    save(client)
    args = arguments(item(client), credential)
    capability = client.headers["X-Jarvis-Vault"]
    client.headers["X-Jarvis-Vault"] = "wrong"
    assert client.get("/vault/archived").status_code == 409
    assert client.post("/vault/lifecycle", json=args).status_code == 409
    client.headers["X-Jarvis-Vault"] = capability
    if expired:
        vault_env.lease["deadline"] = time.monotonic() - 1
    else:
        kill_switch.halt()
    assert client.post("/vault/lifecycle", json=args).status_code == 409


def test_audit_failure_blocks_archive_before_any_migration(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    save(client)
    args = arguments(item(client), credential)
    pending = client.post("/vault/lifecycle", json=args).json()
    confirmation_broker.decide(pending["approval_id"], True)
    monkeypatch.setattr(audit_manager, "log_audit", AsyncMock(side_effect=OSError("unavailable")))
    assert client.post("/vault/lifecycle", json=dict(args, approval_id=pending["approval_id"])).status_code == 409
    with vault_env.store.connect() as connection:
        assert not VaultLifecycle.schema(connection)


@pytest.mark.parametrize("date_text", ["not-a-date", "2026-02-30", "2026-1-01"])
def test_invalid_review_dates_are_not_echoed(client, date_text):
    credential, _ = unlock(client)
    save(client)
    result = client.post("/vault/lifecycle", json=arguments(item(client), credential, "review", date_text))
    assert result.status_code == 409 and date_text not in result.text


def test_late_loss_of_both_lifecycle_tables_revokes_unlocked_access(client, vault_env):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    apply(client, arguments(item(client), credential))
    with vault_env.store.connect() as connection:
        connection.execute("DROP TABLE vault_lifecycle")
        connection.execute("DROP TABLE vault_lifecycle_receipts")
    response = client.post("/vault/reveal", json={"entry_id": original["id"], "record_hash": original["record_hash"], "lease_id": credential["lease_id"]})
    assert response.status_code == 409 and vault_env.lease is None
    assert "value" not in response.json()


def test_m8_receipt_constraint_migrates_and_accepts_format3_corrections(client, vault_env):
    from backend.vault.history import VERSION_RECEIPT_SCHEMA

    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    corrected, _, _ = correct(client, original, credential)
    # Recreate the released M8 CHECK constraint in this disposable compatibility fixture.
    with vault_env.store.connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("ALTER TABLE version_changes RENAME TO fixture_receipts")
        connection.execute(VERSION_RECEIPT_SCHEMA.replace("IN (1,2,3)", "IN (1,2)"))
        connection.execute("INSERT INTO version_changes SELECT * FROM fixture_receipts")
        connection.execute("DROP TABLE fixture_receipts")
    apply(client, arguments(item(client), credential))
    apply(client, arguments(item(client, True), credential, "restore"))
    newest, _, _ = correct(client, corrected, credential)
    assert newest["sequence"] == 3
    with vault_env.store.connect() as connection:
        assert connection.execute("SELECT pre_format FROM version_changes ORDER BY created DESC LIMIT 1").fetchone()[0] == 3
        assert "IN (1,2)" in connection.execute("SELECT sql FROM sqlite_master WHERE name='version_changes_m8_snapshot'").fetchone()[0]
