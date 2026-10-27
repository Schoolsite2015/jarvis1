"""Revocable chat-only device credentials; all transport remains on loopback."""

import asyncio
import hashlib
import secrets
import sqlite3
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from backend.core.config import get_settings
from backend.storage.database import DatabaseManager


class CompanionService:
    def __init__(self, database: DatabaseManager | None = None) -> None:
        self.db = database or DatabaseManager(get_settings().paths.data_dir / "companion.sqlite3", auto_migrate=False)
        self.pairing: dict[str, Any] | None = None
        self.lock = asyncio.Lock()
        self.active: dict[asyncio.Task[Any], str] = {}

    async def initialize(self) -> None:
        await self.db.execute_query("""CREATE TABLE IF NOT EXISTS companion_devices (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL, revoked_at TEXT)""")
        columns = await self.db.fetch_all("PRAGMA table_info(companion_devices)")
        if "scopes" not in {column["name"] for column in columns}:
            try:
                await self.db.create_backup()
                await self.db.execute_query("ALTER TABLE companion_devices ADD COLUMN scopes TEXT NOT NULL DEFAULT 'chat_only'")
            except sqlite3.OperationalError:
                if "scopes" not in {column["name"] for column in await self.db.fetch_all("PRAGMA table_info(companion_devices)")}:
                    raise

    def issue_code(self, name: str) -> str:
        code = f"{secrets.randbelow(1000000):06d}"
        self.pairing = {"hash": self.digest(code), "name": name, "expires": time.monotonic() + 120, "failures": 0}
        return code

    @staticmethod
    def digest(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def valid_code(self, token: str) -> bool:
        grant = self.pairing
        return bool(grant and grant["failures"] < 5 and grant["expires"] > time.monotonic()
                    and secrets.compare_digest(grant["hash"], self.digest(token)))

    def check_code_attempt(self, token: str) -> bool:
        valid = self.valid_code(token)
        if not valid and self.pairing:
            self.pairing["failures"] += 1
        return valid

    async def enroll(self, code: str) -> dict[str, str]:
        async with self.lock:
            if not self.valid_code(code):
                raise PermissionError("Pairing code expired or already used")
            assert self.pairing is not None
            await self.initialize()
            await self.db.create_backup()
            token = "jarvis-device-" + secrets.token_urlsafe(32)
            identifier = str(uuid.uuid4())
            name = str(self.pairing["name"])
            await self.db.execute_query(
                "INSERT INTO companion_devices (id,name,token_hash,created_at) VALUES (?,?,?,?)",
                (identifier, name, self.digest(token), datetime.now(UTC).isoformat()))
            self.pairing = None
            return {"device_id": identifier, "name": name, "token": token, "scope": "chat_only"}

    async def authenticate(self, token: str) -> dict[str, Any] | None:
        if not token.startswith("jarvis-device-") or len(token) > 128:
            return None
        await self.initialize()
        return await self.db.fetch_one(
            "SELECT id,name,scopes FROM companion_devices WHERE token_hash=? AND revoked_at IS NULL", (self.digest(token),))

    async def devices(self) -> list[dict[str, Any]]:
        await self.initialize()
        return await self.db.fetch_all("SELECT id,name,created_at,revoked_at,scopes FROM companion_devices ORDER BY created_at DESC")

    async def grant_receptionist(self, identifier: str) -> None:
        await self.initialize()
        await self.db.create_backup()
        await self.db.execute_query("UPDATE companion_devices SET scopes='chat_only,receptionist' WHERE id=? AND revoked_at IS NULL", (identifier,))

    async def revoke(self, identifier: str) -> None:
        await self.initialize()
        await self.db.create_backup()
        await self.db.execute_query("UPDATE companion_devices SET revoked_at=? WHERE id=? AND revoked_at IS NULL",
                                    (datetime.now(UTC).isoformat(), identifier))
        await self.cancel_all(identifier)

    async def cancel_all(self, identifier: str | None = None) -> None:
        tasks = [task for task, device in list(self.active.items())
                 if (identifier is None or device == identifier) and task is not asyncio.current_task()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


companion_service = CompanionService()
