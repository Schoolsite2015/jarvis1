"""Data models and schemas for the autonomous scheduler."""

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class JobType(StrEnum):
    REMINDER = "reminder"
    TIMER = "timer"
    ALARM = "alarm"
    ROUTINE = "routine"
    BRIEFING = "briefing"


class ScheduleType(StrEnum):
    ONCE = "once"
    INTERVAL = "interval"
    CRON = "cron"


class JobState(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    MISSED = "missed"


class FollowUpState(StrEnum):
    NONE = "none"
    WAITING_USER_DONE = "waiting_user_done"
    ACKNOWLEDGED = "acknowledged"
    SNOOZED = "snoozed"
    DISMISSED = "dismissed"


class MissedPolicy(StrEnum):
    FIRE_ON_BOOT = "fire_on_boot"
    MARK_MISSED = "mark_missed"
    SKIP = "skip"


class ScheduledJob(BaseModel):
    """Represents a persistent scheduled job in SQLite."""

    id: str
    name: str
    job_type: str = JobType.REMINDER.value
    schedule_type: str = ScheduleType.ONCE.value
    schedule_expr: str
    timezone: str = "Asia/Kolkata"
    payload: dict[str, Any] = Field(default_factory=dict)
    state: str = JobState.ACTIVE.value
    follow_up_state: str = FollowUpState.NONE.value
    missed_policy: str = MissedPolicy.FIRE_ON_BOOT.value
    linked_workflow_id: str | None = None
    linked_artifact_id: str | None = None
    last_fired_at: str | None = None
    next_run_at: str | None = None
    fire_count: int = 0
    created_at: str
    updated_at: str

    @property
    def requires_follow_up(self) -> bool:
        return bool(self.payload.get("requires_follow_up", False))


class CreateJobRequest(BaseModel):
    """Payload to create a new scheduled reminder, timer, routine, or briefing."""

    name: str = Field(min_length=1, max_length=200)
    job_type: Literal["reminder", "timer", "alarm", "routine", "briefing"] = "reminder"
    schedule_type: Literal["once", "interval", "cron"] = "once"
    schedule_expr: str = Field(
        description="ISO 8601 timestamp for 'once', seconds for 'interval', or 5-part cron string"
    )
    timezone: str = "Asia/Kolkata"
    message: str = ""
    tool_name: str | None = None
    arguments: dict[str, Any] = Field(default_factory=dict)
    channels: list[str] = Field(default_factory=lambda: ["hud", "toast"])
    payload: dict[str, Any] | None = None
    missed_policy: Literal["fire_on_boot", "mark_missed", "skip"] = "fire_on_boot"
    linked_workflow_id: str | None = None
    linked_artifact_id: str | None = None
    requires_follow_up: bool = False


class SnoozeRequest(BaseModel):
    """Request to snooze a triggered reminder."""

    duration_minutes: int = Field(default=10, ge=1, le=1440)


class JobExecutionLog(BaseModel):
    """Audit log entry for a job execution event."""

    id: str
    job_id: str
    scheduled_time: str
    fired_time: str
    status: str
    output: str = ""
    delivery_results: dict[str, Any] = Field(default_factory=dict)
