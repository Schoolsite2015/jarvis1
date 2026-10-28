"""Real DPAPI/SQLite and authenticated HTTP with disposable, noncredential values."""

import json
import time
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.core.config import get_settings
from backend.security import private_mode
from backend.security.confirmation import confirmation_broker
from backend.security.kill_switch import kill_switch
from backend.storage.audit import audit_manager
from backend.tests.test_personal_center import client as client
from backend.tests.test_personal_center import personal_db as personal_db
from backend.tests.test_vault import approved, save, unlock
from backend.tests.test_vault import vault_env as vault_env
from backend.tests.test_vault_history import correct
from backend.tests.test_vault_lifecycle import apply, arguments, item
from backend.vault.crypto import VaultError
from backend.vault.handoff import DESTINATION, VaultHandoff
from backend.vault.service import VaultService
from backend.vault.store import VaultStore


def mapping(client) -> dict[str, Any]:
    head = item(client)
    return {"slot": head["kind"], "entry_id": head["id"], "record_hash": head["record_hash"], "lifecycle_hash": head["lifecycle"]["state_hash"]}


def prepare(client, credential, mappings=None) -> dict[str, Any]:
    response = client.post("/vault/handoff/prepare", json={"lease_id": credential["lease_id"], "mappings": json.dumps(mappings if mappings is not None else [mapping(client)])})
    assert response.status_code == 200, response.text
    return dict(response.json())


@pytest.mark.parametrize("path", ["/vault/handoff/prepare", "/vault/handoff/deliver"])
def test_auth_matrix_and_private_error_headers(client, path):
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(encoding="utf-8")
    assert "POST " + path in matrix
    client.headers.pop("Authorization")
    assert client.post(path, json={}).status_code == 401


