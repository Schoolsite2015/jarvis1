"""Safe, one-time runtime data migration out of cloud-synced repositories to LocalAppData."""

import hashlib
import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from backend.core.config import get_settings, is_onedrive_path
from backend.core.logging import get_logger

logger = get_logger("storage.migration_data")


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hash of a file."""
    sha = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            sha.update(chunk)
    return sha.hexdigest()


def check_sqlite_integrity(db_path: Path) -> tuple[bool, str]:
    """Run PRAGMA integrity_check on target SQLite database."""
    if not db_path.exists():
        return False, "Database file does not exist"
    try:
        con = sqlite3.connect(str(db_path))
        cursor = con.cursor()
        cursor.execute("PRAGMA integrity_check;")
        result = cursor.fetchall()
        con.close()
        if result and result[0][0] == "ok":
            return True, "ok"
        return False, str(result)
    except Exception as e:
        return False, str(e)


class DataMigrator:
    """Handles migration from repo-relative data/ and .jarvis/ to %LOCALAPPDATA%/JARVIS/data."""

    def __init__(
        self,
        source_repo_dir: Path | None = None,
        target_data_dir: Path | None = None,
    ) -> None:
        self.settings = get_settings()
        self.repo_dir = source_repo_dir or Path.cwd()
        self.target_data_dir = target_data_dir or self.settings.paths.data_dir
        self.source_data_dir = self.repo_dir / "data"
        self.source_jarvis_dir = self.repo_dir / ".jarvis"

    def check_onedrive_status(self) -> dict[str, Any]:
        """Detect if project directory or target data directory is inside OneDrive."""
        repo_in_onedrive = is_onedrive_path(self.repo_dir)
        data_in_onedrive = is_onedrive_path(self.target_data_dir)
        warning_msg = None
        if repo_in_onedrive or data_in_onedrive:
            warning_msg = (
                f"PROJECT / DATA IS INSIDE ONEDRIVE ({self.repo_dir}). "
                "Cloud syncing creates SQLite WAL lock errors, performance degradation, "
                "and cloud privacy leakage. Move project to C:\\dev\\jarvis."
            )
            logger.warning(warning_msg)
        return {
            "repo_in_onedrive": repo_in_onedrive,
            "data_in_onedrive": data_in_onedrive,
            "warning": warning_msg,
        }

    def migrate(self) -> dict[str, Any]:
        """Perform non-destructive copy with hash verification and SQLite integrity check."""
        self.target_data_dir.mkdir(parents=True, exist_ok=True)
        copied_files: list[dict[str, Any]] = []
        errors: list[str] = []

        # 1. Migrate repo/data files
        if (
            self.source_data_dir.exists()
            and self.source_data_dir.resolve() != self.target_data_dir.resolve()
        ):
            for root, _, files in os.walk(self.source_data_dir):
                rel_root = Path(root).relative_to(self.source_data_dir)
                dest_dir = self.target_data_dir / rel_root
                dest_dir.mkdir(parents=True, exist_ok=True)
                for f in files:
                    src_file = Path(root) / f
                    dst_file = dest_dir / f
                    try:
                        if (
                            not dst_file.exists()
                            or src_file.stat().st_mtime > dst_file.stat().st_mtime
                        ):
                            shutil.copy2(src_file, dst_file)
                            src_hash = compute_sha256(src_file)
                            dst_hash = compute_sha256(dst_file)
                            if src_hash != dst_hash:
                                errors.append(f"Hash mismatch on copy: {src_file} -> {dst_file}")
                            else:
                                copied_files.append(
                                    {"src": str(src_file), "dst": str(dst_file), "hash": dst_hash}
                                )
                    except Exception as e:
                        errors.append(f"Error copying {src_file}: {e}")

        # 2. Migrate repo/.jarvis/snapshots to target_data_dir/snapshots
        src_snapshots = self.source_jarvis_dir / "snapshots"
        dst_snapshots = self.target_data_dir / "snapshots"
        if src_snapshots.exists() and src_snapshots.resolve() != dst_snapshots.resolve():
            dst_snapshots.mkdir(parents=True, exist_ok=True)
            for snap_file in src_snapshots.glob("*"):
                if snap_file.is_file():
                    dst_file = dst_snapshots / snap_file.name
                    try:
                        if not dst_file.exists():
                            shutil.copy2(snap_file, dst_file)
                            src_hash = compute_sha256(snap_file)
                            dst_hash = compute_sha256(dst_file)
                            if src_hash != dst_hash:
                                errors.append(f"Hash mismatch for snapshot {snap_file.name}")
                            else:
                                copied_files.append(
                                    {"src": str(snap_file), "dst": str(dst_file), "hash": dst_hash}
                                )
                    except Exception as e:
                        errors.append(f"Error copying snapshot {snap_file}: {e}")

        # 3. Verify SQLite integrity
        target_db = self.target_data_dir / "jarvis.db"
        db_integrity_ok = True
        db_integrity_msg = "No database found yet"
        if target_db.exists():
            db_integrity_ok, db_integrity_msg = check_sqlite_integrity(target_db)

        onedrive_info = self.check_onedrive_status()

        summary = {
            "source_repo": str(self.repo_dir),
            "target_data_dir": str(self.target_data_dir),
            "copied_count": len(copied_files),
            "copied_files": copied_files,
            "errors": errors,
            "db_integrity_ok": db_integrity_ok,
            "db_integrity_msg": db_integrity_msg,
            "onedrive": onedrive_info,
            "source_files_preserved": True,
        }

        logger.info(
            "Data migration complete. Copied %d files to %s. DB Integrity: %s (%s). Source files preserved.",
            len(copied_files),
            self.target_data_dir,
            db_integrity_ok,
            db_integrity_msg,
        )
        return summary


migrator = DataMigrator()
