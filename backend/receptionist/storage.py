"""Availability, immediate Call Brief, provider config, and consented summary retention."""

import json
import math
import time
from typing import Any

from backend.core.config import get_settings
from backend.receptionist.brief import CallBrief
from backend.storage.database import DatabaseManager

STATES = {"unknown", "available", "busy", "meeting", "studying", "sleeping", "away", "custom"}
VALID_PROVIDERS = {"gemini_live", "local_offline"}
DEFAULT_GEMINI_MODEL = "gemini-3.8-live"
DEFAULT_VOICE_NAME = "Kore"
DEFAULT_API_VERSION = "v1beta"


class ReceptionStore:
    def __init__(self, database: DatabaseManager | None = None) -> None:
        self.db = database or DatabaseManager(
            get_settings().paths.data_dir / "receptionist.sqlite3", auto_migrate=False
        )
        self._initialized_db_id: int | None = None

    async def initialize(self) -> None:
        if self._initialized_db_id == id(self.db):
            return
        await self.db.execute_query(
            "CREATE TABLE IF NOT EXISTS availability (id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL, until_at REAL, note TEXT NOT NULL)"
        )
        await self.db.execute_query("""CREATE TABLE IF NOT EXISTS call_summaries (
            id TEXT PRIMARY KEY, started_at REAL NOT NULL, ended_at REAL NOT NULL,
            transport TEXT NOT NULL, summary TEXT NOT NULL, expires_at REAL NOT NULL)""")
        await self.db.execute_query(
            "CREATE TABLE IF NOT EXISTS call_brief (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL, updated_at REAL NOT NULL)"
        )
        await self.db.execute_query(
            "CREATE TABLE IF NOT EXISTS provider_config (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL, updated_at REAL NOT NULL)"
        )
        self._initialized_db_id = id(self.db)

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

    async def get_brief(self) -> CallBrief:
        await self.initialize()
        row = await self.db.fetch_one("SELECT data FROM call_brief WHERE id=1")
        if not row:
            return CallBrief().normalized()
        try:
            payload = json.loads(str(row["data"]))
            brief = CallBrief(**payload).normalized()
            if brief.until_at is not None and brief.until_at <= time.time():
                return brief.model_copy(
                    update={"availability_status": "unknown", "until_when": "", "until_at": None}
                )
            return brief
        except Exception:
            return CallBrief().normalized()

    async def set_brief(self, brief: CallBrief) -> CallBrief:
        normalized = brief.normalized().model_copy(update={"updated_at": time.time()})
        await self.initialize()
        await self.db.execute_query(
            "INSERT INTO call_brief (id,data,updated_at) VALUES (1,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data,updated_at=excluded.updated_at",
            (normalized.model_dump_json(), normalized.updated_at),
        )
        return normalized

    async def get_provider_config(self) -> dict[str, Any]:
        await self.initialize()
        row = await self.db.fetch_one("SELECT data FROM provider_config WHERE id=1")
        defaults = {
            "provider": "gemini_live",
            "model": DEFAULT_GEMINI_MODEL,
            "voice_name": DEFAULT_VOICE_NAME,
            "api_version": DEFAULT_API_VERSION,
        }
        if not row:
            return defaults
        try:
            saved = json.loads(str(row["data"]))
            provider = str(saved.get("provider", "gemini_live"))
            if provider not in VALID_PROVIDERS:
                provider = "gemini_live"
            model = str(saved.get("model") or DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
            voice_name = (
                str(saved.get("voice_name") or DEFAULT_VOICE_NAME).strip() or DEFAULT_VOICE_NAME
            )
            api_version = (
                str(saved.get("api_version") or DEFAULT_API_VERSION).strip() or DEFAULT_API_VERSION
            )
            return {
                "provider": provider,
                "model": model,
                "voice_name": voice_name,
                "api_version": api_version,
            }
        except Exception:
            return defaults

    async def set_provider_config(
        self,
        *,
        provider: str,
        model: str,
        voice_name: str = DEFAULT_VOICE_NAME,
        api_version: str = DEFAULT_API_VERSION,
    ) -> dict[str, Any]:
        if provider not in VALID_PROVIDERS:
            raise ValueError(f"Unsupported voice provider: {provider}")
        clean_model = model.strip()
        if not clean_model or len(clean_model) > 128 or any(ch.isspace() for ch in clean_model):
            raise ValueError("Model name must be a non-empty identifier without spaces")
        clean_voice = voice_name.strip()[:64] or DEFAULT_VOICE_NAME
        clean_ver = api_version.strip()[:24] or DEFAULT_API_VERSION
        payload = {
            "provider": provider,
            "model": clean_model,
            "voice_name": clean_voice,
            "api_version": clean_ver,
        }
        await self.initialize()
        await self.db.execute_query(
            "INSERT INTO provider_config (id,data,updated_at) VALUES (1,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data,updated_at=excluded.updated_at",
            (json.dumps(payload), time.time()),
        )
        return payload

    async def save_summary(
        self,
        identifier: str,
        started_at: float,
        summary: dict[str, Any],
        transport: str | None = None,
    ) -> None:
        await self.initialize()
        resolved_transport = transport or (
            "gemini_live_controlled_pcm"
            if summary.get("provider") == "gemini_live"
            else "controlled_websocket_pcm"
        )
        await self.db.execute_query(
            "INSERT OR IGNORE INTO call_summaries VALUES (?,?,?,?,?,?)",
            (
                identifier,
                started_at,
                time.time(),
                resolved_transport,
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
