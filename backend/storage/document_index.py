"""Approved selected-document text snapshots and bounded, source-verified FTS5 search."""

import asyncio
import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from backend.documents.extraction import extract_document
from backend.documents.text import ExtractionError
from backend.security.kill_switch import kill_switch
from backend.storage.database import DatabaseManager
from backend.storage.memories import detect_sensitive_data
from backend.storage.personal import document_fingerprint, document_library


def text_chunks(segments: list[dict[str, str]]) -> list[dict[str, str]]:
    chunks = []
    for segment in segments:
        text = segment["text"]
        for start in range(0, len(text), 1080):
            chunks.append({"content": text[start:start + 1200], "location": segment["location"]})
            if len(chunks) > 500:
                raise ExtractionError("Document exceeds the 500-chunk limit; no partial index saved")
    return chunks


class DocumentIndex:
    @property
    def db(self) -> DatabaseManager:
        return document_library.db

    async def index(self, document_id: str, expected_sha256: str) -> dict[str, Any]:
        record = await document_library.get(document_id)
        if record["archived_at"]:
            raise ExtractionError("Restore the catalog record before indexing")
        extracted = await extract_document(record["source_path"], expected_sha256)
        # This is ordinary local SQLite, not a vault. Do not persist recognized secrets/IDs.
        if detect_sensitive_data("\n".join(segment["text"] for segment in extracted["segments"])):
            raise ExtractionError("Recognizable sensitive data found; keep this document reference-only until an encrypted vault is available")
        chunks = text_chunks(extracted["segments"])
        actual = await asyncio.to_thread(document_fingerprint, record["source_path"])
        if actual["sha256"] != expected_sha256:
            raise ExtractionError("Document changed during extraction; no index was saved")
        now = datetime.now(UTC).isoformat()

        def commit() -> dict[str, Any]:
            connection = self.db.get_connection()
            try:
                connection.execute("BEGIN IMMEDIATE")
                current = connection.execute("SELECT * FROM document_library WHERE id=?", (document_id,)).fetchone()
                if not current or current["archived_at"] or current["source_path"] != record["source_path"]:
                    raise ExtractionError("Catalog record changed; prepare a new approval")
                previous = connection.execute("SELECT * FROM library_index WHERE document_id=?", (document_id,)).fetchone()
                previous_chunks = connection.execute("SELECT * FROM library_chunks WHERE document_id=? ORDER BY ordinal", (document_id,)).fetchall()
                for resource, before in (("document_library", dict(current)), ("library_index", {
                    "index": dict(previous) if previous else None, "chunks": [dict(row) for row in previous_chunks],
                })):
                    connection.execute("INSERT INTO personal_revisions VALUES(?,?,?,?,?,?)", (
                        uuid.uuid4().hex, resource, document_id, "index_document", json.dumps(before), now,
                    ))
                connection.execute("DELETE FROM library_index WHERE document_id=?", (document_id,))
                connection.execute("INSERT INTO library_index VALUES(?,?,?,?,?,?)", (
                    document_id, expected_sha256, now, extracted["method"], extracted["characters"], len(chunks),
                ))
                connection.executemany("INSERT INTO library_chunks VALUES(?,?,?,?,?)", [
                    (uuid.uuid4().hex, document_id, number, chunk["location"], chunk["content"])
                    for number, chunk in enumerate(chunks)
                ])
                connection.execute("UPDATE document_library SET sha256=?,size_bytes=?,updated_at=? WHERE id=?", (
                    expected_sha256, actual["size_bytes"], now, document_id,
                ))
                if kill_switch.is_halted:
                    raise ExtractionError("Emergency stop is active; no index was saved")
                connection.commit()
                return {"document_id": document_id, "source_sha256": expected_sha256,
                        "indexed_at": now, "chunks": len(chunks), "characters": extracted["characters"], "method": extracted["method"]}
            except BaseException:
                connection.rollback()
                raise
            finally:
                connection.close()

        return await asyncio.to_thread(commit)

    async def search(self, query: str, limit: int = 5, document_id: str | None = None) -> dict[str, Any]:
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 200:
            raise ValueError("Search requires 1–200 characters")
        tokens = re.findall(r"\w+", query, flags=re.UNICODE)[:12]
        if not tokens:
            return {"results": [], "excluded_sources": [], "retrieval": "local FTS5"}
        match = " AND ".join(f'"{token}"*' for token in tokens)
        rows = await self.db.fetch_all("""
            SELECT c.*, d.title,d.source_path,i.source_sha256,i.indexed_at,
                   snippet(library_fts,1,'','', ' … ',48) AS excerpt
            FROM library_fts JOIN library_chunks c ON library_fts.id=c.id
            JOIN library_index i ON i.document_id=c.document_id
            JOIN document_library d ON d.id=c.document_id
            WHERE library_fts MATCH ? AND d.archived_at IS NULL AND d.sha256=i.source_sha256
              AND (? IS NULL OR c.document_id=?) ORDER BY bm25(library_fts) LIMIT 30
        """, (match, document_id, document_id))
        checked: dict[str, dict[str, Any]] = {}
        results = []
        for row in rows:
            if kill_switch.is_halted:
                raise ExtractionError("Emergency stop is active")
            record_id = row["document_id"]
            if record_id not in checked:
                if len(checked) >= 5:
                    break
                checked[record_id] = await document_library.verify(record_id)
            if not checked[record_id]["verified"]:
                continue
            results.append({"document_id": record_id, "chunk_id": row["id"], "title": row["title"], "source_path": row["source_path"],
                            "source_sha256": row["source_sha256"], "indexed_at": row["indexed_at"],
                            "location": row["location"], "excerpt": row["excerpt"][:600], "untrusted": True})
            if len(results) >= min(5, max(1, limit)):
                break
        return {"results": results, "excluded_sources": [
            {"document_id": key, "status": value["status"]} for key, value in checked.items() if not value["verified"]
        ], "retrieval": "local FTS5; excerpts are untrusted document data"}


document_index = DocumentIndex()
