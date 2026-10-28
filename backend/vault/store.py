"""Separate, bounded, authenticated ciphertext store with immutable create receipts."""

import hashlib
import json
import os
import re
import secrets
import sqlite3
import stat
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.core.config import get_settings
from backend.vault.crypto import VaultError, dpapi


def fingerprint(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def safe_path(path: Path) -> Path:
    """Check the unresolved chain, rejecting redirects and cloud runtime locations."""
    raw = str(path)
    local = Path(os.environ.get("LOCALAPPDATA", "__unavailable__"))
    if not path.is_absolute() or not local.is_absolute() or raw.startswith(("\\\\", "//")) or re.search(r"~\d", raw) or ".." in path.parts:
        raise VaultError("Vault requires a canonical local AppData path")
    for part in path.parts:
        if any(word in part.casefold() for word in ("onedrive", "dropbox", "googledrive", "google drive", "icloud", "box sync")):
            raise VaultError("Cloud-synced vault storage is prohibited")
    for item in (path, *path.parents):
        if item.exists() or item.is_symlink():
            info = item.lstat()
            if item.is_symlink() or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise VaultError("Redirected vault storage is prohibited")
    resolved = path.resolve()
    if not resolved.is_relative_to(local.resolve()):
        raise VaultError("Vault storage must stay inside local AppData")
    return resolved


class VaultStore:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return safe_path(self._path or get_settings().paths.secrets_dir / "private_vault" / "vault.db")

    @contextmanager
    def connect(self, *, create: bool = False) -> Iterator[sqlite3.Connection]:
        path = self.path
        connection = sqlite3.connect(path.as_uri() + ("?mode=rwc" if create else "?mode=rw"), uri=True, timeout=2)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                connection.execute("PRAGMA synchronous=FULL")
                connection.execute("PRAGMA secure_delete=ON")
                yield connection
        except sqlite3.Error as exc:
            raise VaultError("Vault storage unavailable; existing data was preserved") from exc
        finally:
            connection.close()

    def state(self) -> str:
        if not self.path.exists():
            return "uninitialized"
        try:
            with self.connect() as connection:
                row = connection.execute("SELECT * FROM vault_meta").fetchone()
                if not row or row["format"] not in (1, 2, 3):
                    raise VaultError("Vault format unavailable")
                if row["format"] >= 2 and connection.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name IN ('entry_versions','version_changes')").fetchone()[0] != 2:
                    raise VaultError("Vault history format incomplete; existing data preserved")
                if row["format"] == 3 and connection.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name IN ('vault_lifecycle','vault_lifecycle_receipts')").fetchone()[0] != 2:
                    raise VaultError("Vault lifecycle format incomplete; existing data preserved")
                return fingerprint([row["id"], row["format"], row["wrapped"].hex(), row["check_nonce"].hex(), row["check_cipher"].hex()])
        except (sqlite3.Error, KeyError, TypeError) as exc:
            raise VaultError("Vault store unavailable; existing data was preserved") from exc

    def open(self, expected: str) -> tuple[str, bytearray]:
        if expected != self.state():
            raise VaultError("Vault state changed; request approval again")
        if expected == "uninitialized":
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.connect(create=True) as connection:
                connection.execute("BEGIN IMMEDIATE")
                if connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                    raise VaultError("Existing vault data was preserved")
                connection.execute("CREATE TABLE vault_meta(id TEXT PRIMARY KEY, format INTEGER, wrapped BLOB, check_nonce BLOB, check_cipher BLOB)")
                connection.execute("CREATE TABLE entries(id TEXT PRIMARY KEY, created TEXT, title_nonce BLOB, title_cipher BLOB, value_nonce BLOB, value_cipher BLOB)")
                connection.execute("CREATE TABLE creates(operation_id TEXT PRIMARY KEY, entry_id TEXT UNIQUE, record_hash TEXT, preimage TEXT CHECK(preimage IS NULL), created TEXT)")
                connection.execute("CREATE TABLE displays(client TEXT PRIMARY KEY, capability_digest TEXT NOT NULL)")
                connection.execute("CREATE TABLE display_resets(approval_id TEXT PRIMARY KEY, snapshot TEXT NOT NULL, created TEXT NOT NULL)")
                identity, key = uuid.uuid4().hex, bytearray(secrets.token_bytes(32))
                try:
                    wrapped, nonce = dpapi(bytes(key)), secrets.token_bytes(12)
                    check = AESGCM(bytes(key)).encrypt(nonce, b"JARVIS vault format 1", identity.encode())
                    connection.execute("INSERT INTO vault_meta VALUES(?,1,?,?,?)", (identity, wrapped, nonce, check))
                except Exception:
                    key[:] = b"\0" * len(key)
                    raise
                return identity, key
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM vault_meta").fetchone()
            key = bytearray(dpapi(row["wrapped"], decrypt=True))
            try:
                if len(key) != 32 or AESGCM(bytes(key)).decrypt(row["check_nonce"], row["check_cipher"], row["id"].encode()) != b"JARVIS vault format 1":
                    raise VaultError("Vault integrity verification failed")
            except Exception as exc:
                key[:] = b"\0" * len(key)
                raise VaultError("Vault integrity verification failed") from exc
            return str(row["id"]), key

    @staticmethod
    def aad(identity: str, row: dict[str, Any], part: str) -> bytes:
        if "root_id" in row:
            return json.dumps(["jarvis-vault-history-1", identity, row["id"], row["created"], part,
                *[row[key] for key in ("root_id", "parent_id", "parent_hash", "sequence", "action", "restored_id", "restored_hash")]]).encode()
        return json.dumps(["jarvis-vault-1", identity, row["id"], row["created"], part]).encode()

    def encrypt(self, identity: str, key: bytearray, label: str, kind: str, value: str,
                binding: dict[str, Any] | None = None) -> dict[str, Any]:
        row: dict[str, Any] = {"id": uuid.uuid4().hex, "created": datetime.now(UTC).isoformat(), **(binding or {})}
        for part, data in (("title", json.dumps({"label": label, "kind": kind})), ("value", value)):
            nonce = secrets.token_bytes(12)
            row[part + "_nonce"] = nonce
            row[part + "_cipher"] = AESGCM(bytes(key)).encrypt(nonce, data.encode(), self.aad(identity, row, part))
        return row

    @staticmethod
    def metadata(row: dict[str, Any]) -> dict[str, Any]:
        return {"id": row["id"], "created": row["created"], "record_hash": fingerprint({k: v.hex() if isinstance(v, bytes) else v for k, v in row.items()})}

    def rows(self) -> list[dict[str, Any]]:
        if self.state() == "uninitialized":
            return []
        with self.connect() as connection:
            return [dict(row) for row in connection.execute("SELECT * FROM entries ORDER BY created LIMIT 100")]

    def decrypt(self, identity: str, key: bytearray, row: dict[str, Any], part: str) -> str:
        try:
            return AESGCM(bytes(key)).decrypt(row[part + "_nonce"], row[part + "_cipher"], self.aad(identity, row, part)).decode()
        except Exception as exc:
            raise VaultError("Vault entry integrity verification failed") from exc

    def commit(self, operation: str, row: dict[str, Any]) -> dict[str, Any]:
        meta = self.metadata(row)
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            old = connection.execute("SELECT record_hash FROM creates WHERE operation_id=?", (operation,)).fetchone()
            if old:
                if old[0] != meta["record_hash"]:
                    raise VaultError("Vault operation mismatch")
                saved = connection.execute("SELECT * FROM entries WHERE id=?", (row["id"],)).fetchone()
                if not saved or self.metadata(dict(saved)) != meta:
                    raise VaultError("Previously saved vault entry failed verification")
                return meta
            if connection.execute("SELECT COUNT(*) FROM entries").fetchone()[0] >= 100:
                raise VaultError("Vault entry capacity reached")
            # Create-only snapshot is a null preimage, committed atomically with ciphertext.
            connection.execute("INSERT INTO creates VALUES(?,?,?,NULL,?)", (operation, row["id"], meta["record_hash"], row["created"]))
            connection.execute("INSERT INTO entries VALUES(:id,:created,:title_nonce,:title_cipher,:value_nonce,:value_cipher)", row)
            saved = dict(connection.execute("SELECT * FROM entries WHERE id=?", (row["id"],)).fetchone())
            if self.metadata(saved) != meta:
                raise VaultError("Vault write verification failed")
        return meta

    def display_claims(self) -> dict[str, str]:
        if self.state() == "uninitialized":
            return {}
        with self.connect() as connection:
            return dict(connection.execute("SELECT client, capability_digest FROM displays").fetchall())

    def claim_display(self, client: str, capability_digest: str) -> None:
        with self.connect() as connection:
            connection.execute("INSERT INTO displays VALUES(?,?)", (client, capability_digest))

    def clear_display(self, client: str, capability_digest: str) -> None:
        with self.connect() as connection:
            if connection.execute("DELETE FROM displays WHERE client=? AND capability_digest=?", (client, capability_digest)).rowcount != 1:
                raise VaultError("Private display acknowledgement rejected")

    def reset_displays(self, expected: dict[str, str], approval_id: str) -> None:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = dict(connection.execute("SELECT client, capability_digest FROM displays").fetchall())
            if current != expected:
                raise VaultError("Private displays changed; request approval again")
            connection.execute("INSERT INTO display_resets VALUES(?,?,?)", (approval_id, json.dumps(current, sort_keys=True), datetime.now(UTC).isoformat()))
            connection.execute("DELETE FROM displays")
