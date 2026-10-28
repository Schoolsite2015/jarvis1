"""Authenticated, append-only archive and manual-review events; no deletion scheduler."""

import json
import secrets
import sqlite3
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.scheduler.time_utils import now_in_tz
from backend.vault.crypto import VaultError
from backend.vault.store import VaultStore, fingerprint

MAX_EVENTS = 50


def review_date(value: str) -> str:
    try:
        if value and (len(value) != 10 or date.fromisoformat(value).isoformat() != value):
            raise ValueError
        return value
    except ValueError as exc:
        raise VaultError("Use a calendar review date in YYYY-MM-DD format, or leave it blank") from exc


def encoded(row: dict[str, Any]) -> dict[str, Any]:
    return {name: value.hex() if isinstance(value, bytes) else value for name, value in row.items()}


class VaultLifecycle:
    def __init__(self, store: VaultStore) -> None:
        self.store = store

    @staticmethod
    def schema(connection: sqlite3.Connection) -> bool:
        names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('vault_lifecycle','vault_lifecycle_receipts')")}
        if names and names != {"vault_lifecycle", "vault_lifecycle_receipts"}:
            raise VaultError("Vault lifecycle schema incomplete; data preserved")
        exists = bool(names)
        if exists:
            required = {"vault_lifecycle": {"id", "root_id", "sequence", "parent_hash", "operation_id", "created", "nonce", "cipher"},
                        "vault_lifecycle_receipts": {"operation_id", "event_id", "root_id", "event_hash", "preimage"}}
            for table, columns in required.items():
                if not columns <= {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}:
                    raise VaultError("Vault lifecycle schema unavailable; data preserved")
        return exists

    @staticmethod
    def aad(identity: str, row: dict[str, Any]) -> bytes:
        return json.dumps(["jarvis-vault-lifecycle-1", identity,
            *[row[name] for name in ("id", "root_id", "sequence", "parent_hash", "operation_id", "created")]]).encode()

    def state(self, connection: sqlite3.Connection, root_id: str, identity: str, key: bytearray) -> dict[str, Any]:
        current: dict[str, Any] = {"archived": False, "review_on": "", "count": 0,
                                  "state_hash": fingerprint(["vault-lifecycle-initial", identity, root_id])}
        available = self.schema(connection)
        if not available and connection.execute("SELECT format FROM vault_meta").fetchone()[0] == 3:
            raise VaultError("Vault lifecycle metadata missing; access denied")
        rows = connection.execute("SELECT * FROM vault_lifecycle WHERE root_id=? ORDER BY sequence LIMIT 51", (root_id,)).fetchall() if available else []
        receipts = {row["event_id"]: row for row in connection.execute("SELECT * FROM vault_lifecycle_receipts WHERE root_id=? LIMIT 51", (root_id,))} if available else {}
        if len(rows) > MAX_EVENTS:
            raise VaultError("Vault lifecycle capacity exceeded")
        if len(rows) != len(receipts):
            raise VaultError("Vault lifecycle receipt verification failed")
        for number, raw in enumerate(rows, 1):
            row = dict(raw)
            if row["sequence"] != number or row["parent_hash"] != current["state_hash"]:
                raise VaultError("Vault lifecycle chain verification failed")
            try:
                payload = json.loads(AESGCM(bytes(key)).decrypt(row["nonce"], row["cipher"], self.aad(identity, row)))
                action = payload["action"]
                expected_archived = True if action == "archive" else False if action == "restore" else current["archived"]
                if (payload["previous"] != current or payload["archived"] != expected_archived
                        or action not in {"archive", "restore", "review"}
                        or (action == "archive" and current["archived"])
                        or (action == "restore" and not current["archived"])
                        or review_date(payload["review_on"]) != payload["review_on"]
                        or (action == "restore" and payload["review_on"] != current["review_on"])):
                    raise ValueError
                head_id = payload["head_id"]
                selected = connection.execute("SELECT * FROM entries WHERE id=?", (head_id,)).fetchone() if head_id == root_id else connection.execute("SELECT * FROM entry_versions WHERE id=? AND root_id=?", (head_id, root_id)).fetchone()
                if not selected or payload["head_hash"] != self.store.metadata(dict(selected))["record_hash"] or payload["snapshot"]["head"] != encoded(dict(selected)):
                    raise ValueError
                if payload["snapshot"]["store_format"] not in (1, 2, 3):
                    raise ValueError
                receipt = receipts.get(row["id"])
                snapshot = json.dumps({**payload["snapshot"], "parent_hash": current["state_hash"]}, sort_keys=True)
                if (not receipt or receipt["operation_id"] != row["operation_id"]
                        or receipt["event_hash"] != fingerprint(encoded(row)) or receipt["preimage"] != snapshot):
                    raise ValueError
            except Exception as exc:
                raise VaultError("Vault lifecycle event verification failed") from exc
            current = {"archived": payload["archived"], "review_on": payload["review_on"], "count": number,
                       "state_hash": fingerprint(encoded(row))}
        return current

    def assert_active(self, connection: sqlite3.Connection, root_id: str, identity: str, key: bytearray) -> dict[str, Any]:
        state = self.state(connection, root_id, identity, key)
        if state["archived"]:
            raise VaultError("Entry archived; exact-approved archive restoration is required before value or history access")
        return state

    @staticmethod
    def public(state: dict[str, Any]) -> dict[str, Any]:
        return {**state, "review_due": bool(state["review_on"] and state["review_on"] <= now_in_tz().date().isoformat()),
                "review_timezone": str(now_in_tz().tzinfo), "events_limit": MAX_EVENTS,
                "retention": "Encrypted data is retained; review dates never delete or reveal values"}

    def upgrade(self, connection: sqlite3.Connection) -> None:
        from backend.vault.history import VERSION_RECEIPT_SCHEMA, VaultHistory

        if self.schema(connection):
            return
        had_history = VaultHistory.schema(connection)
        if had_history:
            if connection.execute("SELECT 1 FROM sqlite_master WHERE name='version_changes_m8_snapshot'").fetchone():
                raise VaultError("Existing migration snapshot was preserved; upgrade unavailable")
            before = [tuple(row) for row in connection.execute("SELECT * FROM version_changes ORDER BY operation_id")]
            connection.execute("ALTER TABLE version_changes RENAME TO version_changes_m8_snapshot")
            connection.execute(VERSION_RECEIPT_SCHEMA)
            connection.execute("INSERT INTO version_changes SELECT * FROM version_changes_m8_snapshot")
            if [tuple(row) for row in connection.execute("SELECT * FROM version_changes ORDER BY operation_id")] != before:
                raise VaultError("Vault receipt migration verification failed")
        else:
            VaultHistory.schema(connection, create=True)
        connection.execute("CREATE TABLE vault_lifecycle(id TEXT PRIMARY KEY, root_id TEXT NOT NULL, sequence INTEGER NOT NULL CHECK(sequence BETWEEN 1 AND 50), parent_hash TEXT NOT NULL, operation_id TEXT NOT NULL UNIQUE, created TEXT NOT NULL, nonce BLOB NOT NULL, cipher BLOB NOT NULL, UNIQUE(root_id,sequence))")
        connection.execute("CREATE TABLE vault_lifecycle_receipts(operation_id TEXT PRIMARY KEY, event_id TEXT NOT NULL UNIQUE, root_id TEXT NOT NULL, event_hash TEXT NOT NULL, preimage TEXT NOT NULL)")

    def prepare(self, head: dict[str, Any], state: dict[str, Any], arguments: dict[str, Any]) -> str:
        action = arguments["action"]
        if (arguments["entry_id"] != head["id"] or arguments["record_hash"] != self.store.metadata(head)["record_hash"]
                or arguments["state_hash"] != state["state_hash"]):
            raise VaultError("Vault entry or lifecycle changed; refresh and preview again")
        if action not in {"archive", "restore", "review"} or (action == "archive" and state["archived"]) or (action == "restore" and not state["archived"]):
            raise VaultError("Lifecycle action unavailable for the current state")
        next_review = state["review_on"] if action == "restore" else review_date(arguments.get("review_on", ""))
        if action == "review" and next_review == state["review_on"]:
            raise VaultError("Review date is unchanged")
        # Reserve the last event for restoring an archived entry.
        if state["count"] >= (MAX_EVENTS if action == "restore" else MAX_EVENTS - 1):
            raise VaultError("Lifecycle limit reached; the last event is reserved for archive restoration")
        return str(next_review)

    def apply(self, operation_id: str, arguments: dict[str, Any], identity: str, key: bytearray,
              validate: Callable[[], Any]) -> dict[str, Any]:
        from backend.vault.history import VaultHistory

        root_id = arguments["root_id"]
        with self.store.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            validate()
            chain = VaultHistory(self.store).chain(connection, root_id, identity, key)
            head = chain[-1]
            state = self.state(connection, root_id, identity, key)
            next_review = self.prepare(head, state, arguments)
            previous_format = connection.execute("SELECT format FROM vault_meta").fetchone()[0]
            self.upgrade(connection)
            row: dict[str, Any] = {"id": uuid.uuid4().hex, "root_id": root_id, "sequence": state["count"] + 1,
                "parent_hash": state["state_hash"], "operation_id": operation_id, "created": datetime.now(UTC).isoformat(), "nonce": secrets.token_bytes(12)}
            payload = {"action": arguments["action"], "previous": state, "review_on": next_review,
                "archived": True if arguments["action"] == "archive" else False if arguments["action"] == "restore" else state["archived"],
                "head_id": head["id"], "head_hash": self.store.metadata(head)["record_hash"],
                "snapshot": {"head": encoded(head), "store_format": previous_format}}
            row["cipher"] = AESGCM(bytes(key)).encrypt(row["nonce"], json.dumps(payload, sort_keys=True).encode(), self.aad(identity, row))
            connection.execute("INSERT INTO vault_lifecycle VALUES(:id,:root_id,:sequence,:parent_hash,:operation_id,:created,:nonce,:cipher)", row)
            snapshot = json.dumps({**payload["snapshot"], "parent_hash": state["state_hash"]}, sort_keys=True)
            connection.execute("INSERT INTO vault_lifecycle_receipts VALUES(?,?,?,?,?)", (operation_id, row["id"], root_id, fingerprint(encoded(row)), snapshot))
            connection.execute("UPDATE vault_meta SET format=3")
            saved = self.state(connection, root_id, identity, key)
            if saved["state_hash"] != fingerprint(encoded(row)) or saved["archived"] != payload["archived"] or saved["review_on"] != next_review:
                raise VaultError("Vault lifecycle write verification failed")
            validate()
        return {"root_id": root_id, "entry_id": head["id"], **self.public(saved)}
