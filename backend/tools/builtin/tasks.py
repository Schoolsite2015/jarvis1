from datetime import UTC, datetime, timedelta
from typing import Any, cast

from backend.security.permissions import PermissionTier
from backend.storage.tasks import task_manager
from backend.tools.base import BaseTool


class ScheduleReminderTool(BaseTool):
    """Create a real persistent reminder with a bounded relative due time."""

    name = "schedule_reminder"
    description = "Schedule a local notification after a requested number of seconds. Does not run other actions."
    tier = PermissionTier.T1
    parameters_schema = {"type": "object", "properties": {
        "message": {"type": "string"}, "delay_seconds": {"type": "integer", "minimum": 1, "maximum": 31536000},
    }, "required": ["message", "delay_seconds"]}

    async def execute(self, message: str = "", delay_seconds: int = 0, **kwargs: Any) -> dict[str, Any]:
        from backend.scheduler.engine import scheduler_engine

        if not 1 <= delay_seconds <= 31536000 or not message.strip() or len(message) > 200:
            raise ValueError("Reminder needs a message of 1-200 characters and a delay of 1 second to 365 days")
        due = datetime.now(UTC) + timedelta(seconds=delay_seconds)
        job = await scheduler_engine.create_job(name=message.strip(), message=message.strip(),
                                              schedule_expr=due.isoformat(), channels=["hud", "toast"])
        return {"job_id": job.id, "message": message.strip(), "due_at": job.next_run_at,
                "delay_seconds": delay_seconds, "state": job.state}


class CreateTaskTool(BaseTool):
    """Creates a persistent task or directive in the user's local store."""

    name = "create_task"
    description = (
        "Add a new persistent task, reminder, or directive to the local JARVIS task store."
    )
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Short title of the task or directive.",
            },
            "description": {
                "type": "string",
                "description": "Optional detailed description.",
                "default": "",
            },
            "priority": {
                "type": "string",
                "enum": ["low", "medium", "high"],
                "description": "Task priority level.",
                "default": "medium",
            },
        },
        "required": ["title"],
    }

    async def execute(
        self,
        title: str = "",
        description: str = "",
        priority: str = "medium",
        **kwargs: Any,
    ) -> dict[str, Any]:
        task = await task_manager.create_task(
            title=title,
            description=description,
            priority=cast(Any, priority),
        )
        return {
            "task_id": task["id"],
            "title": task["title"],
            "priority": task["priority"],
            "status": task["status"],
            "task": task,
            "message": "Directive recorded successfully.",
        }


class ListTasksTool(BaseTool):
    """Retrieves active tasks or directives from the local store."""

    name = "list_tasks"
    description = "List active directives and tasks from the local JARVIS store."
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "status": {
                "type": "string",
                "enum": ["all", "pending", "completed"],
                "description": "Filter by status: 'all', 'pending', or 'completed'.",
                "default": "all",
            },
            "limit": {
                "type": "integer",
                "description": "Maximum number of tasks to return (default 50).",
                "default": 50,
            },
        },
        "required": [],
    }

    async def execute(
        self, status: str = "all", limit: int = 50, **kwargs: Any
    ) -> list[dict[str, Any]]:
        status_filter = None if status == "all" else status
        tasks = await task_manager.list_tasks(status=cast(Any, status_filter), limit=limit)
        return [
            {
                "id": t["id"],
                "title": t["title"],
                "description": t.get("description", ""),
                "priority": t.get("priority", "medium"),
                "status": t.get("status", "pending"),
                "created_at": t.get("created_at"),
            }
            for t in tasks
        ]
