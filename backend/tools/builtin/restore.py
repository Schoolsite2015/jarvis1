"""File restoration through the same broker/executor used for other T2 actions."""

from pathlib import Path
from typing import Any

from backend.security.kill_switch import kill_switch
from backend.security.permissions import PermissionTier
from backend.storage.database import db_manager
from backend.tools.allowlist import SecurityValidationError, allowlist_manager
from backend.tools.base import BaseTool
from backend.tools.snapshots import snapshot_manager


class RestoreSnapshotTool(BaseTool):
    name = "restore_file_snapshot"
    description = "Restore an exact tracked file snapshot after preview, retaining the current file for rollback."
    tier = PermissionTier.T2
    parameters_schema = {"type": "object", "properties": {"snapshot_id": {"type": "string"}}, "required": ["snapshot_id"]}

    async def _metadata(self, snapshot_id: str) -> dict[str, Any]:
        row = await db_manager.fetch_one("SELECT * FROM safety_snapshots WHERE id=?", (snapshot_id,))
        if not row:
            raise FileNotFoundError("Snapshot unavailable")
        target = Path(row["source_path"])
        backup = Path(row["snapshot_path"])
        allowlist_manager.validate_folder_path(target.parent)
        for path in (target, backup, *target.parents, *backup.parents):
            if path.exists() and (path.is_symlink() or getattr(path.stat(), "st_file_attributes", 0) & 0x400):
                raise SecurityValidationError("Snapshot reparse points are prohibited")
        if not backup.resolve().is_relative_to(snapshot_manager.snapshots_dir):
            raise SecurityValidationError("Backup is outside the snapshot store")
        if not backup.is_file() or snapshot_manager._compute_hash(backup) != row["file_hash"]:
            raise SecurityValidationError("Snapshot backup is missing or its hash changed")
        return dict(row)

    async def dry_run(self, **kwargs: Any) -> dict[str, Any]:
        row = await self._metadata(str(kwargs["snapshot_id"]))
        return {"description": f"Restore snapshot {row['id']} to '{row['source_path']}'. Current content will be backed up first.",
                "path": row["source_path"], "snapshot_id": row["id"], "sha256": row["file_hash"]}

    async def execute(self, snapshot_id: str = "", **kwargs: Any) -> dict[str, Any]:
        row = await self._metadata(snapshot_id)
        if kill_switch.is_halted:
            raise RuntimeError("Emergency stop is active")
        target = Path(row["source_path"])
        if target.exists():
            await snapshot_manager.create_snapshot(target, "restore_preimage")
        if kill_switch.is_halted:
            raise RuntimeError("Emergency stop is active")
        result = await snapshot_manager.restore_snapshot(snapshot_id)
        result["verified"] = target.is_file() and snapshot_manager._compute_hash(target) == row["file_hash"]
        if not result["verified"]:
            raise RuntimeError("Restored file hash does not match the approved snapshot")
        return result
