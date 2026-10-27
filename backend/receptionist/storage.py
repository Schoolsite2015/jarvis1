"""Availability and consented summary retention outside cloud-synced source folders."""

import json
import math
import time
from typing import Any

from backend.core.config import get_settings
from backend.storage.database import DatabaseManager

STATES = {"unknown", "available", "busy", "meeting", "studying", "sleeping", "away", "custom"}


class ReceptionStore:
    def __init__(self, database: DatabaseManager | None = None) -> None:
        self.db = database or DatabaseManager(
            get_settings().paths.data_dir / "receptionist.sqlite3", auto_migrate=False
        )

    async def initialize(self) -> None:
        await self.db.execute_query(
            "CREATE TABLE IF NOT EXISTS availability (id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL, until_at REAL, note TEXT NOT NULL)"
        )
        await self.db.execute_query("""CREATE TABLE IF NOT EXISTS call_summaries (
            id TEXT PRIMARY KEY, started_at REAL NOT NULL, ended_at REAL NOT NULL,
            transport TEXT NOT NULL, summary TEXT NOT NULL, expires_at REAL NOT NULL)""")

    async def availability(self) -> dict[str, Any]:
        await self.initialize()
        row = await self.db.fetch_one("SELECT state,until_at,note FROM availability WHERE id=1")
        if not row or (row["until_at"] is not None and row["until_at"] <= time.time()):
            return {"state": "unknown", "until_at": None, "note": "", "public_state": "unknown"}
        return dict(
            row,
            public_state="available"
            if row["state"] == "available"
            else "unknown"
            if row["state"] == "unknown"
            else "unavailable",
        )

    async def set_availability(
        self, state: str, until_at: float | None, note: str
    ) -> dict[str, Any]:
        if (
            state not in STATES
            or len(note) > 160
            or (
                until_at is not None
                and (
                    not math.isfinite(until_at) or not time.time() < until_at <= time.time() + 86400
                )
            )
        ):
            raise ValueError("Invalid state, expiry, or note")
        await self.initialize()
        await self.db.create_backup()
        await self.db.execute_query(
            "INSERT INTO availability (id,state,until_at,note) VALUES (1,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state,until_at=excluded.until_at,note=excluded.note",
            (state, until_at, note),
        )
        return await self.availability()

    async def save_summary(
        self, identifier: str, started_at: float, summary: dict[str, Any]
    ) -> None:
        await self.initialize()
        await self.db.execute_query(
            "INSERT OR IGNORE INTO call_summaries VALUES (?,?,?,?,?,?)",
            (
                identifier,
                started_at,
                time.time(),
                "controlled_websocket_pcm",
                json.dumps(summary, ensure_ascii=False),
                time.time() + 7 * 86400,
            ),
        )

    async def summaries(self) -> list[dict[str, Any]]:
        await self.initialize()
        rows = await self.db.fetch_all(
            "SELECT id,started_at,ended_at,transport,summary FROM call_summaries WHERE expires_at>? ORDER BY started_at DESC LIMIT 50",
            (time.time(),),
        )
        return [dict(row, summary=json.loads(row["summary"])) for row in rows]


reception_store = ReceptionStore()
