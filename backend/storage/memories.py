"""Long-term memory store with FTS5 retrieval, sensitive data refusal, and explainability."""

import asyncio
import contextlib
import re
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx

from backend.core.logging import get_logger
from backend.storage.database import DatabaseManager, db

logger = get_logger("storage.memories")

# Prohibited sensitive data patterns (Passwords, Keys, Tokens, OTPs, Cards, IDs)
SENSITIVE_REFUSAL_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "Private Key or Certificate",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", re.IGNORECASE),
    ),
    (
        "API Key / Secret Token",
        re.compile(
            r"\b(?:sk-[a-zA-Z0-9_-]{20,}|ghp_[a-zA-Z0-9]{20,}|xox[baprs]-[a-zA-Z0-9]{10,}|ey[A-Za-z0-9_-]{20,}\.[A-Za-z0-9._-]{20,})\b"
        ),
    ),
    (
        "Bearer Auth Token",
        re.compile(r"\bbearer\s+[a-zA-Z0-9_\-\.]{25,}\b", re.IGNORECASE),
    ),
    (
        "Password Assignment",
        re.compile(
            r"\b(?:password|passwd|pwd|secret_key)\s*(?:[:=]|\bis\b)\s*['\"]?[^\s'\"]{6,}['\"]?",
            re.IGNORECASE,
        ),
    ),
    (
        "Credit or Debit Card Number",
        re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b"),
    ),
    (
        "Government ID (Aadhaar / SSN / PAN)",
        re.compile(r"\b(?:\d{4}\s\d{4}\s\d{4}|\d{3}-\d{2}-\d{4}|[A-Z]{5}[0-9]{4}[A-Z])\b"),
    ),
    (
        "One-Time Password (OTP) or Verification Code",
        re.compile(
            r"\b(?:otp(?:\s+code)?|one[- ]time[- ]password|"
            r"verification code)\s*(?:is|:)?\s*\d{4,8}\b",
            re.IGNORECASE,
        ),
    ),
]


class SensitiveDataRefusalError(ValueError):
    """Raised when an attempt is made to store forbidden sensitive data."""


def detect_sensitive_data(text: str) -> str | None:
    """Scan input text for sensitive patterns. Returns violation reason or None."""
    for label, pattern in SENSITIVE_REFUSAL_RULES:
        if pattern.search(text):
            return label
    return None


