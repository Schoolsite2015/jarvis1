"""Append-only, authenticated history layered over unchanged M7 root records."""

import json
import sqlite3
from collections.abc import Callable
from typing import Any

from backend.vault.crypto import VaultError
from backend.vault.lifecycle import VaultLifecycle
from backend.vault.store import VaultStore

VERSION_RECEIPT_SCHEMA = "CREATE TABLE version_changes(operation_id TEXT PRIMARY KEY, version_id TEXT NOT NULL UNIQUE, root_id TEXT NOT NULL, record_hash TEXT NOT NULL, preimage TEXT NOT NULL, created TEXT NOT NULL, pre_format INTEGER NOT NULL CHECK(pre_format IN (1,2,3)))"


class VaultHistory:
    def __init__(self, store: VaultStore) -> None:
        self.store = store

    @staticmethod
    def schema(connection: sqlite3.Connection, *, create: bool = False) -> bool:
        names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('entry_versions','version_changes')")}
        if names and names != {"entry_versions", "version_changes"}:
            raise VaultError("Vault history schema incomplete; existing data preserved")
        if names:
            required = {"entry_versions": {"id", "created", "title_nonce", "title_cipher", "value_nonce", "value_cipher", "root_id", "parent_id", "parent_hash", "sequence", "action", "restored_id", "restored_hash"},
                        "version_changes": {"operation_id", "version_id", "root_id", "record_hash", "preimage", "created", "pre_format"}}
            for table, columns in required.items():
                if not columns <= {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}:
                    raise VaultError("Vault history schema unavailable; existing data preserved")
        if not names and create:
            connection.execute("CREATE TABLE entry_versions(id TEXT PRIMARY KEY, created TEXT NOT NULL, title_nonce BLOB NOT NULL, title_cipher BLOB NOT NULL, value_nonce BLOB NOT NULL, value_cipher BLOB NOT NULL, root_id TEXT NOT NULL, parent_id TEXT NOT NULL UNIQUE, parent_hash TEXT NOT NULL, sequence INTEGER NOT NULL CHECK(sequence BETWEEN 2 AND 20), action TEXT NOT NULL CHECK(action IN ('correction','restore')), restored_id TEXT NOT NULL, restored_hash TEXT NOT NULL, UNIQUE(root_id,sequence))")
            connection.execute(VERSION_RECEIPT_SCHEMA)
            return True
        return bool(names)

    def chain(self, connection: sqlite3.Connection, root_id: str, identity: str, key: bytearray) -> list[dict[str, Any]]:
        root = connection.execute("SELECT * FROM entries WHERE id=?", (root_id,)).fetchone()
        if not root:
            raise VaultError("Vault entry unavailable")
        chain = [dict(root)]
        receipts: dict[str, Any] = {}
        if self.schema(connection):
            chain.extend(dict(row) for row in connection.execute("SELECT * FROM entry_versions WHERE root_id=? ORDER BY sequence LIMIT 20", (root_id,)))
            receipts = {row["version_id"]: row for row in connection.execute("SELECT * FROM version_changes WHERE root_id=? LIMIT 20", (root_id,))}
        if len(chain) > 20:
            raise VaultError("Vault version capacity exceeded")
        if len(receipts) != len(chain) - 1:
            raise VaultError("Vault history receipt count verification failed")
        seen: dict[str, str] = {}
        for index, row in enumerate(chain):
            if index:
                previous = chain[index - 1]
                if row["root_id"] != root_id or row["sequence"] != index + 1 or row["parent_id"] != previous["id"] or row["parent_hash"] != self.store.metadata(previous)["record_hash"]:
                    raise VaultError("Vault history chain verification failed")
                receipt = receipts.get(row["id"])
                snapshot = json.dumps({**{name: value.hex() if isinstance(value, bytes) else value for name, value in previous.items()},
                                       "_store_format": receipt["pre_format"] if receipt else None}, sort_keys=True)
                if not receipt or receipt["record_hash"] != self.store.metadata(row)["record_hash"] or receipt["preimage"] != snapshot:
                    raise VaultError("Vault history snapshot verification failed")
                if row["action"] == "restore":
                    if seen.get(row["restored_id"]) != row["restored_hash"]:
                        raise VaultError("Vault restore provenance verification failed")
                elif row["action"] != "correction" or row["restored_id"] or row["restored_hash"]:
                    raise VaultError("Vault history action verification failed")
            # Authenticate lineage without decrypting historical values for a catalog/history read.
            self.store.decrypt(identity, key, row, "title")
            seen[row["id"]] = self.store.metadata(row)["record_hash"]
        return chain

    def locate(self, entry_id: str, identity: str, key: bytearray) -> list[dict[str, Any]]:
        with self.store.connect() as connection:
            root = connection.execute("SELECT id FROM entries WHERE id=?", (entry_id,)).fetchone()
            if not root and self.schema(connection):
                root = connection.execute("SELECT root_id FROM entry_versions WHERE id=?", (entry_id,)).fetchone()
            if not root:
                raise VaultError("Vault version unavailable")
            VaultLifecycle(self.store).assert_active(connection, str(root[0]), identity, key)
            return self.chain(connection, str(root[0]), identity, key)

    def heads(self, identity: str, key: bytearray) -> list[dict[str, Any]]:
        roots = self.store.rows()
        with self.store.connect() as connection:
            return [self.chain(connection, row["id"], identity, key)[-1] for row in roots]

    def metadata(self, row: dict[str, Any]) -> dict[str, Any]:
        return {**self.store.metadata(row), "root_id": row.get("root_id", row["id"]),
                "sequence": row.get("sequence", 1), "action": row.get("action", "create"),
                "parent_id": row.get("parent_id"), "restored_id": row.get("restored_id") or None}

    def prepare(self, identity: str, key: bytearray, arguments: dict[str, Any], *, restore: bool = False) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        chain = self.locate(arguments["entry_id"], identity, key)
        head = chain[-1]
        if head["id"] != arguments["entry_id"] or self.store.metadata(head)["record_hash"] != arguments["record_hash"]:
            raise VaultError("Current vault version changed; refresh and preview again")
        if len(chain) >= 20:
            raise VaultError("Twenty-version capacity reached; nothing was overwritten")
        binding = {"root_id": chain[0]["id"], "parent_id": head["id"], "parent_hash": arguments["record_hash"],
                   "sequence": len(chain) + 1, "action": "restore" if restore else "correction", "restored_id": "", "restored_hash": ""}
        if restore:
            source = next((row for row in chain[:-1] if row["id"] == arguments["source_id"]), None)
            if not source or self.store.metadata(source)["record_hash"] != arguments["source_hash"]:
                raise VaultError("Selected historical version unavailable or changed")
            binding.update(restored_id=source["id"], restored_hash=arguments["source_hash"])
        return chain, binding

    def commit(self, operation_id: str, row: dict[str, Any], identity: str, key: bytearray,
               validate: Callable[[], Any] | None = None) -> dict[str, Any]:
        meta = self.metadata(row)
        with self.store.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if validate:
                validate()
            self.schema(connection, create=True)  # DDL participates in this exact-approved transaction.
            old = connection.execute("SELECT * FROM version_changes WHERE operation_id=?", (operation_id,)).fetchone()
            chain = self.chain(connection, row["root_id"], identity, key)
            VaultLifecycle(self.store).assert_active(connection, row["root_id"], identity, key)
            if old:
                saved = next((item for item in chain if item["id"] == old["version_id"]), None)
                if old["record_hash"] != meta["record_hash"] or not saved or self.metadata(saved) != meta:
                    raise VaultError("Vault version receipt verification failed")
                return meta
            parent = chain[-1]
            if len(chain) >= 20 or row["sequence"] != len(chain) + 1 or row["parent_id"] != parent["id"] or row["parent_hash"] != self.store.metadata(parent)["record_hash"]:
                raise VaultError("Current vault version changed; refresh and preview again")
            if row["action"] == "restore":
                source = next((item for item in chain[:-1] if item["id"] == row["restored_id"]), None)
                if not source or self.store.metadata(source)["record_hash"] != row["restored_hash"]:
                    raise VaultError("Restore source verification failed")
            elif row["action"] != "correction" or row["restored_id"] or row["restored_hash"]:
                raise VaultError("Invalid vault revision")
            self.store.decrypt(identity, key, row, "title")
            self.store.decrypt(identity, key, row, "value")
            # A full ciphertext preimage is saved before the logical current version advances.
            previous_format = connection.execute("SELECT format FROM vault_meta").fetchone()[0]
            snapshot = json.dumps({**{name: value.hex() if isinstance(value, bytes) else value for name, value in parent.items()}, "_store_format": previous_format}, sort_keys=True)
            connection.execute("INSERT INTO version_changes VALUES(?,?,?,?,?,?,?)", (operation_id, row["id"], row["root_id"], meta["record_hash"], snapshot, row["created"], previous_format))
            connection.execute("INSERT INTO entry_versions VALUES(:id,:created,:title_nonce,:title_cipher,:value_nonce,:value_cipher,:root_id,:parent_id,:parent_hash,:sequence,:action,:restored_id,:restored_hash)", row)
            connection.execute("UPDATE vault_meta SET format=2 WHERE format=1")
            saved = self.chain(connection, row["root_id"], identity, key)[-1]
            if self.metadata(saved) != meta:
                raise VaultError("Vault version write verification failed")
            if validate:
                validate()  # Cooperative stop/expiry check before SQLite commits the transaction.
        return meta
