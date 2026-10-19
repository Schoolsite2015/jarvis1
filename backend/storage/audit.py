"""Persistent append-only audit trail store."""

import uuid
from datetime import UTC, datetime
from typing import Any

from backend.core.logging import get_logger
from backend.storage.database import DatabaseManager, db

logger = get_logger("storage.audit")


class AuditManager:
    """Manages persistent audit trail records in SQLite."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db

    async def log_audit(
        self,
        tier: str,
        action: str,
        status: str,
        details: str = "",
        caller: str = "user",
    ) -> dict[str, Any]:
        """Record an immutable audit log entry."""
        log_id = f"audit-{int(datetime.now(UTC).timestamp() * 1000)}-{uuid.uuid4().hex[:4]}"
        now_iso = datetime.now(UTC).isoformat()

        sql = """
        INSERT INTO audit_logs (id, tier, action, status, details, caller, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?);
        """
        await self.db.execute_query(sql, (log_id, tier, action, status, details, caller, now_iso))
        return {
            "id": log_id,
            "tier": tier,
            "action": action,
            "status": status,
            "details": details,
            "caller": caller,
            "timestamp": now_iso,
        }

    async def get_audit_logs(self, limit: int = 100) -> list[dict[str, Any]]:
        """Retrieve recent audit logs in descending chronological order."""
        sql = "SELECT * FROM audit_logs ORDER BY timestamp DESC LIMIT ?;"
        rows = await self.db.fetch_all(sql, (limit,))
        return [
            {
                "id": str(r["id"]),
                "tier": str(r["tier"]),
                "action": str(r["action"]),
                "status": str(r["status"]),
                "details": str(r["details"]),
                "caller": str(r["caller"]),
                "timestamp": str(r["timestamp"]),
            }
            for r in rows
        ]


audit_manager = AuditManager()