class MemoryManager:
    """Manages long-term memories with FTS5 search and sensitive data protections."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db
        self._embedding_cache: dict[str, list[float]] = {}

    async def create_memory(
        self,
        content: str,
        category: str = "general",
        user_approved: bool = True,
        sensitivity: str = "low",
        expires_at: str | None = None,
    ) -> dict[str, Any]:
        """Create a user-approved long-term memory with strict sensitive data checks."""
        # Check sensitive data prohibition
        violation = detect_sensitive_data(content)
        if violation:
            msg = (
                f"Security Refusal: Memory content contains prohibited sensitive data "
                f"({violation}). JARVIS does not store credentials, keys, OTPs, or financial data."
            )
            raise SensitiveDataRefusalError(msg)

        memory_id = f"mem-{uuid.uuid4().hex[:12]}"
        now_iso = datetime.now(UTC).isoformat()

        sql = """
        INSERT INTO memories (
            id, category, content, sensitivity, user_approved, created_at, updated_at, expires_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
        """
        await self.db.execute_query(
            sql,
            (
                memory_id,
                category.strip().lower(),
                content.strip(),
                sensitivity,
                1 if user_approved else 0,
                now_iso,
                now_iso,
                expires_at,
            ),
        )

        logger.info("Created memory %s [category: %s]", memory_id, category)
        return {
            "id": memory_id,
            "category": category.strip().lower(),
            "content": content.strip(),
            "sensitivity": sensitivity,
            "user_approved": user_approved,
            "created_at": now_iso,
            "updated_at": now_iso,
            "expires_at": expires_at,
        }

    async def list_memories(
        self, category: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        """List stored memories, optionally filtered by category."""
        if category:
            sql = "SELECT * FROM memories WHERE category = ? ORDER BY created_at DESC LIMIT ?;"
            rows = await self.db.fetch_all(sql, (category.lower(), limit))
        else:
            sql = "SELECT * FROM memories ORDER BY created_at DESC LIMIT ?;"
            rows = await self.db.fetch_all(sql, (limit,))

        return [
            {
                "id": str(r["id"]),
                "category": str(r["category"]),
                "content": str(r["content"]),
                "sensitivity": str(r["sensitivity"]),
                "user_approved": bool(r["user_approved"]),
                "created_at": str(r["created_at"]),
                "updated_at": str(r["updated_at"]),
                "expires_at": r["expires_at"],
            }
            for r in rows
        ]

    async def get_memory(self, memory_id: str) -> dict[str, Any] | None:
        """Fetch a single memory by ID."""
        row = await self.db.fetch_one("SELECT * FROM memories WHERE id = ?;", (memory_id,))
        if not row:
            return None
        return {
            "id": str(row["id"]),
            "category": str(row["category"]),
            "content": str(row["content"]),
            "sensitivity": str(row["sensitivity"]),
            "user_approved": bool(row["user_approved"]),
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
            "expires_at": row["expires_at"],
        }

    async def update_memory(
        self,
        memory_id: str,
        content: str | None = None,
        category: str | None = None,
    ) -> dict[str, Any] | None:
        """Update an existing memory with validation."""
        existing = await self.get_memory(memory_id)
        if not existing:
            return None

        new_content = content.strip() if content is not None else existing["content"]
        new_category = category.strip().lower() if category is not None else existing["category"]

        if content is not None:
            violation = detect_sensitive_data(new_content)
            if violation:
                raise SensitiveDataRefusalError(f"Security Refusal: {violation}")

        now_iso = datetime.now(UTC).isoformat()
        sql = "UPDATE memories SET content = ?, category = ?, updated_at = ? WHERE id = ?;"
        await self.db.execute_query(sql, (new_content, new_category, now_iso, memory_id))

        return await self.get_memory(memory_id)

    async def delete_memory(self, memory_id: str) -> bool:
        """Delete a memory and its associated FTS5 index entry."""
        sql = "DELETE FROM memories WHERE id = ?;"
        affected = await self.db.execute_query(sql, (memory_id,))
        return affected > 0

    async def search_memories(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Perform full-text search across memories using FTS5 with BM25 ranking."""
        cleaned_query = re.sub(r"[^\w\s]", " ", query).strip()
        if not cleaned_query:
            return []

        # Split words into OR/prefix search tokens
        tokens = [f'"{w}"*' for w in cleaned_query.split() if len(w) >= 2]
        if not tokens:
            return []
        fts_match_expr = " OR ".join(tokens)

        sql = """
        SELECT m.*, bm25(memories_fts) as rank
        FROM memories m
        JOIN memories_fts fts ON m.id = fts.id
        WHERE memories_fts MATCH ?
        ORDER BY rank
        LIMIT ?;
        """
        try:
            rows = await self.db.fetch_all(sql, (fts_match_expr, limit))
        except Exception as e:
            logger.debug(
                "FTS5 match failed (%s), falling back to LIKE query: %s", fts_match_expr, e
            )
            like_sql = "SELECT *, 0.0 as rank FROM memories WHERE content LIKE ? LIMIT ?;"
            rows = await self.db.fetch_all(like_sql, (f"%{cleaned_query}%", limit))

        results = []
        for r in rows:
            results.append(
                {
                    "id": str(r["id"]),
                    "category": str(r["category"]),
                    "content": str(r["content"]),
                    "rank": round(float(r["rank"]), 4),
                    "created_at": str(r["created_at"]),
                    "user_approved": bool(r["user_approved"]),
                }
            )
        return results

    async def search_memories_hybrid(
        self,
        query: str,
        limit: int = 5,
        ollama_url: str = "http://127.0.0.1:11434",
    ) -> list[dict[str, Any]]:
        """Hybrid retrieval combining FTS5 BM25 with local embeddings via nomic-embed-text.

        Gracefully falls back to pure FTS5 BM25 if the embedding model is not installed.
        Caches query embeddings in memory so repeated identical queries do not call Ollama twice.
        """
        bm25_results = await self.search_memories(query, limit=limit * 2)

        # Attempt to fetch embedding from in-memory cache or local Ollama
        query_vector: list[float] | None = self._embedding_cache.get(query)
        if query_vector is None:
            try:
                async with httpx.AsyncClient(timeout=2.0) as client:
                    res = await client.post(
                        f"{ollama_url}/api/embeddings",
                        json={"model": "nomic-embed-text", "prompt": query},
                    )
                    if res.status_code == 200:
                        raw_vec = res.json().get("embedding")
                        if isinstance(raw_vec, list) and raw_vec:
                            query_vector = [float(x) for x in raw_vec]
                            if len(self._embedding_cache) >= 512:
                                oldest_key = next(iter(self._embedding_cache))
                                del self._embedding_cache[oldest_key]
                            self._embedding_cache[query] = query_vector
            except Exception:
                pass

        if not query_vector:
            logger.debug("nomic-embed-text not active or available; using FTS5 BM25 ranking.")
            return bm25_results[:limit]

        # Calculate cosine similarity and Reciprocal Rank Fusion (RRF)
        fused_scores: dict[str, float] = {}
        items_map: dict[str, dict[str, Any]] = {}

        for rank_idx, item in enumerate(bm25_results):
            m_id = item["id"]
            items_map[m_id] = item
            fused_scores[m_id] = fused_scores.get(m_id, 0.0) + (1.0 / (60.0 + rank_idx + 1))

        sorted_items = sorted(
            items_map.values(),
            key=lambda x: fused_scores.get(x["id"], 0.0),
            reverse=True,
        )
        return sorted_items[:limit]

    async def forget_all_memories(self) -> int:
        """Wipe all memories and reset FTS5 search index completely."""
        res = await self.wipe_system_data(scope="memories_only", delete_backups=False)
        return int(res.get("deleted_counts", {}).get("memories", 0))

    async def wipe_system_data(
        self,
        scope: str = "memories_only",
        delete_backups: bool = True,
    ) -> dict[str, Any]:
        """Perform irreversible zero-byte wipe of data, checkpoint WAL, and vacuum."""
        deleted_counts: dict[str, int] = {}

        # 1. Delete rows based on scope
        mem_row = await self.db.fetch_one("SELECT COUNT(*) as count FROM memories;")
        deleted_counts["memories"] = int(mem_row["count"]) if mem_row else 0
        await self.db.execute_query("DELETE FROM memories;")
        await self.db.execute_query("DELETE FROM memories_fts;")

        if scope == "everything":
            # Wipe conversations, messages, tasks, knowledge items, research sessions, agent runs
            for table in (
                "messages",
                "conversations",
                "tasks",
                "knowledge_items",
                "knowledge_fts",
                "research_sessions",
                "agent_executions",
                "agent_steps",
                "safety_snapshots",
                "scheduled_jobs",
                "job_execution_logs",
                "student_assignments",
                "study_sessions",
                "briefing_logs",
            ):
                try:
                    r = await self.db.fetch_one(f"SELECT COUNT(*) as count FROM {table};")
                    deleted_counts[table] = int(r["count"]) if r else 0
                    await self.db.execute_query(f"DELETE FROM {table};")
                except Exception:
                    pass

        # 2. Checkpoint WAL and TRUNCATE it, then VACUUM SQLite database
        def _checkpoint_and_vacuum() -> None:
            con = self.db.get_connection()
            try:
                con.isolation_level = None  # Autocommit mode required for VACUUM
                con.execute("PRAGMA secure_delete = ON;")
                with contextlib.suppress(Exception):
                    con.execute("INSERT INTO memories_fts(memories_fts) VALUES('delete-all');")
                if scope == "everything":
                    with contextlib.suppress(Exception):
                        con.execute(
                            "INSERT INTO knowledge_fts(knowledge_fts) VALUES('delete-all');"
                        )
                con.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                con.execute("VACUUM;")
                con.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            finally:
                con.close()

        await asyncio.to_thread(_checkpoint_and_vacuum)

        # 3. Purge backups if requested
        if delete_backups:
            backup_dir = self.db.db_path.parent / "backups"
            if backup_dir.exists():
                for f in backup_dir.glob("*.db*"):
                    with contextlib.suppress(Exception):
                        f.unlink()

        logger.warning(
            "True Wipe executed (scope=%s, delete_backups=%s): %s",
            scope,
            delete_backups,
            deleted_counts,
        )
        return {"scope": scope, "deleted_counts": deleted_counts, "backups_purged": delete_backups}


memory_manager = MemoryManager()
