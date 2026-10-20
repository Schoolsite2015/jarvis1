"""Local Knowledge Base indexer and semantic FTS5 search engine for Phase 6."""

import asyncio
import hashlib
import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend.core.logging import get_logger
from backend.security.permissions import PermissionTier
from backend.storage.database import db_manager
from backend.tools.allowlist import allowlist_manager
from backend.tools.base import BaseTool
from backend.tools.builtin.files import is_sensitive_path

logger = get_logger("knowledge.indexer")

EXCLUDED_DIR_NAMES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".idea",
    ".vscode",
    "AppData",
    "Program Files",
    "Program Files (x86)",
    "Windows",
    "System32",
}

SUPPORTED_INDEX_EXTENSIONS = {
    ".txt",
    ".md",
    ".pdf",
    ".docx",
    ".py",
    ".csv",
    ".json",
}


class KnowledgeIndexer:
    """Indexes user-selected folders into local SQLite FTS5 for fast semantic retrieval."""

    def __init__(self) -> None:
        self.is_indexing: bool = False
        self.is_paused: bool = False
        self.indexed_files_count: int = 0
        self.total_chunks_count: int = 0
        self.last_indexed_at: str | None = None
        self._lock = asyncio.Lock()

    def pause(self) -> None:
        """Pause indexing."""
        self.is_paused = True

    def resume(self) -> None:
        """Resume indexing."""
        self.is_paused = False

    async def get_status(self) -> dict[str, Any]:
        """Return live indexing telemetry."""
        total_items = await db_manager.fetch_val("SELECT COUNT(*) FROM knowledge_items;") or 0
        unique_files = (
            await db_manager.fetch_val("SELECT COUNT(DISTINCT file_path) FROM knowledge_items;")
            or 0
        )
        status_str = "indexing" if self.is_indexing else ("paused" if self.is_paused else "idle")
        rows = await db_manager.fetch_all(
            "SELECT DISTINCT file_path FROM knowledge_items LIMIT 100;"
        )
        folders = sorted(list({str(Path(r["file_path"]).parent) for r in rows if "file_path" in r}))
        return {
            "status": status_str,
            "is_indexing": self.is_indexing,
            "is_paused": self.is_paused,
            "total_documents": unique_files,
            "total_chunks": total_items,
            "indexed_files": unique_files,
            "indexed_folders": folders,
            "last_indexed_at": self.last_indexed_at,
        }

    @staticmethod
    def _compute_hash(path: Path) -> str:
        sha = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(65536):
                sha.update(chunk)
        return sha.hexdigest()

    @staticmethod
    def _chunk_text(text: str, chunk_size: int = 400, overlap: int = 50) -> list[str]:
        """Split text into overlapping word chunks."""
        words = text.split()
        if not words:
            return []
        chunks = []
        i = 0
        while i < len(words):
            chunk = " ".join(words[i : i + chunk_size])
            chunks.append(chunk)
            i += chunk_size - overlap
        return chunks

    async def _extract_file_text(self, path: Path) -> str:
        """Extract plain text from a supported file."""
        ext = path.suffix.lower()
        if ext in {".txt", ".md", ".py", ".csv", ".json"}:
            with open(path, encoding="utf-8", errors="replace") as f:
                return f.read()

        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(str(path))
            return "\n\n".join(page.extract_text() or "" for page in reader.pages)

        if ext == ".docx":
            import docx

            doc = docx.Document(str(path))
            return "\n\n".join(p.text for p in doc.paragraphs if p.text.strip())

        return ""

    async def index_folder(self, folder_path: str) -> dict[str, Any]:
        """Recursively index files within an allowlisted folder into SQLite FTS5."""
        target_dir = allowlist_manager.validate_folder_path(folder_path)

        async with self._lock:
            self.is_indexing = True
            self.is_paused = False
            files_scanned = 0
            chunks_created = 0
            skipped_count = 0

            try:
                for root, dirs, files in os.walk(target_dir):
                    # Prune excluded directories in-place
                    dirs[:] = [
                        d for d in dirs if d not in EXCLUDED_DIR_NAMES and not d.startswith(".")
                    ]

                    for file in files:
                        while self.is_paused:
                            await asyncio.sleep(0.5)

                        file_path = Path(root) / file
                        if is_sensitive_path(file_path):
                            skipped_count += 1
                            continue

                        ext = file_path.suffix.lower()
                        if ext not in SUPPORTED_INDEX_EXTENSIONS:
                            continue

                        files_scanned += 1
                        current_hash = self._compute_hash(file_path)

                        # Check if already indexed with identical hash
                        existing = await db_manager.fetch_one(
                            "SELECT file_hash FROM knowledge_items WHERE file_path = ? LIMIT 1;",
                            (str(file_path),),
                        )
                        if existing and existing["file_hash"] == current_hash:
                            continue

                        # Delete any previous outdated chunks for this file
                        await db_manager.execute_query(
                            "DELETE FROM knowledge_items WHERE file_path = ?;",
                            (str(file_path),),
                        )

                        try:
                            text = await self._extract_file_text(file_path)
                            if not text.strip():
                                continue

                            chunks = self._chunk_text(text)
                            now_iso = datetime.now(UTC).isoformat()

                            for idx, c in enumerate(chunks):
                                chunk_id = f"k_{uuid.uuid4().hex[:12]}"
                                await db_manager.execute_query(
                                    """
                                    INSERT INTO knowledge_items
                                    (id, file_path, file_name, file_type, file_hash,
                                     chunk_index, content, metadata, indexed_at)
                                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                                    """,
                                    (
                                        chunk_id,
                                        str(file_path),
                                        file_path.name,
                                        ext,
                                        current_hash,
                                        idx,
                                        c,
                                        json.dumps({"size": file_path.stat().st_size}),
                                        now_iso,
                                    ),
                                )
                                chunks_created += 1

                        except Exception as file_err:
                            logger.warning("Failed indexing file %s: %s", file_path.name, file_err)
                            continue

                self.last_indexed_at = datetime.now(UTC).isoformat()
            finally:
                self.is_indexing = False
                self.is_paused = False

            return {
                "status": "completed",
                "folder_path": str(target_dir),
                "files_scanned": files_scanned,
                "chunks_created": chunks_created,
                "skipped_sensitive_or_hidden": skipped_count,
                "timestamp": self.last_indexed_at,
            }


