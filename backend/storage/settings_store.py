"""Persistent settings store."""

from datetime import UTC, datetime

from backend.storage.database import DatabaseManager, db


class SettingsStore:
    """Key-value persistent store in SQLite."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db

    async def get(self, key: str, default: str | None = None) -> str | None:
        """Fetch a setting value."""
        row = await self.db.fetch_one("SELECT value FROM settings WHERE key = ?;", (key,))
        return str(row["value"]) if row else default

    async def set(self, key: str, value: str) -> None:
        """Upsert a setting value."""
        now_iso = datetime.now(UTC).isoformat()
        sql = """
        INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at;
        """
        await self.db.execute_query(sql, (key, value, now_iso))

    async def set_many(self, values: dict[str, str]) -> None:
        """Commit related preferences in one SQLite transaction."""
        now_iso = datetime.now(UTC).isoformat()
        await self.db.execute_many(
            "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at;",
            [(key, value, now_iso) for key, value in values.items()],
        )

    async def get_many(self, keys: list[str]) -> dict[str, str]:
        """Read only the requested preferences, from one database snapshot."""
        if not keys:
            return {}
        placeholders = ",".join("?" for _ in keys)
        rows = await self.db.fetch_all(f"SELECT key, value FROM settings WHERE key IN ({placeholders});", tuple(keys))
        return {str(row["key"]): str(row["value"]) for row in rows}

    async def get_all(self) -> dict[str, str]:
        """Fetch all stored key-value pairs."""
        rows = await self.db.fetch_all("SELECT key, value FROM settings;")
        return {str(r["key"]): str(r["value"]) for r in rows}


settings_store = SettingsStore()
