"""Atomic record snapshots and explicit document references; no folder scanning."""

import asyncio
import hashlib
import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend.core.config import get_settings
from backend.security.kill_switch import kill_switch
from backend.storage.database import DatabaseManager, db

DOCUMENT_TYPES = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg",
                  ".jpeg": "image/jpeg", ".txt": "text/plain", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
MAX_DOCUMENT_BYTES = 25 * 1024 * 1024


async def mutate_record(database: DatabaseManager, table: str, record_id: str,
                        operation: str, values: dict[str, Any]) -> None:
    if table not in {"memories", "document_library"}:
        raise ValueError("Unsupported personal record")
    allowed = ({"content", "category", "sensitivity", "user_approved", "created_at", "updated_at", "expires_at", "archived_at"}
               if table == "memories" else {"title", "category", "source_path", "sha256", "size_bytes", "media_type", "created_at", "updated_at", "archived_at"})
    if not values or not set(values).issubset(allowed):
        raise ValueError("Unsupported personal record fields")

    def transaction() -> None:
        connection = database.get_connection()
        try:
            connection.execute("BEGIN IMMEDIATE")
            if kill_switch.is_halted:
                raise RuntimeError("Emergency stop is active")
            previous = connection.execute(f"SELECT * FROM {table} WHERE id=?", (record_id,)).fetchone()
            if operation == "create" and previous is not None:
                raise ValueError("Personal record identifier already exists")
            if operation != "create" and previous is None:
                raise LookupError("Personal record unavailable")
            connection.execute(
                "INSERT INTO personal_revisions VALUES(?,?,?,?,?,?)",
                (uuid.uuid4().hex, table, record_id, operation,
                 json.dumps(dict(previous) if previous else None), datetime.now(UTC).isoformat()),
            )
            columns = list(values)
            if previous is None:
                connection.execute(f"INSERT INTO {table}(id,{','.join(columns)}) VALUES({','.join('?' for _ in range(len(columns)+1))})",
                                   (record_id, *values.values()))
            else:
                connection.execute(f"UPDATE {table} SET {','.join(column+'=?' for column in columns)} WHERE id=?",
                                   (*values.values(), record_id))
            if kill_switch.is_halted:
                raise RuntimeError("Emergency stop is active")
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    await asyncio.to_thread(transaction)


def document_fingerprint(source_path: str) -> dict[str, Any]:
    from backend.tools.allowlist import SecurityValidationError, allowlist_manager
    from backend.tools.builtin.files import is_sensitive_path

    raw = Path(source_path)
    if not raw.is_absolute() or ".." in raw.parts or "~" in source_path or source_path.startswith(("\\\\", "//")) or ":" in source_path[2:]:
        raise SecurityValidationError("Choose an absolute local file path without traversal or streams")
    for part in (raw, *raw.parents):
        if part.is_symlink() or (part.exists() and getattr(part.stat(), "st_file_attributes", 0) & 0x400):
            raise SecurityValidationError("Document reparse points are prohibited")
    allowlist_manager.validate_folder_path(raw.parent)
    if is_sensitive_path(raw) or raw.resolve().is_relative_to(get_settings().paths.secrets_dir.resolve()) or raw.name.lower() in {"session_token.txt", "token.txt"}:
        raise SecurityValidationError("Credential and secret files cannot be cataloged")
    if raw.suffix.lower() not in DOCUMENT_TYPES or not raw.is_file():
        raise ValueError("Choose an existing supported PDF, image, text or DOCX file")
    if raw.stat().st_size > MAX_DOCUMENT_BYTES:
        raise ValueError("Document exceeds the 25 MiB limit")
    digest = hashlib.sha256()
    with raw.open("rb") as stream:
        before = os.fstat(stream.fileno())
        while chunk := stream.read(65536):
            if stream.tell() > MAX_DOCUMENT_BYTES:
                raise ValueError("Document exceeds the 25 MiB limit")
            if kill_switch.is_halted:
                raise RuntimeError("Emergency stop is active")
            digest.update(chunk)
        after = os.fstat(stream.fileno())
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError("Document changed while being inspected; select it again")
    return {"source_path": str(raw.resolve()), "sha256": digest.hexdigest(), "size_bytes": after.st_size,
            "media_type": DOCUMENT_TYPES[raw.suffix.lower()]}


class DocumentLibrary:
    def __init__(self, database: DatabaseManager | None = None) -> None:
        self.db = database or db

    async def list_documents(self, query: str = "", include_archived: bool = False) -> list[dict[str, Any]]:
        return await self.db.fetch_all(
            "SELECT d.*,i.indexed_at,i.chunk_count AS index_chunk_count,i.character_count AS index_character_count,i.method AS index_method "
            "FROM document_library d LEFT JOIN library_index i ON i.document_id=d.id WHERE (? OR d.archived_at IS NULL) "
            "AND (d.title LIKE ? ESCAPE '\\' OR d.category LIKE ? ESCAPE '\\') ORDER BY d.updated_at DESC LIMIT 100",
            (include_archived, "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%", "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"),
        )

    async def get(self, record_id: str) -> dict[str, Any]:
        record = await self.db.fetch_one("SELECT * FROM document_library WHERE id=?", (record_id,))
        if not record:
            raise LookupError("Document record unavailable")
        return record

    async def verify(self, record_id: str) -> dict[str, Any]:
        from backend.tools.allowlist import SecurityValidationError

        record = await self.get(record_id)
        if record["archived_at"]:
            return {"verified": False, "status": "archived", "id": record_id}
        try:
            actual = await asyncio.to_thread(document_fingerprint, record["source_path"])
            matches = actual["sha256"] == record["sha256"] and actual["size_bytes"] == record["size_bytes"]
            return {"verified": matches, "status": "available" if matches else "changed", "id": record_id}
        except (OSError, ValueError, SecurityValidationError):
            return {"verified": False, "status": "unavailable", "id": record_id}
        except RuntimeError:
            return {"verified": False, "status": "cancelled", "id": record_id}


document_library = DocumentLibrary()
