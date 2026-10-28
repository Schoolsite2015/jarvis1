"""Long-term memory store with FTS5 retrieval, sensitive data refusal, and explainability."""

import asyncio
import contextlib
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from backend.core.logging import get_logger
from backend.storage.database import DatabaseManager, db
from backend.storage.personal import mutate_record

logger = get_logger("storage.memories")

# Prohibited sensitive data patterns (Passwords, Keys, Tokens, OTPs, Cards, IDs)
SENSITIVE_REFUSAL_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("Private numeric identifier", re.compile(r"\b(?:\d[ -]?){10,16}\b")),
    ("Sensitive personal field", re.compile(r"\b(?:password|passwd|pwd|secret[_ ]?key|api[_ ]?key|phone|mobile|aadhaar|address|pin)\s*(?:number\s*)?(?:[:=]|\bis\b)\s*\S+", re.IGNORECASE)),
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
        re.compile(r"\b(?:\d{12}|\d{4}\s\d{4}\s\d{4}|\d{3}-\d{2}-\d{4}|[A-Z]{5}[0-9]{4}[A-Z])\b"),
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



def validate_memory(content: str, category: str) -> None:
    if detect_sensitive_data(content) or category.strip().lower() in {"private", "vault", "credentials", "identity", "address", "phone"}:
        raise SensitiveDataRefusalError("Sensitive information must be entered directly in the separate Private Vault HUD; ordinary memory refuses it")
    if not 1 <= len(content.strip()) <= 1000 or not 1 <= len(category.strip()) <= 50:
        raise ValueError("Memory requires 1–1000 content characters and a 1–50 character category")


def normalize_expiry(value: str | None) -> str | None:
    if value is None:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Memory expiry must include a timezone")
    return parsed.astimezone(UTC).isoformat()


def recallable(record: dict[str, Any]) -> bool:
    if record["category"].lower() in {"private", "vault", "credentials", "identity", "address", "phone"}:
        return False
    if detect_sensitive_data(record["content"]) or record["sensitivity"] not in ("low", "safe"):
        return False
    try:
        expiry = normalize_expiry(record["expires_at"])
        return expiry is None or expiry > datetime.now(UTC).isoformat()
    except (ValueError, TypeError):
        return False


class MemoryManager:
    """User-selected facts with bounded retrieval, retention, and atomic revision snapshots."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db

    @staticmethod
    def _serialize(row: dict[str, Any]) -> dict[str, Any]:
        return dict(row, user_approved=bool(row["user_approved"]))

    async def create_memory(self, content: str, category: str = "general", user_approved: bool = True,
                            sensitivity: str = "low", expires_at: str | None = None) -> dict[str, Any]:
        validate_memory(content, category)
        now = datetime.now(UTC).isoformat()
        record_id = f"mem-{uuid.uuid4().hex[:12]}"
        await mutate_record(self.db, "memories", record_id, "create", {
            "content": content.strip(), "category": category.strip().lower(), "sensitivity": sensitivity,
            "user_approved": int(user_approved), "expires_at": normalize_expiry(expires_at),
            "created_at": now, "updated_at": now,
        })
        result = await self.get_memory(record_id)
        assert result is not None
        return result

    async def list_memories(self, category: str | None = None, limit: int = 50,
                            include_archived: bool = False) -> list[dict[str, Any]]:
        rows = await self.db.fetch_all(
            "SELECT * FROM memories WHERE (? IS NULL OR category=?) AND (? OR archived_at IS NULL) "
            "ORDER BY updated_at DESC LIMIT ?",
            (category.lower() if category else None, category.lower() if category else None,
             include_archived, min(100, max(1, limit))),
        )
        return [self._serialize(row) for row in rows]

    async def get_memory(self, memory_id: str) -> dict[str, Any] | None:
        row = await self.db.fetch_one("SELECT * FROM memories WHERE id=?", (memory_id,))
        return self._serialize(row) if row else None

    async def update_memory(self, memory_id: str, content: str | None = None, category: str | None = None,
                            expires_at: str | None = None, clear_expiry: bool = False,
                            archived: bool | None = None, user_approved: bool | None = None) -> dict[str, Any] | None:
        existing = await self.get_memory(memory_id)
        if not existing:
            return None
        new_content = content.strip() if content is not None else existing["content"]
        new_category = category.strip().lower() if category is not None else existing["category"]
        if archived is not True:
            validate_memory(new_content, new_category)
        now = datetime.now(UTC).isoformat()
        values: dict[str, Any] = {"content": new_content, "category": new_category, "updated_at": now}
        if expires_at is not None or clear_expiry:
            values["expires_at"] = normalize_expiry(expires_at)
        if archived is not None:
            values["archived_at"] = now if archived else None
        if user_approved is not None:
            values["user_approved"] = int(user_approved)
        await mutate_record(self.db, "memories", memory_id, "update", values)
        return await self.get_memory(memory_id)

    async def delete_memory(self, memory_id: str) -> bool:
        """Archive reversibly; archived facts are excluded from all model retrieval."""
        return await self.update_memory(memory_id, archived=True) is not None

    async def search_memories(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        stopwords = {"what", "where", "which", "when", "please", "remember", "about", "that", "this", "the", "and", "are", "you", "your", "my", "me", "is", "of", "to", "in", "do", "have", "saved", "with", "for"}
        tokens = [word for word in re.sub(r"[^\w\s]", " ", query).split() if len(word) >= 2 and word.lower() not in stopwords][:12]
        if not tokens:
            return []
        match = " OR ".join(f'"{word}"*' for word in tokens)
        sql = """SELECT m.*, bm25(memories_fts) AS rank FROM memories m
                 JOIN memories_fts f ON m.id=f.id WHERE memories_fts MATCH ?
                 AND m.user_approved=1 AND m.archived_at IS NULL
                 AND (m.expires_at IS NULL OR m.expires_at>?) ORDER BY rank LIMIT ?"""
        rows = await self.db.fetch_all(sql, (match, datetime.now(UTC).isoformat(), min(5, max(1, limit))))
        # Defend retrieval against legacy sensitive records created before current validation.
        return [dict(self._serialize(row), rank=round(float(row["rank"]), 4)) for row in rows if recallable(row)]

    async def search_memories_hybrid(self, query: str, limit: int = 5,
                                     ollama_url: str = "http://127.0.0.1:11434") -> list[dict[str, Any]]:
        """Compatibility entry point: local FTS5 only. Embedding ranking is unavailable."""
        return await self.search_memories(query, limit)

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

        if scope == "everything":
            from backend.vault.service import vault

            vault.revoke()  # Encrypted vault is explicitly outside the general-data wipe.
            from backend.forms.handoff import form_handoffs
            from backend.forms.review import form_reviews

            stopped = await form_handoffs.stop()
            if stopped["status"] != "stopped":
                raise RuntimeError("Sandbox stop is unconfirmed; full-data wipe was not started")
            form_handoffs.plans.clear()
            form_reviews.inspections.clear()

        # 1. Delete rows based on scope
        mem_row = await self.db.fetch_one("SELECT COUNT(*) as count FROM memories;")
        deleted_counts["memories"] = int(mem_row["count"]) if mem_row else 0
        await self.db.execute_query("DELETE FROM memories;")
        await self.db.execute_query("DELETE FROM memories_fts;")
        await self.db.execute_query("DELETE FROM personal_revisions WHERE resource='memories';")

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
                "form_handoffs",
                "form_reviews",
                "operator_command_receipts",
                "library_chunks",
                "library_index",
                "library_fts",
                "document_library",
                "personal_revisions",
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
