"""Autonomous persistent scheduling and routine engine for JARVIS.

Handles reminders, timers, alarms, recurring routines, missed-run downtime recovery,
duplicate-fire prevention, and strict ConfirmationBroker enforcement for T2+ actions.
"""

import asyncio
import contextlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from backend.core.logging import get_logger
from backend.notifications.dispatcher import notification_dispatcher
from backend.scheduler.models import (
    CreateJobRequest,
    FollowUpState,
    JobExecutionLog,
    JobState,
    MissedPolicy,
    ScheduledJob,
)
from backend.scheduler.time_utils import (
    calculate_next_run,
    now_utc,
)
from backend.security.confirmation import confirmation_broker
from backend.security.permissions import PermissionTier
from backend.storage.database import DatabaseManager, db
from backend.tools.executor import tool_executor
from backend.tools.registry import tool_registry

logger = get_logger("scheduler.engine")


class SchedulerEngine:
    """Persistent scheduler managing time-based and recurring jobs."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db
        self._running: bool = False
        self._poller_task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """Start the scheduler background ticking loop and run missed-job recovery."""
        if self._running:
            return
        self._running = True
        logger.info("Starting JARVIS autonomous scheduler engine...")

        # 1. Recover missed jobs from downtime
        await self.recover_missed_jobs()

        # 2. Launch 1-second precision tick loop
        self._poller_task = asyncio.create_task(self._tick_loop())

    async def stop(self) -> None:
        """Halt the scheduler background ticking loop gracefully."""
        self._running = False
        if self._poller_task:
            self._poller_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._poller_task
            self._poller_task = None
        logger.info("JARVIS autonomous scheduler stopped.")

    async def recover_missed_jobs(
        self,
        max_stale_hours: float = 24.0,
        digest_threshold: int = 5,
    ) -> list[dict[str, Any]]:
        """Scan for jobs whose next_run_at elapsed during downtime and handle per policy.

        Hardening rules:
        - Never replays stale one-shot actions older than configurable window (max_stale_hours).
        - If more than digest_threshold reminders were missed, delivers one grouped digest notification
          rather than spamming N separate toasts.
        """
        now_dt = now_utc()
        now_iso = now_dt.isoformat()
        sql = """
        SELECT * FROM scheduled_jobs
        WHERE state = 'active' AND next_run_at IS NOT NULL AND julianday(next_run_at) <= julianday(?);
        """
        rows = await self.db.fetch_all(sql, (now_iso,))
        recovered: list[dict[str, Any]] = []

        # 1. Separate stale one-shot jobs from valid missed jobs
        active_missed_jobs: list[ScheduledJob] = []
        for row in rows:
            job = self._row_to_job(row)
            if job.schedule_type == "once" and job.next_run_at:
                try:
                    job_dt = datetime.fromisoformat(job.next_run_at.replace("Z", "+00:00"))
                    elapsed_hours = (now_dt - job_dt).total_seconds() / 3600.0
                    if elapsed_hours > max_stale_hours:
                        logger.warning(
                            "One-shot job '%s' is STALE (scheduled %.1f hours ago, limit: %.1f hours). Skipping replay.",
                            job.name,
                            elapsed_hours,
                            max_stale_hours,
                        )
                        await self._log_execution(
                            job.id,
                            job.next_run_at,
                            now_iso,
                            status="stale_expired",
                            output=f"One-shot job expired ({elapsed_hours:.1f}h old, exceeding {max_stale_hours}h limit). Replay suppressed.",
                        )
                        await self._advance_job_schedule(job)
                        recovered.append({"job_id": job.id, "action": "stale_expired"})
                        continue
                except Exception as e:
                    logger.debug("Failed parsing next_run_at for job %s: %s", job.id, e)

            active_missed_jobs.append(job)

        # 2. Check if fire_on_boot jobs exceed digest threshold
        fire_on_boot_jobs = [
            j for j in active_missed_jobs if j.missed_policy == MissedPolicy.FIRE_ON_BOOT.value
        ]

        use_digest = len(fire_on_boot_jobs) > digest_threshold
        if use_digest:
            digest_title = "JARVIS: Missed Reminders Digest"
            digest_msg = f"{len(fire_on_boot_jobs)} reminders missed while JARVIS was off"
            logger.warning(
                "Missed reminders (%d) exceed threshold (%d). Dispatching grouped digest notification.",
                len(fire_on_boot_jobs),
                digest_threshold,
            )
            await notification_dispatcher.dispatch(
                title=digest_title,
                message=digest_msg,
                channels=["hud", "toast"],
                level="warning",
                extra_data={"missed_count": len(fire_on_boot_jobs), "digest": True},
            )

        for job in active_missed_jobs:
            logger.warning(
                "Processing missed job '%s' (due at %s). Applying policy: %s",
                job.name,
                job.next_run_at,
                job.missed_policy,
            )
            if job.missed_policy == MissedPolicy.FIRE_ON_BOOT.value:
                # If digest was used, execute job with suppress_notification=True
                await self._execute_job(
                    job,
                    is_missed_recovery=True,
                    suppress_notification=use_digest,
                )
                action_name = "fired_on_boot_digest" if use_digest else "fired_on_boot"
                recovered.append({"job_id": job.id, "action": action_name})
            elif job.missed_policy == MissedPolicy.MARK_MISSED.value:
                await self._log_execution(
                    job.id,
                    job.next_run_at or now_iso,
                    now_iso,
                    status="missed",
                    output="Job missed during system downtime.",
                )
                await self._advance_job_schedule(job)
                recovered.append({"job_id": job.id, "action": "marked_missed"})
            else:  # skip
                await self._advance_job_schedule(job)
                recovered.append({"job_id": job.id, "action": "skipped"})

        return recovered

    async def _tick_loop(self) -> None:
        """Continuous poller checking for due jobs with 1-second precision."""
        while self._running:
            try:
                await self._poll_and_execute_due_jobs()
            except Exception as e:
                logger.error("Error in scheduler tick loop: %s", e)
            await asyncio.sleep(1.0)

    async def tick(self) -> None:
        """Execute a single scheduler evaluation tick."""
        await self._poll_and_execute_due_jobs()

    async def _poll_and_execute_due_jobs(self) -> None:
        from backend.security.kill_switch import kill_switch

        if kill_switch.is_halted:
            return
        now_iso = now_utc().isoformat()
        sql = """
        SELECT * FROM scheduled_jobs
        WHERE state = 'active' AND next_run_at IS NOT NULL AND julianday(next_run_at) <= julianday(?);
        """
        rows = await self.db.fetch_all(sql, (now_iso,))
        for row in rows:
            job = self._row_to_job(row)
            # Atomic advance to prevent duplicate firing across concurrent ticks
            advanced = await self._atomic_claim_and_advance(job)
            if advanced:
                await self._execute_job(job, is_missed_recovery=False)

    async def _atomic_claim_and_advance(self, job: ScheduledJob) -> bool:
        """Atomically update last_fired_at and next_run_at to prevent duplicate execution."""
        claim_condition = job.next_run_at
        if not claim_condition:
            return False

        now_iso = now_utc().isoformat()
        next_dt = calculate_next_run(
            job.schedule_type,
            job.schedule_expr,
            from_time=now_utc(),
            tz_name=job.timezone,
        )
        next_iso = next_dt.astimezone(UTC).isoformat() if next_dt else None
        new_state = (
            JobState.COMPLETED.value
            if (job.schedule_type == "once" and not next_iso)
            else JobState.ACTIVE.value
        )

        sql = """
        UPDATE scheduled_jobs
        SET last_fired_at = ?, next_run_at = ?, fire_count = fire_count + 1,
            state = ?, updated_at = ?
        WHERE id = ? AND state = 'active' AND next_run_at = ?;
        """
        affected = await self.db.execute_query(
            sql, (now_iso, next_iso, new_state, now_iso, job.id, claim_condition)
        )
        return affected > 0

    async def _advance_job_schedule(self, job: ScheduledJob) -> None:
        """Advance next_run_at to the subsequent recurrence."""
        now_iso = now_utc().isoformat()
        next_dt = calculate_next_run(
            job.schedule_type,
            job.schedule_expr,
            from_time=now_utc(),
            tz_name=job.timezone,
        )
        next_iso = next_dt.astimezone(UTC).isoformat() if next_dt else None
        new_state = (
            JobState.COMPLETED.value
            if (job.schedule_type == "once" and not next_iso)
            else JobState.ACTIVE.value
        )

        sql = "UPDATE scheduled_jobs SET next_run_at = ?, state = ?, updated_at = ? WHERE id = ?;"
        await self.db.execute_query(sql, (next_iso, new_state, now_iso, job.id))

    async def _execute_job(
        self,
        job: ScheduledJob,
        is_missed_recovery: bool = False,
        suppress_notification: bool = False,
    ) -> None:
        """Execute scheduled job payload, adhering to ConfirmationBroker and notifications."""
        scheduled_time = job.next_run_at or now_utc().isoformat()
        fired_time = now_utc().isoformat()
        payload = job.payload or {}
        output_msg = ""
        delivery_results: dict[str, bool] = {}
        status = "success"

        prefix = "[MISSED RUN RECOVERY] " if is_missed_recovery else ""
        msg_text = payload.get("message") or f"{job.name} alert triggered."
        full_message = f"{prefix}{msg_text}"

        # 1. Check if tool action is embedded
        tool_name = payload.get("tool_name")
        if tool_name:
            tool_args = payload.get("arguments", {})
            resolved_tool = tool_registry.get(tool_name)

            if not resolved_tool:
                status = "failed"
                output_msg = f"Unknown tool '{tool_name}' in scheduled job."
            elif resolved_tool.tier in (PermissionTier.T2, PermissionTier.T3, PermissionTier.T4):
                # SECURITY RULE: Scheduled jobs invoking T2+ tools MUST NOT bypass ConfirmationBroker!
                logger.warning(
                    "Scheduled job '%s' requested %s action '%s'. Routing to ConfirmationBroker.",
                    job.name,
                    resolved_tool.tier.value,
                    tool_name,
                )
                appr = confirmation_broker.request_confirmation(
                    tool_name=tool_name,
                    arguments=tool_args,
                    tier=resolved_tool.tier,
                    human_readable_preview=f"Scheduled Routine '{job.name}': {tool_name}({tool_args})",
                    trace_id=f"sched-{job.id}",
                )
                status = "pending_approval"
                output_msg = (
                    f"Action requires human confirmation ({resolved_tool.tier.value}). "
                    f"Approval request created: {appr.id}"
                )
                # Broadcast approval request to HUD
                await notification_dispatcher.deliver_hud(
                    title="Scheduled Action Requires Approval",
                    message=f"Routine '{job.name}' wants to run {tool_name}. Approve in HUD.",
                    level="warning",
                    extra_data={"approval_id": appr.id, "job_id": job.id},
                )
            else:
                # Safe T0/T1 tool: execute directly
                tool_res = await tool_executor.execute_tool(
                    tool_name=tool_name,
                    arguments=tool_args,
                    caller="scheduler",
                )
                status = "success" if tool_res.success else "failed"
                output_msg = str(tool_res.output or tool_res.error)

        # 2. Dispatch notifications
        channels = payload.get("channels") or ["hud", "toast"]
        if status != "pending_approval" and not suppress_notification:
            delivery_results = await notification_dispatcher.dispatch(
                title=f"{prefix}JARVIS: {job.name}",
                message=full_message,
                channels=channels,
                level="warning" if is_missed_recovery else "info",
                extra_data={
                    "job_id": job.id,
                    "job_type": job.job_type,
                    "linked_workflow_id": job.linked_workflow_id,
                    "linked_artifact_id": job.linked_artifact_id,
                },
            )
        elif suppress_notification:
            delivery_results = {"digest_suppressed": True}

        # 3. Update follow-up state if required
        if payload.get("requires_follow_up"):
            await self.set_follow_up_state(job.id, FollowUpState.WAITING_USER_DONE.value)

        # 4. Record execution log
        await self._log_execution(
            job_id=job.id,
            scheduled_time=scheduled_time,
            fired_time=fired_time,
            status=status,
            output=output_msg or full_message,
            delivery_results=delivery_results,
        )

    async def _log_execution(
        self,
        job_id: str,
        scheduled_time: str,
        fired_time: str,
        status: str,
        output: str = "",
        delivery_results: dict[str, Any] | None = None,
    ) -> None:
        """Record an entry in job_execution_logs table."""
        log_id = f"jlog-{uuid.uuid4().hex[:10]}"
        sql = """
        INSERT INTO job_execution_logs (
            id, job_id, scheduled_time, fired_time, status, output, delivery_results
        ) VALUES (?, ?, ?, ?, ?, ?, ?);
        """
        await self.db.execute_query(
            sql,
            (
                log_id,
                job_id,
                scheduled_time,
                fired_time,
                status,
                output,
                json.dumps(delivery_results or {}),
            ),
        )

    # =========================================================================
    # Job CRUD & State Control
    # =========================================================================

    async def create_job(
        self,
        name: str | CreateJobRequest,
        job_type: str = "reminder",
        schedule_type: str = "once",
        schedule_expr: str = "",
        timezone: str = "Asia/Kolkata",
        message: str = "",
        tool_name: str | None = None,
        arguments: dict[str, Any] | None = None,
        channels: list[str] | None = None,
        missed_policy: str = "fire_on_boot",
        linked_workflow_id: str | None = None,
        linked_artifact_id: str | None = None,
        requires_follow_up: bool = False,
        payload: dict[str, Any] | None = None,
    ) -> ScheduledJob:
        """Create and persist a new scheduled job or recurring routine."""
        if isinstance(name, CreateJobRequest):
            req = name
            name_val = req.name.strip()
            job_type_val = str(req.job_type)
            schedule_type_val = str(req.schedule_type)
            schedule_expr_val = req.schedule_expr.strip()
            timezone_val = req.timezone
            payload_dict = getattr(req, "payload", None) or {}
            missed_policy_val = str(req.missed_policy)
            linked_wf = req.linked_workflow_id
            linked_art = req.linked_artifact_id
            follow_up = req.requires_follow_up
            msg = payload_dict.get("message", req.message)
            t_name = payload_dict.get("tool_name", req.tool_name)
            t_args = payload_dict.get("arguments", req.arguments)
            chans = payload_dict.get("channels", req.channels)
        else:
            name_val = name.strip()
            job_type_val = job_type
            schedule_type_val = schedule_type
            schedule_expr_val = schedule_expr.strip()
            timezone_val = timezone
            missed_policy_val = missed_policy
            linked_wf = linked_workflow_id
            linked_art = linked_artifact_id
            follow_up = requires_follow_up
            if payload:
                msg = payload.get("message", message)
                t_name = payload.get("tool_name", tool_name)
                t_args = payload.get("arguments", arguments or {})
                chans = payload.get("channels", channels or ["hud", "toast"])
                follow_up = payload.get("requires_follow_up", requires_follow_up)
            else:
                msg = message
                t_name = tool_name
                t_args = arguments or {}
                chans = channels or ["hud", "toast"]

        job_id = f"job-{uuid.uuid4().hex[:8]}"
        now_iso = now_utc().isoformat()

        # Calculate initial next_run_at
        next_dt = calculate_next_run(
            schedule_type_val,
            schedule_expr_val,
            from_time=now_utc(),
            tz_name=timezone_val,
        )
        next_iso = next_dt.astimezone(UTC).isoformat() if next_dt else None

        job_payload = {
            "message": msg,
            "tool_name": t_name,
            "arguments": t_args,
            "channels": chans,
            "requires_follow_up": follow_up,
        }

        sql = """
        INSERT INTO scheduled_jobs (
            id, name, job_type, schedule_type, schedule_expr, timezone,
            payload, state, follow_up_state, missed_policy, linked_workflow_id,
            linked_artifact_id, next_run_at, fire_count, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?);
        """
        await self.db.execute_query(
            sql,
            (
                job_id,
                name_val,
                job_type_val,
                schedule_type_val,
                schedule_expr_val,
                timezone_val,
                json.dumps(job_payload),
                JobState.ACTIVE.value,
                FollowUpState.NONE.value,
                missed_policy_val,
                linked_wf,
                linked_art,
                next_iso,
                now_iso,
                now_iso,
            ),
        )

        logger.info("Created scheduled job %s ('%s', next: %s)", job_id, name_val, next_iso)
        res_job = await self.get_job(job_id)
        if not res_job:
            raise RuntimeError(f"Failed to retrieve newly created job {job_id}")
        return res_job

    async def get_job(self, job_id: str) -> ScheduledJob | None:
        """Retrieve a single scheduled job by ID."""
        row = await self.db.fetch_one("SELECT * FROM scheduled_jobs WHERE id = ?;", (job_id,))
        return self._row_to_job(row) if row else None

    async def list_jobs(
        self,
        job_type: str | None = None,
        state: str | None = None,
        limit: int = 100,
    ) -> list[ScheduledJob]:
        """List scheduled jobs with optional type and state filtering."""
        clauses = []
        params: list[Any] = []
        if job_type:
            clauses.append("job_type = ?")
            params.append(job_type)
        if state:
            clauses.append("state = ?")
            params.append(state)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM scheduled_jobs {where} ORDER BY created_at DESC LIMIT ?;"
        params.append(limit)

        rows = await self.db.fetch_all(sql, tuple(params))
        return [self._row_to_job(r) for r in rows]

    async def delete_job(self, job_id: str) -> bool:
        """Cancel and delete a scheduled job and its logs."""
        sql = "DELETE FROM scheduled_jobs WHERE id = ?;"
        affected = await self.db.execute_query(sql, (job_id,))
        return affected > 0

    async def pause_job(self, job_id: str) -> ScheduledJob | None:
        """Pause an active scheduled job."""
        now_iso = now_utc().isoformat()
        await self.db.execute_query(
            "UPDATE scheduled_jobs SET state = ?, updated_at = ? WHERE id = ?;",
            (JobState.PAUSED.value, now_iso, job_id),
        )
        return await self.get_job(job_id)

    async def resume_job(self, job_id: str) -> ScheduledJob | None:
        """Resume a paused scheduled job and recalculate next_run_at."""
        job = await self.get_job(job_id)
        if not job:
            return None

        now_iso = now_utc().isoformat()
        next_dt = calculate_next_run(
            job.schedule_type,
            job.schedule_expr,
            from_time=now_utc(),
            tz_name=job.timezone,
        )
        next_iso = next_dt.isoformat() if next_dt else None

        await self.db.execute_query(
            "UPDATE scheduled_jobs SET state = ?, next_run_at = ?, updated_at = ? WHERE id = ?;",
            (JobState.ACTIVE.value, next_iso, now_iso, job_id),
        )
        return await self.get_job(job_id)

    async def snooze_job(self, job_id: str, duration_minutes: int = 10) -> ScheduledJob | None:
        """Snooze a reminder by scheduling a one-shot re-fire in N minutes."""
        job = await self.get_job(job_id)
        if not job:
            return None

        now_iso = now_utc().isoformat()
        snooze_target = (now_utc() + timedelta(minutes=duration_minutes)).isoformat()

        sql = """
        UPDATE scheduled_jobs
        SET next_run_at = ?, state = ?, follow_up_state = ?, updated_at = ?
        WHERE id = ?;
        """
        await self.db.execute_query(
            sql,
            (
                snooze_target,
                JobState.ACTIVE.value,
                FollowUpState.SNOOZED.value,
                now_iso,
                job_id,
            ),
        )
        logger.info(
            "Snoozed job %s for %d minutes (next: %s)", job_id, duration_minutes, snooze_target
        )
        return await self.get_job(job_id)

    async def acknowledge_job(self, job_id: str) -> ScheduledJob | None:
        """Mark a follow-up reminder as acknowledged / done by the user."""
        now_iso = now_utc().isoformat()
        sql = """
        UPDATE scheduled_jobs
        SET follow_up_state = ?,
            state = CASE WHEN schedule_type = 'once' THEN 'completed' ELSE state END,
            updated_at = ?
        WHERE id = ?;
        """
        await self.db.execute_query(sql, (FollowUpState.ACKNOWLEDGED.value, now_iso, job_id))
        return await self.get_job(job_id)

    async def set_follow_up_state(self, job_id: str, state: str) -> None:
        """Update follow-up state machine state."""
        now_iso = now_utc().isoformat()
        await self.db.execute_query(
            "UPDATE scheduled_jobs SET follow_up_state = ?, updated_at = ? WHERE id = ?;",
            (state, now_iso, job_id),
        )

    async def get_execution_logs(self, job_id: str, limit: int = 20) -> list[JobExecutionLog]:
        """Fetch execution history logs for a scheduled job."""
        sql = "SELECT * FROM job_execution_logs WHERE job_id = ? ORDER BY fired_time DESC LIMIT ?;"
        rows = await self.db.fetch_all(sql, (job_id, limit))
        return [
            JobExecutionLog(
                id=str(r["id"]),
                job_id=str(r["job_id"]),
                scheduled_time=str(r["scheduled_time"]),
                fired_time=str(r["fired_time"]),
                status=str(r["status"]),
                output=str(r["output"]),
                delivery_results=json.loads(str(r["delivery_results"] or "{}")),
            )
            for r in rows
        ]

    def _row_to_job(self, row: dict[str, Any]) -> ScheduledJob:
        return ScheduledJob(
            id=str(row["id"]),
            name=str(row["name"]),
            job_type=str(row["job_type"]),
            schedule_type=str(row["schedule_type"]),
            schedule_expr=str(row["schedule_expr"]),
            timezone=str(row["timezone"]),
            payload=json.loads(str(row["payload"] or "{}")),
            state=str(row["state"]),
            follow_up_state=str(row["follow_up_state"]),
            missed_policy=str(row["missed_policy"]),
            linked_workflow_id=row["linked_workflow_id"],
            linked_artifact_id=row["linked_artifact_id"],
            last_fired_at=row["last_fired_at"],
            next_run_at=row["next_run_at"],
            fire_count=int(row["fire_count"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )


scheduler_engine = SchedulerEngine()
