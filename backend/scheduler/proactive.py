"""Proactive Suggestion Engine for JARVIS.

Analyzes local tasks, academic deadlines, hardware state, and reminder follow-ups
to generate purely informational notifications. NEVER executes T2+ actions autonomously.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import psutil

from backend.core.logging import get_logger
from backend.notifications.dispatcher import notification_dispatcher
from backend.scheduler.engine import scheduler_engine
from backend.storage.tasks import task_manager
from backend.student.manager import student_manager

logger = get_logger("scheduler.proactive")


class ProactiveSuggestionEngine:
    """Evaluates local system state to synthesize helpful, read-only suggestions."""

    def __init__(
        self,
        task_mgr: Any | None = None,
        student_mgr: Any | None = None,
        scheduler_eng: Any | None = None,
    ) -> None:
        self.task_manager = task_mgr or task_manager
        self.student_manager = student_mgr or student_manager
        self.scheduler_engine = scheduler_eng or scheduler_engine

    async def generate_suggestions(self) -> list[dict[str, Any]]:
        """Scan local databases and metrics to generate proactive recommendations.

        RULE: This engine only produces suggestions for user notification.
        It NEVER modifies state, never runs tools, and never bypasses human confirmation.
        """
        suggestions: list[dict[str, Any]] = []
        now_dt = datetime.now(UTC)

        # 1. Check for Overdue Tasks
        try:
            tasks = await self.task_manager.list_tasks(status="pending")
            for t in tasks:
                due_str = t.get("due_at")
                if due_str:
                    try:
                        due_dt = datetime.fromisoformat(due_str.replace("Z", "+00:00"))
                        if due_dt < now_dt:
                            suggestions.append(
                                {
                                    "id": f"sug-{uuid.uuid4().hex[:8]}",
                                    "category": "task",
                                    "level": "warning",
                                    "title": "Overdue Directive",
                                    "message": f"Task '{t['title']}' was due at {due_str}. Review or reschedule?",
                                    "suggested_action": f"Review task: {t['title']}",
                                    "created_at": now_dt.isoformat(),
                                }
                            )
                    except Exception:
                        pass
        except Exception as e:
            logger.debug("Proactive task check error: %s", e)

        # 2. Check for Upcoming Academic Deadlines (< 48 hours)
        try:
            due_week = await self.student_manager.get_due_this_week()
            threshold_48h = now_dt + timedelta(hours=48)
            for asgn in due_week:
                due_str = asgn.get("due_at")
                if due_str:
                    try:
                        due_dt = datetime.fromisoformat(due_str.replace("Z", "+00:00"))
                        if now_dt <= due_dt <= threshold_48h:
                            hours_left = max(1, int((due_dt - now_dt).total_seconds() / 3600))
                            suggestions.append(
                                {
                                    "id": f"sug-{uuid.uuid4().hex[:8]}",
                                    "category": "academic",
                                    "level": "info",
                                    "title": f"Upcoming Deadline: {asgn['course']}",
                                    "message": f"'{asgn['title']}' is due in ~{hours_left} hours ({asgn.get('priority', 'medium')} priority).",
                                    "suggested_action": f"Start Pomodoro focus session for {asgn['course']}",
                                    "created_at": now_dt.isoformat(),
                                }
                            )
                    except Exception:
                        pass
        except Exception as e:
            logger.debug("Proactive academic check error: %s", e)

        # 3. Check for Pending Follow-up Reminders
        try:
            jobs = await self.scheduler_engine.list_jobs(state="active")
            for j in jobs:
                if j.follow_up_state == "waiting_user_done":
                    suggestions.append(
                        {
                            "id": f"sug-{uuid.uuid4().hex[:8]}",
                            "category": "reminder",
                            "level": "info",
                            "title": "Awaiting Confirmation",
                            "message": f"Reminder '{j.name}' is waiting for you to complete and acknowledge it.",
                            "suggested_action": f"Mark '{j.name}' done in HUD",
                            "created_at": now_dt.isoformat(),
                        }
                    )
        except Exception as e:
            logger.debug("Proactive reminder check error: %s", e)

        # 4. Hardware Stress Warning (> 85% RAM)
        try:
            mem = psutil.virtual_memory()
            if mem.percent > 85.0:
                suggestions.append(
                    {
                        "id": f"sug-{uuid.uuid4().hex[:8]}",
                        "category": "system",
                        "level": "warning",
                        "title": "High Memory Pressure",
                        "message": f"Host RAM utilization is at {mem.percent:.1f}%. Consider closing unused applications.",
                        "suggested_action": "Check running processes in HUD",
                        "created_at": now_dt.isoformat(),
                    }
                )
        except Exception as e:
            logger.debug("Proactive hardware check error: %s", e)

        return suggestions

    async def run_proactive_sweep_and_notify(self) -> int:
        """Run scan and deliver high-priority recommendations to the HUD."""
        suggestions = await self.generate_suggestions()
        notified = 0
        for s in suggestions[:3]:
            await notification_dispatcher.deliver_hud(
                title=f"JARVIS Insight: {s['title']}",
                message=s["message"],
                level=s["level"],
                extra_data={"suggestion": s},
            )
            notified += 1
        return notified


proactive_engine = ProactiveSuggestionEngine()