def test_preview_denial_does_not_decrypt_values_or_create_receipts(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    _, _, label, value = save(client)
    decrypt = vault_env.store.decrypt

    def metadata_only(identity, key, row, part):
        assert part != "value"
        return decrypt(identity, key, row, part)

    monkeypatch.setattr(vault_env.store, "decrypt", metadata_only)
    plan = prepare(client, credential)
    response = client.post("/vault/handoff/deliver", json=plan)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    ticket = response.json()
    assert ticket["preview"]["destination"] == DESTINATION
    assert label not in response.text and value not in response.text
    confirmation_broker.decide(ticket["approval_id"], False)
    assert client.post("/vault/handoff/deliver", json=dict(plan, approval_id=ticket["approval_id"])).status_code == 403
    with vault_env.store.connect() as connection:
        assert not connection.execute("SELECT 1 FROM sqlite_master WHERE name='private_handoffs'").fetchone()


def test_real_snapshot_precedes_decryption_exact_delivery_no_plaintext_or_replay(client, vault_env, personal_db, monkeypatch):
    credential, _ = unlock(client)
    _, _, label, value = save(client)
    plan = prepare(client, credential)
    before = vault_env.store.path.read_bytes()
    decrypt = vault_env.store.decrypt

    def checked(identity, key, row, part):
        if part == "value":
            with vault_env.store.connect() as connection:
                receipt = dict(connection.execute("SELECT * FROM private_handoffs").fetchone())
            aad = json.dumps(["jarvis-private-handoff-1", identity, receipt["operation_id"], receipt["plan_id"], receipt["created"]]).encode()
            snapshot = json.loads(AESGCM(bytes(key)).decrypt(receipt["nonce"], receipt["cipher"], aad))
            assert snapshot["plan"]["snapshot"] == {"note": ""}
            assert snapshot["plan_hash"] == plan["plan_hash"] and snapshot["status"] == "claimed_before_delivery"
        return decrypt(identity, key, row, part)

    monkeypatch.setattr(vault_env.store, "decrypt", checked)
    result, used = approved(client, "/vault/handoff/deliver", plan)
    assert result.json()["fields"] == [{"slot": "note", "value": value}]
    assert result.json()["status"] == "released_to_hud" and result.headers["Cache-Control"] == "no-store"
    assert client.post("/vault/handoff/deliver", json=used).status_code == 409
    assert client.post("/vault/handoff/deliver", json=plan).status_code == 409
    assert vault_env.store.path.read_bytes() != before
    for path in (vault_env.store.path, Path(personal_db.db_path)):
        assert label.encode() not in path.read_bytes() and value.encode() not in path.read_bytes()
    assert private_mode.protected()  # Delivery never releases the existing display latch.


@pytest.mark.parametrize("change", ["plan_id", "plan_hash", "lease_id"])
def test_tampered_plan_cannot_consume_exact_approval(client, change):
    credential, _ = unlock(client)
    save(client)
    plan = prepare(client, credential)
    preview = client.post("/vault/handoff/deliver", json=plan).json()
    confirmation_broker.decide(preview["approval_id"], True)
    changed = dict(plan, approval_id=preview["approval_id"])
    changed[change] = "changed"
    assert client.post("/vault/handoff/deliver", json=changed).status_code == 409
    assert client.post("/vault/handoff/deliver", json=dict(plan, approval_id=preview["approval_id"])).status_code == 200


@pytest.mark.parametrize("bad", [None, {}, [], [1], [{"slot": "password"}], [{"slot": "note", "entry_id": "x", "record_hash": "y", "lifecycle_hash": "z", "url": "http://external.invalid"}]])
def test_invalid_selections_never_echo_inputs(client, bad):
    credential, _ = unlock(client)
    result = client.post("/vault/handoff/prepare", json={"lease_id": credential["lease_id"], "mappings": json.dumps(bad)})
    assert result.status_code == 409 and "external.invalid" not in result.text


@pytest.mark.parametrize("change", ["duplicate", "wrong_kind", "old_version", "archive", "archive_cycle", "correction"])
def test_mapping_source_and_lifecycle_must_stay_current(client, change):
    credential, _ = unlock(client)
    original, _, _, _ = save(client)
    selected = mapping(client)
    plan = prepare(client, credential)
    if change == "duplicate":
        payload = [selected, selected]
    elif change == "wrong_kind":
        payload = [dict(selected, slot="contact")]
    else:
        if change in {"old_version", "correction"}:
            correct(client, original, credential)
        else:
            apply(client, arguments(item(client), credential))
            if change == "archive_cycle":
                apply(client, arguments(item(client, True), credential, "restore"))
        payload = [selected]
    response = client.post("/vault/handoff/prepare", json={"lease_id": credential["lease_id"], "mappings": json.dumps(payload)})
    assert response.status_code == 409
    if change not in {"duplicate", "wrong_kind"}:
        assert client.post("/vault/handoff/deliver", json=plan).status_code == 409


def test_credential_entry_is_never_eligible_even_in_plain_text_slot(client):
    credential, _ = unlock(client)
    draft = client.post("/vault/stage", json={"label": "Disposable credential-kind test", "kind": "credential", "value": "Disposable marker"}).json()
    approved(client, "/vault/commit", {key: draft[key] for key in ("draft_id", "record_hash", "lease_id")})
    selected = dict(mapping(client), slot="note")
    response = client.post("/vault/handoff/prepare", json={"lease_id": credential["lease_id"], "mappings": json.dumps([selected])})
    assert response.status_code == 409


def test_turbo_trust_and_audit_failure_cannot_bypass_delivery(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    save(client)
    plan = prepare(client, credential)
    monkeypatch.setattr(get_settings().security, "autonomy_level", "Turbo")
    monkeypatch.setattr(confirmation_broker, "check_scoped_trust", lambda *a: True)
    pending = client.post("/vault/handoff/deliver", json=plan).json()
    ticket = confirmation_broker.get_approval(pending["approval_id"])
    assert ticket and ticket.tier.value == "T2"
    assert client.post("/vault/handoff/deliver", json=dict(plan, approval_id=ticket.id)).status_code == 403
    confirmation_broker.decide(ticket.id, True)
    monkeypatch.setattr(audit_manager, "log_audit", AsyncMock(side_effect=OSError("Unavailable")))
    assert client.post("/vault/handoff/deliver", json=dict(plan, approval_id=ticket.id)).status_code == 409
    assert not vault_env.handoffs[plan["plan_id"]]["used"]


@pytest.mark.parametrize("change", ["client", "capability", "expire", "kill", "lock"])
def test_lease_stop_and_display_guard(client, vault_env, change):
    credential, _ = unlock(client)
    save(client)
    plan = prepare(client, credential)
    if change == "client":
        client.headers["X-Jarvis-Vault-Client"] = "a" * 32
    elif change == "capability":
        client.headers["X-Jarvis-Vault"] = "wrong"
    elif change == "expire":
        vault_env.lease["deadline"] = time.monotonic() - 1
    elif change == "kill":
        kill_switch.halt()
    else:
        assert client.post("/vault/lock", json={}).status_code == 200
    try:
        assert client.post("/vault/handoff/deliver", json=plan).status_code == 409
        if change != "lock":
            assert private_mode.protected()
    finally:
        kill_switch.reset()


def test_failed_plaintext_delivery_still_has_claim_and_never_replays(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    save(client)
    plan = prepare(client, credential)
    decrypt = vault_env.store.decrypt

    def fail(identity, key, row, part):
        if part == "value":
            raise VaultError("Unavailable")
        return decrypt(identity, key, row, part)

    monkeypatch.setattr(vault_env.store, "decrypt", fail)
    result, used = approved(client, "/vault/handoff/deliver", plan)
    assert result.status_code == 409
    assert vault_env.handoffs[plan["plan_id"]]["used"]
    with vault_env.store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM private_handoffs").fetchone()[0] == 1
    assert client.post("/vault/handoff/deliver", json=used).status_code == 409


def test_plan_capacity_and_restart_do_not_resume_delivery(client, vault_env):
    credential, _ = unlock(client)
    save(client)
    plans = [prepare(client, credential) for _ in range(10)]
    assert client.post("/vault/handoff/prepare", json={"lease_id": credential["lease_id"], "mappings": json.dumps([mapping(client)])}).status_code == 409
    approved(client, "/vault/handoff/deliver", plans[0])
    vault_env.revoke()
    restarted = VaultService(VaultStore(vault_env.store.path))
    restarted.status()
    assert restarted.handoffs == {} and private_mode.protected()
    with restarted.store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM private_handoffs").fetchone()[0] == 1
    assert VaultHandoff(restarted).service.handoffs == {}


def test_three_fields_exact_selection_and_no_source_mutation(client, vault_env):
    credential, _ = unlock(client)
    values = {"identity": "Disposable identity marker", "contact": "Disposable contact marker", "note": "Disposable note marker"}
    for kind, value in values.items():
        draft = client.post("/vault/stage", json={"label": "Disposable " + kind, "kind": kind, "value": value}).json()
        approved(client, "/vault/commit", {key: draft[key] for key in ("draft_id", "record_hash", "lease_id")})
    catalog = client.get("/vault/items").json()["items"]
    with vault_env.store.connect() as connection:
        originals = [tuple(row) for row in connection.execute("SELECT * FROM entries")]
        master = tuple(connection.execute("SELECT * FROM vault_meta").fetchone())
    plan = prepare(client, credential, [{"slot": row["kind"], "entry_id": row["id"], "record_hash": row["record_hash"], "lifecycle_hash": row["lifecycle"]["state_hash"]} for row in catalog])
    result, _ = approved(client, "/vault/handoff/deliver", plan)
    assert {field["slot"]: field["value"] for field in result.json()["fields"]} == values
    with vault_env.store.connect() as connection:
        assert originals == [tuple(row) for row in connection.execute("SELECT * FROM entries")]
        assert master == tuple(connection.execute("SELECT * FROM vault_meta").fetchone())


@pytest.mark.parametrize("value", ["x" * 251, "Disposable\nmultiline", "Disposable\tcontrol"])
def test_unsupported_values_fail_without_echo_and_consume_delivery(client, value):
    credential, _ = unlock(client)
    draft = client.post("/vault/stage", json={"label": "Disposable oversized fixture", "kind": "note", "value": value}).json()
    approved(client, "/vault/commit", {key: draft[key] for key in ("draft_id", "record_hash", "lease_id")})
    plan = prepare(client, credential)
    response, _ = approved(client, "/vault/handoff/deliver", plan)
    assert response.status_code == 409 and value not in response.text
    assert client.post("/vault/handoff/deliver", json=plan).status_code == 409


def test_snapshot_rollback_on_stop_before_commit(client, vault_env, monkeypatch):
    credential, _ = unlock(client)
    save(client)
    plan = prepare(client, credential)
    pending = client.post("/vault/handoff/deliver", json=plan).json()
    confirmation_broker.decide(pending["approval_id"], True)
    active = vault_env.active
    count = 0

    def stop_before_commit(*args):
        nonlocal count
        count += 1
        if count == 3:  # Preview check, execute check, then final transaction check.
            raise VaultError("Stopped")
        return active(*args)

    monkeypatch.setattr(vault_env, "active", stop_before_commit)
    assert client.post("/vault/handoff/deliver", json=dict(plan, approval_id=pending["approval_id"])).status_code == 409
    assert not vault_env.handoffs[plan["plan_id"]]["used"]
    with vault_env.store.connect() as connection:
        assert not connection.execute("SELECT 1 FROM sqlite_master WHERE name='private_handoffs'").fetchone()
