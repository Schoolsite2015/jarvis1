"""Durable at-most-once command receipts; uncertain side effects are never replayed."""

import asyncio
import hashlib
import json
import threading
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from backend.storage.database import db

# One physical desktop cannot safely serve simultaneous keyboard/mouse workflows.
desktop_lock = asyncio.Lock()
_receipt_lock = threading.Lock()


def _claim_receipt(task_id: str, digest: str, owner: str) -> dict[str, Any]:
    # Initialize SQLite/migrations once at a time, including the first concurrent turn.
    with _receipt_lock:
        con = db.get_connection()
        try:
            con.execute("CREATE TABLE IF NOT EXISTS operator_command_receipts "
                        "(id TEXT PRIMARY KEY, digest TEXT NOT NULL, owner TEXT NOT NULL, result TEXT)")
            con.execute("INSERT OR IGNORE INTO operator_command_receipts(id,digest,owner) VALUES(?,?,?)",
                        (task_id, digest, owner))
            row = con.execute("SELECT * FROM operator_command_receipts WHERE id=?", (task_id,)).fetchone()
            con.commit()
            return dict(row)
        finally:
            con.close()


async def execute_once(
    task_id: str, payload: str, execute: Callable[[], Awaitable[dict[str, Any]]]
) -> dict[str, Any]:
    if not task_id or len(task_id) > 160:
        raise ValueError("A task ID of 1–160 characters is required")
    digest = hashlib.sha256(payload.encode()).hexdigest()
    owner = uuid.uuid4().hex
    row = await asyncio.to_thread(_claim_receipt, task_id, digest, owner)
    if row["digest"] != digest:
        return {"status": "failed", "task_id": task_id, "error": "Task ID reused with different content"}
    if row["owner"] != owner:
        if row["result"]:
            return dict(json.loads(row["result"]), duplicate=True)
        return {"status": "in_progress_or_interrupted", "task_id": task_id, "duplicate": True,
                "message": "Already claimed; inspect workflow state before issuing a new task."}
    try:
        result = dict(await execute(), task_id=task_id)
    except asyncio.CancelledError:
        result = {"status": "cancelled", "task_id": task_id}
        await db.execute_query("UPDATE operator_command_receipts SET result=? WHERE id=?",
                               (json.dumps(result), task_id))
        raise
    except Exception as exc:
        result = {"status": "failed", "task_id": task_id, "error": str(exc)}
    await db.execute_query("UPDATE operator_command_receipts SET result=? WHERE id=?",
                           (json.dumps(result), task_id))
    return result