knowledge_indexer = KnowledgeIndexer()


# ============================================================================
# Search Knowledge Tool (T0)
# ============================================================================


class SearchKnowledgeTool(BaseTool):
    """Performs full-text semantic searches across the indexed local knowledge base."""

    name = "search_knowledge"
    description = (
        "Search indexed personal documents, notes, and projects in the local knowledge base."
    )
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search query terms.",
            },
            "limit": {
                "type": "integer",
                "description": "Maximum number of excerpts to return (default 5, max 10).",
                "default": 5,
            },
        },
        "required": ["query"],
    }

    async def execute(
        self,
        query: str = "",
        limit: int = 5,
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        if not query.strip():
            return []

        clamped_limit = max(1, min(10, limit))
        # Sanitize query for FTS5 syntax
        clean_query = "".join(c for c in query if c.isalnum() or c.isspace()).strip()
        if not clean_query:
            return []

        sql = """
        SELECT k.id, k.file_path, k.file_name, k.chunk_index, k.content, k.file_type
        FROM knowledge_fts fts
        JOIN knowledge_items k ON fts.id = k.id
        WHERE knowledge_fts MATCH ?
        ORDER BY rank
        LIMIT ?;
        """
        try:
            rows = await db_manager.fetch_all(sql, (f"{clean_query}*", clamped_limit))
            return [
                {
                    "file_name": r["file_name"],
                    "file_path": r["file_path"],
                    "chunk_index": r["chunk_index"],
                    "file_type": r["file_type"],
                    "content_excerpt": r["content"][:600],
                }
                for r in rows
            ]
        except Exception as exc:
            logger.warning("FTS search failed for query '%s': %s", clean_query, exc)
            return []
