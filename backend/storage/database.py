"""SQLite database connection and thread-safe async access layer with WAL mode."""

import asyncio
import os
import sqlite3
import tempfile
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend.core.config import get_settings
from backend.core.logging import get_logger

logger = get_logger("storage.database")


class DatabaseManager:
    """Manages SQLite connections, pragmas, backups, and async execution."""

    def __init__(self, db_path: Path | None = None, auto_migrate: bool = True) -> None:
        self.settings = get_settings()
        self.db_path = db_path or (self.settings.paths.data_dir / "jarvis.db")
        self.auto_migrate = auto_migrate
        self._ensure_dirs()
        self._schema_initialized = False

    def _ensure_dirs(self) -> None:
        """Ensure data and backup directories exist."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        backup_dir = self.db_path.parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)

    def get_connection(self) -> sqlite3.Connection:
        """Create and configure a synchronous SQLite connection."""
        con = sqlite3.connect(
            str(self.db_path),
            timeout=10.0,
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
        )
        con.row_factory = sqlite3.Row
        # Configure robust local-first pragmas
        con.execute("PRAGMA journal_mode = WAL;")
        con.execute("PRAGMA foreign_keys = ON;")
        con.execute("PRAGMA busy_timeout = 5000;")
        con.execute("PRAGMA synchronous = NORMAL;")
        con.execute("PRAGMA secure_delete = ON;")

        if self.auto_migrate and not self._schema_initialized:
            self._schema_initialized = True
            from backend.storage.migrations import ensure_schema_sync

            ensure_schema_sync(con)

        return con

    @asynccontextmanager
    async def connect(self) -> AsyncGenerator[sqlite3.Connection, None]:
        """Async context manager yielding a thread-safe SQLite connection."""
        con = await asyncio.to_thread(self.get_connection)
        try:
            yield con
        finally:
            await asyncio.to_thread(con.close)

    async def execute_query(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        """Execute a write/mutation query and return the last row ID or affected rows."""

        def _run() -> int:
            with self.get_connection() as con:
                cursor = con.execute(sql, params)
                con.commit()
                return cursor.lastrowid or cursor.rowcount

        return await asyncio.to_thread(_run)

    async def execute_many(self, sql: str, seq_of_params: list[tuple[Any, ...]]) -> int:
        """Execute a batch mutation."""

        def _run() -> int:
            with self.get_connection() as con:
                cursor = con.executemany(sql, seq_of_params)
                con.commit()
                return cursor.rowcount

        return await asyncio.to_thread(_run)

    async def fetch_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        """Execute a read query and return all rows as dictionaries."""

        def _run() -> list[dict[str, Any]]:
            with self.get_connection() as con:
                cursor = con.execute(sql, params)
                return [dict(row) for row in cursor.fetchall()]

        return await asyncio.to_thread(_run)

    async def fetch_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        """Execute a read query and return a single row dictionary or None."""

        def _run() -> dict[str, Any] | None:
            with self.get_connection() as con:
                cursor = con.execute(sql, params)
                row = cursor.fetchone()
                return dict(row) if row is not None else None

        return await asyncio.to_thread(_run)

    async def fetch_val(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        """Execute a read query and return the first column value of the first row, or None."""

        def _run() -> Any:
            with self.get_connection() as con:
                cursor = con.execute(sql, params)
                row = cursor.fetchone()
                return row[0] if row is not None else None

        return await asyncio.to_thread(_run)

    async def create_backup(self) -> Path:
        """Perform an online, atomic SQLite snapshot backup to data/backups/."""

        def _run() -> Path:
            timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
            # Reserve a unique name atomically; repeated snapshots cannot overwrite backups.
            descriptor, filename = tempfile.mkstemp(
                prefix=f"jarvis_{timestamp}_", suffix=".db", dir=self.db_path.parent / "backups"
            )
            os.close(descriptor)
            backup_file = Path(filename)
            with (
                self.get_connection() as source,
                sqlite3.connect(str(backup_file)) as dest,
            ):
                source.backup(dest)
            logger.info("Database snapshot backup created: %s", backup_file)
            return backup_file

        return await asyncio.to_thread(_run)


db = DatabaseManager()
db_manager = db
