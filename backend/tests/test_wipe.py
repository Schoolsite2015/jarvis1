"""Tests for True Wipe functionality ensuring complete data purging and vacuum."""

from pathlib import Path

import pytest

from backend.storage.database import db
from backend.storage.memories import memory_manager
from backend.storage.migrations import MigrationRunner


@pytest.mark.asyncio
async def test_true_wipe_purges_marker_bytes(tmp_path):
    """Ensure wipe_system_data completely removes data from disk, WAL, and VACUUMs."""
    # Run migrations first
    runner = MigrationRunner(db)
    await runner.run_migrations()

    marker_secret = "UNIQUE_TOP_SECRET_MARKER_998877665544332211"

    # Insert secret into memory
    mem = await memory_manager.create_memory(
        content=f"Project marker identifier: {marker_secret}",
        category="general",
    )
    assert mem["id"] is not None

    db_file = Path(db.db_path)
    wal_file = Path(str(db.db_path) + "-wal")

    # Before wipe, verify marker string exists in DB or WAL binary content
    db_bytes = db_file.read_bytes() if db_file.exists() else b""
    wal_bytes = wal_file.read_bytes() if wal_file.exists() else b""
    marker_bytes = marker_secret.encode("utf-8")
    assert (marker_bytes in db_bytes) or (marker_bytes in wal_bytes), (
        "Precondition failed: marker string must exist on disk before wipe."
    )

    # Perform True Wipe
    res = await memory_manager.wipe_system_data(scope="everything", delete_backups=True)
    assert res["scope"] == "everything"
    assert res["deleted_counts"]["memories"] >= 1

    # Inspect disk bytes after wipe
    post_db_bytes = db_file.read_bytes() if db_file.exists() else b""
    post_wal_bytes = wal_file.read_bytes() if wal_file.exists() else b""

    assert marker_bytes not in post_db_bytes, (
        "Marker string still detected in jarvis.db binary after wipe!"
    )
    assert marker_bytes not in post_wal_bytes, (
        "Marker string still detected in WAL binary after wipe!"
    )
