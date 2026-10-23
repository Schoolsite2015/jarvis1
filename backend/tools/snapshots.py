"""Pre-operation safety snapshots manager for reversible file modifications."""

import hashlib
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend.core.config import get_settings
from backend.core.logging import get_logger
from backend.storage.database import db_manager

logger = get_logger("tools.snapshots")


def get_default_snapshots_dir() -> Path:
    return get_settings().paths.data_dir / "snapshots"


class SnapshotManager:
    """Manages pre-operation file backups before any T2/T4 operations per Section 2.2."""

    def __init__(self, snapshots_dir: Path | str | None = None) -> None:
        self.snapshots_dir = Path(snapshots_dir or get_default_snapshots_dir()).resolve()
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _compute_hash(path: Path) -> str:
        """Compute SHA-256 hash of a file."""
        sha = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(65536):
                sha.update(chunk)
        return sha.hexdigest()

    async def create_snapshot(
        self,
        source_path: Path | str,
        action_type: str = "modify",
    ) -> dict[str, Any]:
        """Create a safety backup copy of a file before modifying or deleting it."""
        src = Path(source_path).resolve()
        if not src.exists() or not src.is_file():
            return {"status": "skipped", "reason": "Source file does not exist"}

        file_size = src.stat().st_size
        file_hash = self._compute_hash(src)

        snapshot_id = f"snap_{int(datetime.now(UTC).timestamp())}_{uuid.uuid4().hex[:8]}"
        safe_name = f"{snapshot_id}_{src.name}"
        destination = self.snapshots_dir / safe_name

        # Copy original content to snapshot store
        shutil.copy2(src, destination)

        created_at = datetime.now(UTC).isoformat()
        sql = """
        INSERT INTO safety_snapshots
        (id, source_path, snapshot_path, action_type, file_hash, file_size, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?);
        """
        await db_manager.execute_query(
            sql,
            (
                snapshot_id,
                str(src),
                str(destination),
                action_type,
                file_hash,
                file_size,
                created_at,
            ),
        )

        logger.info(
            "Created safety snapshot %s for %s (%d bytes)",
            snapshot_id,
            src.name,
            file_size,
        )

        return {
            "snapshot_id": snapshot_id,
            "source_path": str(src),
            "snapshot_path": str(destination),
            "file_size": file_size,
            "file_hash": file_hash,
            "action_type": action_type,
            "created_at": created_at,
        }

    async def restore_snapshot(self, snapshot_id: str) -> dict[str, Any]:
        """Roll back a file from its safety snapshot."""
        row = await db_manager.fetch_one(
            "SELECT * FROM safety_snapshots WHERE id = ?;",
            (snapshot_id,),
        )
        if not row:
            raise FileNotFoundError(f"Snapshot '{snapshot_id}' not found.")

        src = Path(row["source_path"])
        snap = Path(row["snapshot_path"])

        if not snap.exists():
            raise FileNotFoundError(f"Snapshot backup file '{snap}' is missing from disk.")

        # Ensure parent directory exists
        src.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(snap, src)

        now_iso = datetime.now(UTC).isoformat()
        await db_manager.execute_query(
            "UPDATE safety_snapshots SET restored_at = ? WHERE id = ?;",
            (now_iso, snapshot_id),
        )

        logger.info("Restored snapshot %s back to %s", snapshot_id, src)

        return {
            "snapshot_id": snapshot_id,
            "restored_path": str(src),
            "restored_at": now_iso,
            "status": "restored",
            "success": True,
        }

    async def list_snapshots(self, limit: int = 50) -> list[dict[str, Any]]:
        """List historical safety snapshots."""
        rows = await db_manager.fetch_all(
            "SELECT * FROM safety_snapshots ORDER BY created_at DESC LIMIT ?;",
            (limit,),
        )
        return [dict(r) for r in rows]


snapshot_manager = SnapshotManager()
