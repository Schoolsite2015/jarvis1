"""Versioned schema migration runner for JARVIS SQLite database."""

from datetime import UTC, datetime
from typing import Any

from backend.core.logging import get_logger
from backend.storage.database import DatabaseManager

logger = get_logger("storage.migrations")

MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        "0001_initial_schema",
        [
            # 1. Conversations & Messages
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                sender TEXT NOT NULL,
                text TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                is_streaming INTEGER NOT NULL DEFAULT 0
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id);",
            # 2. Long-Term Memories & FTS5 Search
            """
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL DEFAULT 'general',
                content TEXT NOT NULL,
                sensitivity TEXT NOT NULL DEFAULT 'low',
                user_approved INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                expires_at TEXT
            );
            """,
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                id UNINDEXED,
                content,
                category
            );
            """,
            """
            CREATE TRIGGER IF NOT EXISTS trg_memories_ai AFTER INSERT ON memories BEGIN
                INSERT INTO memories_fts (id, content, category)
                VALUES (new.id, new.content, new.category);
            END;
            """,
            """
            CREATE TRIGGER IF NOT EXISTS trg_memories_ad AFTER DELETE ON memories BEGIN
                DELETE FROM memories_fts WHERE id = old.id;
            END;
            """,
            """
            CREATE TRIGGER IF NOT EXISTS trg_memories_au AFTER UPDATE ON memories BEGIN
                DELETE FROM memories_fts WHERE id = old.id;
                INSERT INTO memories_fts (id, content, category)
                VALUES (new.id, new.content, new.category);
            END;
            """,
            # 3. Tasks & Routines
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                priority TEXT NOT NULL DEFAULT 'medium',
                tier TEXT NOT NULL DEFAULT 'T1',
                due_at TEXT,
                reminder_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);",
            # 4. Audit Log Trail
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id TEXT PRIMARY KEY,
                tier TEXT NOT NULL,
                action TEXT NOT NULL,
                status TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                caller TEXT NOT NULL DEFAULT 'user',
                timestamp TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_logs(timestamp);",
            # 5. User Settings & State
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """,
        ],
    )
]


class MigrationRunner:
    """Manages tracking and applying versioned SQL migrations."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db = db_manager

    async def init_migration_table(self) -> None:
        """Create schema_migrations tracker table if not present."""
        sql = """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );
        """
        await self.db.execute_query(sql)

    async def get_applied_versions(self) -> set[int]:
        """Return the set of migration versions already applied."""
        rows = await self.db.fetch_all("SELECT version FROM schema_migrations ORDER BY version;")
        return {int(row["version"]) for row in rows}

    async def run_migrations(self) -> list[str]:
        """Apply all pending migrations in sequence."""
        await self.init_migration_table()
        applied = await self.get_applied_versions()
        applied_now: list[str] = []

        for version, name, statements in MIGRATIONS:
            if version in applied:
                continue

            logger.info("Applying migration %04d: %s...", version, name)
            for stmt in statements:
                cleaned = stmt.strip()
                if cleaned:
                    await self.db.execute_query(cleaned)

            now_iso = datetime.now(UTC).isoformat()
            await self.db.execute_query(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?);",
                (version, name, now_iso),
            )
            applied_now.append(f"{version:04d}_{name}")
            logger.info("Migration %04d: %s applied successfully.", version, name)

        return applied_now


def ensure_schema_sync(con: Any) -> None:
    """Synchronously verify and initialize schema tables on first connection."""
    cur = con.cursor()
    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations';"
    )
    if not cur.fetchone():
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            );
            """
        )
        for version, name, statements in MIGRATIONS:
            for stmt in statements:
                cleaned = stmt.strip()
                if cleaned:
                    cur.execute(cleaned)
            now_iso = datetime.now(UTC).isoformat()
            cur.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?);",
                (version, name, now_iso),
            )
        con.commit()
