"""Task, routine, and reminder persistent store."""

import uuid
from datetime import UTC, datetime
from typing import Any

from backend.core.logging import get_logger
from backend.storage.database import DatabaseManager, db

logger = get_logger("storage.tasks")


class TaskManager:
    """Manages tasks, routines, and reminders in SQLite."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db

    async def create_task(
        self,
        title: str,
        description: str = "",
        priority: str = "medium",
        tier: str = "T1",
        due_at: str | None = None,
        reminder_at: str | None = None,
    ) -> dict[str, Any]:
        """Create a new task."""
        task_id = f"task-{uuid.uuid4().hex[:8]}"
        now_iso = datetime.now(UTC).isoformat()

        sql = """
        INSERT INTO tasks (
            id, title, description, status, priority, tier,
            due_at, reminder_at, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """
        await self.db.execute_query(
            sql,
            (
                task_id,
                title.strip(),
                description.strip(),
                "pending",
                priority.lower(),
                tier,
                due_at,
                reminder_at,
                now_iso,
                now_iso,
            ),
        )

        logger.info("Created task %s: %s", task_id, title)
        return {
            "id": task_id,
            "title": title.strip(),
            "description": description.strip(),
            "status": "pending",
            "priority": priority.lower(),
            "tier": tier,
            "due_at": due_at,
            "reminder_at": reminder_at,
            "created_at": now_iso,
            "updated_at": now_iso,
        }

    async def list_tasks(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """List tasks, optionally filtered by status."""
        if status:
            sql = "SELECT * FROM tasks WHERE status = ? ORDER BY created_at DESC LIMIT ?;"
            rows = await self.db.fetch_all(sql, (status.lower(), limit))
        else:
            sql = "SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?;"
            rows = await self.db.fetch_all(sql, (limit,))

        return [
            {
                "id": str(r["id"]),
                "title": str(r["title"]),
                "description": str(r["description"]),
                "status": str(r["status"]),
                "priority": str(r["priority"]),
                "tier": str(r["tier"]),
                "due_at": r["due_at"],
                "reminder_at": r["reminder_at"],
                "created_at": str(r["created_at"]),
                "updated_at": str(r["updated_at"]),
            }
            for r in rows
        ]

    async def get_task(self, task_id: str) -> dict[str, Any] | None:
        """Fetch a single task by ID."""
        row = await self.db.fetch_one("SELECT * FROM tasks WHERE id = ?;", (task_id,))
        if not row:
            return None
        return {
            "id": str(row["id"]),
            "title": str(row["title"]),
            "description": str(row["description"]),
            "status": str(row["status"]),
            "priority": str(row["priority"]),
            "tier": str(row["tier"]),
            "due_at": row["due_at"],
            "reminder_at": row["reminder_at"],
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }

    async def update_task(
        self,
        task_id: str,
        title: str | None = None,
        description: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        due_at: str | None = None,
        reminder_at: str | None = None,
    ) -> dict[str, Any] | None:
        """Update fields of an existing task."""
        existing = await self.get_task(task_id)
        if not existing:
            return None

        new_title = title.strip() if title is not None else existing["title"]
        new_desc = description.strip() if description is not None else existing["description"]
        new_status = status.lower() if status is not None else existing["status"]
        new_priority = priority.lower() if priority is not None else existing["priority"]
        new_due = due_at if due_at is not None else existing["due_at"]
        new_rem = reminder_at if reminder_at is not None else existing["reminder_at"]

        now_iso = datetime.now(UTC).isoformat()
        sql = """
        UPDATE tasks
        SET title = ?, description = ?, status = ?, priority = ?,
            due_at = ?, reminder_at = ?, updated_at = ?
        WHERE id = ?;
        """
        await self.db.execute_query(
            sql, (new_title, new_desc, new_status, new_priority, new_due, new_rem, now_iso, task_id)
        )
        return await self.get_task(task_id)

    async def toggle_task_status(self, task_id: str) -> dict[str, Any] | None:
        """Toggle status between pending and completed."""
        existing = await self.get_task(task_id)
        if not existing:
            return None
        new_status = "completed" if existing["status"] == "pending" else "pending"
        return await self.update_task(task_id, status=new_status)

    async def delete_task(self, task_id: str) -> bool:
        """Delete a task."""
        affected = await self.db.execute_query("DELETE FROM tasks WHERE id = ?;", (task_id,))
        return affected > 0


task_manager = TaskManager()
