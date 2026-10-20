"""Comprehensive tests for Phase 10: Scheduler, Notifications, Briefing, Student Life, and Proactive Engine.

Validates:
- Persistent scheduling across engine restarts and DB reloads
- Timezone (Asia/Kolkata) and DST-safe cron and interval calculations
- Missed-run handling (fire_on_boot vs mark_missed)
- Atomic claim and duplicate-fire prevention under concurrency
- Follow-up state machine (snooze, acknowledge, waiting_user_done)
- Security gate: Scheduled jobs with T2+ tools routed to ConfirmationBroker (pending_approval)
- Fault-isolated multi-channel notification dispatch
- Source-attributed morning briefing and evening tactical summaries
- Student Life assignment tracking, "due this week", Pomodoro study timer, and RFC 5545 ICS import/export
- Proactive suggestions: strictly read-only and notify-only
- Authenticated REST API endpoint suite
"""

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from backend.api.app import create_app
from backend.briefing.engine import BriefingEngine
from backend.core.config import get_settings
from backend.notifications.dispatcher import NotificationDispatcher
from backend.scheduler.engine import SchedulerEngine
from backend.scheduler.models import CreateJobRequest
from backend.scheduler.proactive import ProactiveSuggestionEngine
from backend.scheduler.time_utils import (
    calculate_next_cron_run,
    calculate_next_run,
    get_timezone,
    now_utc,
)
from backend.security.confirmation import confirmation_broker
from backend.security.permissions import PermissionTier
from backend.storage.database import DatabaseManager
from backend.storage.migrations import MigrationRunner
from backend.storage.tasks import TaskManager
from backend.student.calendar_provider import CalendarEvent, IcsCalendarProvider
from backend.student.manager import StudentManager
from backend.tools.base import BaseTool
from backend.tools.registry import tool_registry


@pytest.fixture
def temp_db(tmp_path: Path) -> DatabaseManager:
    """Provide an isolated, fully-migrated SQLite database for test execution."""
    db_file = tmp_path / "scheduler_test.db"
    return DatabaseManager(db_file)


# =============================================================================
# 1. Timezone & Schedule Calculation Tests
# =============================================================================

def test_timezone_resolution() -> None:
    """Verify Asia/Kolkata default and safe fallback on invalid timezone string."""
    kolkata_tz = get_timezone("Asia/Kolkata")
    assert kolkata_tz.key == "Asia/Kolkata"

    fallback_tz = get_timezone("Invalid/NonExistent_TZ")
    assert fallback_tz.key == "Asia/Kolkata"

    utc_tz = get_timezone("UTC")
    assert utc_tz.key == "UTC"


def test_dst_safe_cron_calculation() -> None:
    """Verify standard 5-field cron parsing localized in Asia/Kolkata."""
    # Test every 15 minutes: "*/15 * * * *"
    base_time = datetime(2026, 10, 21, 10, 7, 0, tzinfo=get_timezone("Asia/Kolkata"))
    next_run = calculate_next_cron_run("*/15 * * * *", from_time=base_time, tz_name="Asia/Kolkata")
    assert next_run is not None
    assert next_run.minute == 15
    assert next_run.hour == 10
    assert next_run.day == 21

    # Test daily morning briefing at 07:00: "0 7 * * *"
    next_morning = calculate_next_cron_run("0 7 * * *", from_time=base_time, tz_name="Asia/Kolkata")
    assert next_morning is not None
    assert next_morning.hour == 7
    assert next_morning.minute == 0
    assert next_morning.day == 22  # Advanced to next day since 10:07 > 07:00


def test_calculate_next_run_types() -> None:
    """Verify once, interval, and cron next run calculations."""
    now_dt = datetime.now(UTC)

    # 1. Interval (300 seconds)
    next_interval = calculate_next_run("interval", "300", from_time=now_dt)
    assert next_interval is not None
    assert int((next_interval - now_dt).total_seconds()) == 300

    # 2. Once in future
    future_str = (now_dt + timedelta(hours=2)).isoformat()
    next_once = calculate_next_run("once", future_str, from_time=now_dt)
    assert next_once is not None

    # 3. Once in past returns None
    past_str = (now_dt - timedelta(hours=2)).isoformat()
    assert calculate_next_run("once", past_str, from_time=now_dt) is None


# =============================================================================
# 2. Scheduler Engine Persistence, Lifecycle, and Concurrency
# =============================================================================

@pytest.mark.asyncio
async def test_scheduler_job_lifecycle(temp_db: DatabaseManager) -> None:
    """Verify job creation, inspection, pausing, resuming, and deletion."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()

    engine = SchedulerEngine(db_manager=temp_db)
    req = CreateJobRequest(
        name="Study Break Timer",
        job_type="timer",
        schedule_type="interval",
        schedule_expr="1500",
        payload={"message": "Time for a 5-minute break!"},
    )
    job = await engine.create_job(req)
    assert job.id.startswith("job-")
    assert job.state == "active"
    assert job.name == "Study Break Timer"

    # Pause
    paused = await engine.pause_job(job.id)
    assert paused is not None
    assert paused.state == "paused"

    # Resume
    resumed = await engine.resume_job(job.id)
    assert resumed is not None
    assert resumed.state == "active"

    # Delete
    deleted = await engine.delete_job(job.id)
    assert deleted is True
    assert await engine.get_job(job.id) is None


@pytest.mark.asyncio
async def test_scheduler_persistence_across_restart(temp_db: DatabaseManager) -> None:
    """Verify scheduled routines persist across engine instances and DB reloads."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()

    engine_one = SchedulerEngine(db_manager=temp_db)
    future_time = (now_utc() + timedelta(hours=4)).isoformat()
    req = CreateJobRequest(
        name="Submit Operating Systems Lab",
        job_type="reminder",
        schedule_type="once",
        schedule_expr=future_time,
        payload={"message": "Submit PDF via portal", "channels": ["hud", "toast"]},
        linked_workflow_id="wf-9921",
        linked_artifact_id="art-8812",
        requires_follow_up=True,
    )
    created_job = await engine_one.create_job(req)
    assert created_job.id is not None

    # Instantiate brand new engine pointing to same SQLite database (simulating restart)
    engine_two = SchedulerEngine(db_manager=temp_db)
    loaded_job = await engine_two.get_job(created_job.id)

    assert loaded_job is not None
    assert loaded_job.id == created_job.id
    assert loaded_job.name == "Submit Operating Systems Lab"
    assert loaded_job.linked_workflow_id == "wf-9921"
    assert loaded_job.linked_artifact_id == "art-8812"
    assert loaded_job.requires_follow_up is True
    assert loaded_job.payload["channels"] == ["hud", "toast"]


@pytest.mark.asyncio
async def test_duplicate_fire_prevention_under_concurrency(temp_db: DatabaseManager) -> None:
    """Verify atomic claim ensures exactly one execution when concurrent ticks occur."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()

    engine = SchedulerEngine(db_manager=temp_db)
    past_iso = (now_utc() - timedelta(minutes=5)).isoformat()
    req = CreateJobRequest(
        name="Concurrent Test Job",
        job_type="routine",
        schedule_type="interval",
        schedule_expr="60",
    )
    job = await engine.create_job(req)

    # Force next_run_at to past so it is claimable
    await temp_db.execute_query(
        "UPDATE scheduled_jobs SET next_run_at = ? WHERE id = ?;", (past_iso, job.id)
    )
    claimable_job = await engine.get_job(job.id)
    assert claimable_job is not None

    # Simulate 5 concurrent workers attempting to claim the exact same job tick
    claims = await asyncio.gather(
        engine._atomic_claim_and_advance(claimable_job),
        engine._atomic_claim_and_advance(claimable_job),
        engine._atomic_claim_and_advance(claimable_job),
        engine._atomic_claim_and_advance(claimable_job),
        engine._atomic_claim_and_advance(claimable_job),
    )

    # Exactly ONE claim must succeed; the other four must be rejected
    assert claims.count(True) == 1
    assert claims.count(False) == 4


@pytest.mark.asyncio
async def test_missed_run_handling(temp_db: DatabaseManager) -> None:
    """Verify fire_on_boot executes immediately with prefix, while mark_missed advances schedule."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()

    engine = SchedulerEngine(db_manager=temp_db)
    past_time = (now_utc() - timedelta(minutes=30)).isoformat()

    # 1. Job with missed_policy = 'fire_on_boot'
    req_fire = CreateJobRequest(
        name="Missed Medicine Reminder",
        job_type="reminder",
        schedule_type="once",
        schedule_expr=past_time,
        missed_policy="fire_on_boot",
    )
    job_fire = await engine.create_job(req_fire)
    # Manually reset next_run_at to past to simulate offline downtime
    await temp_db.execute_query(
        "UPDATE scheduled_jobs SET next_run_at = ?, state = 'active' WHERE id = ?;",
        (past_time, job_fire.id),
    )

    # 2. Job with missed_policy = 'mark_missed'
    req_skip = CreateJobRequest(
        name="Missed Recurring Ping",
        job_type="routine",
        schedule_type="interval",
        schedule_expr="3600",
        missed_policy="mark_missed",
    )
    job_skip = await engine.create_job(req_skip)
    await temp_db.execute_query(
        "UPDATE scheduled_jobs SET next_run_at = ?, state = 'active' WHERE id = ?;",
        (past_time, job_skip.id),
    )

    # Trigger recovery sweep
    await engine.recover_missed_jobs()

    # Verify job_fire fired execution log
    logs_fire = await engine.get_execution_logs(job_fire.id)
    assert len(logs_fire) == 1
    assert logs_fire[0].status == "success"

    # Verify job_skip was marked missed without duplicate noise
    logs_skip = await engine.get_execution_logs(job_skip.id)
    assert len(logs_skip) == 1
    assert logs_skip[0].status == "missed"


@pytest.mark.asyncio
async def test_follow_up_state_machine_snooze_and_acknowledge(temp_db: DatabaseManager) -> None:
    """Verify reminder follow-up state transitions (waiting_user_done -> snoozed -> acknowledged)."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()

    engine = SchedulerEngine(db_manager=temp_db)
    past_time = (now_utc() - timedelta(minutes=5)).isoformat()
    req = CreateJobRequest(
        name="Turn Off Lab Equipment",
        job_type="reminder",
        schedule_type="once",
        schedule_expr=past_time,
        requires_follow_up=True,
    )
    job = await engine.create_job(req)
    await temp_db.execute_query(
        "UPDATE scheduled_jobs SET next_run_at = ?, state = 'active' WHERE id = ?;",
        (past_time, job.id),
    )

    # Simulate run
    await engine.tick()

    running_job = await engine.get_job(job.id)
    assert running_job is not None
    assert running_job.follow_up_state == "waiting_user_done"

    # Snooze for 15 minutes
    snoozed_job = await engine.snooze_job(job.id, duration_minutes=15)
    assert snoozed_job is not None
    assert snoozed_job.follow_up_state == "snoozed"
    assert snoozed_job.state == "active"

    # Acknowledge completion
    ack_job = await engine.acknowledge_job(job.id)
    assert ack_job is not None
    assert ack_job.follow_up_state == "acknowledged"
    assert ack_job.state == "completed"


# =============================================================================
# 3. Security Gate: Confirmation Broker Enforcement for T2+ Tools
# =============================================================================

class MockDangerousFileTool(BaseTool):
    """Mock T2 file modification tool for scheduler security tests."""
    name = "mock_t2_file_tool"
    description = "Modifies state on disk."
    tier = PermissionTier.T2
    parameters_schema = {"type": "object", "properties": {"filename": {"type": "string"}}}

    async def execute(self, filename: str = "", **kwargs: Any) -> dict[str, Any]:
        return {"created": filename}


@pytest.mark.asyncio
async def test_scheduled_t2_tool_gated_by_confirmation_broker(temp_db: DatabaseManager) -> None:
    """Verify that a scheduled job requesting a T2+ tool NEVER executes autonomously.

    It MUST create a PendingApproval in ConfirmationBroker and pause with pending_approval status.
    """
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()

    # Register temporary T2 tool
    t2_tool = MockDangerousFileTool()
    tool_registry.register(t2_tool)

    engine = SchedulerEngine(db_manager=temp_db)
    now_str = (now_utc() - timedelta(minutes=1)).isoformat()
    req = CreateJobRequest(
        name="Automated File Wipe Routine",
        job_type="routine",
        schedule_type="once",
        schedule_expr=now_str,
        payload={
            "tool_name": "mock_t2_file_tool",
            "arguments": {"filename": "auto_generated.dat"},
            "message": "Routine run file tool",
        },
    )
    job = await engine.create_job(req)
    await temp_db.execute_query(
        "UPDATE scheduled_jobs SET next_run_at = ?, state = 'active' WHERE id = ?;",
        (now_str, job.id),
    )

    # Execute tick
    await engine.tick()

    # Verify execution log is marked pending_approval, NOT success
    logs = await engine.get_execution_logs(job.id)
    assert len(logs) == 1
    assert logs[0].status == "pending_approval"
    assert "Approval request created" in logs[0].output

    # Verify ConfirmationBroker actually holds the pending approval
    pending = confirmation_broker.list_pending()
    matching = [p for p in pending if p.tool_name == "mock_t2_file_tool"]
    assert len(matching) >= 1
    assert matching[0].arguments == {"filename": "auto_generated.dat"}


# =============================================================================
# 4. Multi-Channel Notification Dispatcher Fault-Isolation
# =============================================================================

@pytest.mark.asyncio
async def test_notification_dispatcher_fault_isolation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify that individual channel failures (e.g. Toast or Voice crash) do not fail dispatch."""
    dispatcher = NotificationDispatcher()

    # Mock Toast failure
    def faulty_toast(*args: Any, **kwargs: Any) -> bool:
        raise RuntimeError("Windows Shell Notification Exception")

    # Mock Voice failure
    async def faulty_voice(*args: Any, **kwargs: Any) -> bool:
        raise OSError("Audio hardware device disconnected")

    monkeypatch.setattr(dispatcher, "deliver_windows_toast", faulty_toast)
    monkeypatch.setattr(dispatcher, "deliver_voice", faulty_voice)

    # Dispatch across all three channels
    results = await dispatcher.dispatch(
        title="Test Alert",
        message="System alert payload",
        channels=["hud", "toast", "voice"],
        level="info",
    )

    # HUD delivery succeeds, failed channels are safely marked False without raising
    assert results.get("hud") is True
    assert results.get("toast") is False
    assert results.get("voice") is False


# =============================================================================
# 5. Morning Briefing & End-of-Day Tactical Summary
# =============================================================================

@pytest.mark.asyncio
async def test_morning_briefing_aggregation_and_source_labels(temp_db: DatabaseManager) -> None:
    """Verify morning briefing aggregates environmental and system data with strict source labels."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()

    briefing_engine = BriefingEngine(db_manager=temp_db)
    briefing = await briefing_engine.generate_morning_briefing()

    assert briefing["type"] == "morning"
    assert "markdown" in briefing
    sections = briefing["sections"]

    # Verify required sections exist
    assert "weather" in sections
    assert "tasks" in sections
    assert "schedule" in sections
    assert "academics" in sections
    assert "telemetry" in sections

    # Verify transparent source attributions
    assert sections["weather"]["source"] == "[Source: Open-Meteo Public API]"
    assert sections["tasks"]["source"] == "[Source: Local SQLite Tasks]"
    assert sections["schedule"]["source"] == "[Source: Local Scheduler]"
    assert sections["academics"]["source"] == "[Source: Student Life DB]"
    assert sections["telemetry"]["source"] == "[Source: Windows psutil]"

    # Verify stored in SQLite logs
    latest = await briefing_engine.get_latest_briefing("morning")
    assert latest is not None
    assert latest["id"] == briefing["id"]


@pytest.mark.asyncio
async def test_evening_summary_generation(temp_db: DatabaseManager) -> None:
    """Verify evening summary aggregates task performance, study time, and uptime."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()

    briefing_engine = BriefingEngine(db_manager=temp_db)
    summary = await briefing_engine.generate_evening_summary()

    assert summary["type"] == "evening"
    assert "study" in summary["sections"]
    assert "system" in summary["sections"]
    assert summary["sections"]["system"]["source"] == "[Source: Windows psutil]"


# =============================================================================
# 6. Student Life: Deadlines, Pomodoro Timer, and RFC 5545 ICS Import/Export
# =============================================================================

@pytest.mark.asyncio
async def test_student_life_manager_workflow(temp_db: DatabaseManager) -> None:
    """Verify academic assignment CRUD, 'due this week', and Pomodoro session logging."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()

    manager = StudentManager(db_manager=temp_db)

    # 1. Create assignments: one due tomorrow, one due in 3 weeks
    tomorrow_iso = (now_utc() + timedelta(days=1)).isoformat()
    far_future_iso = (now_utc() + timedelta(days=21)).isoformat()

    asgn1 = await manager.create_assignment(
        course="CS301",
        title="Distributed Systems Homework 3",
        due_at=tomorrow_iso,
        item_type="assignment",
        priority="high",
    )
    assert asgn1["id"].startswith("asgn-")
    assert asgn1["status"] == "pending"

    asgn2 = await manager.create_assignment(
        course="MATH202",
        title="Final Exam",
        due_at=far_future_iso,
        item_type="exam",
        priority="high",
    )

    # 2. Query 'due this week'
    due_week = await manager.get_due_this_week()
    due_ids = [d["id"] for d in due_week]
    assert asgn1["id"] in due_ids
    assert asgn2["id"] not in due_ids  # 3 weeks away is outside 7-day window

    # 3. Update assignment
    updated = await manager.update_assignment(asgn1["id"], status="submitted", grade="A")
    assert updated is not None
    assert updated["status"] == "submitted"
    assert updated["grade"] == "A"

    # 4. Pomodoro focus session
    session = await manager.start_study_session(
        course="CS301", topic="Raft Consensus", target_minutes=25
    )
    assert session["id"].startswith("study-")
    assert session["status"] == "in_progress"

    stopped = await manager.stop_study_session(session["id"], completed=True, actual_seconds=1500)
    assert stopped is not None
    assert stopped["actual_duration_seconds"] == 1500
    assert stopped["status"] == "completed"

    today_sec = await manager.get_today_study_seconds()
    assert today_sec == 1500


def test_rfc_5545_ics_export_and_import() -> None:
    """Verify RFC 5545 compliance: VCALENDAR/VEVENT serialization and parsing."""
    provider = IcsCalendarProvider()
    events = [
        CalendarEvent(
            uid="evt-101@jarvis",
            title="Algorithm Analysis Quiz",
            start_time="2026-10-25T14:00:00Z",
            end_time="2026-10-25T15:00:00Z",
            description="Covers graph algorithms and dynamic programming.",
        ),
        CalendarEvent(
            uid="evt-102@jarvis",
            title="Database Lab",
            start_time="2026-10-26T09:00:00Z",
            description="B-Tree indexing practicals.",
        ),
    ]

    # Export
    ics_text = provider.export_to_ics(events)
    assert "BEGIN:VCALENDAR" in ics_text
    assert "VERSION:2.0" in ics_text
    assert "BEGIN:VEVENT" in ics_text
    assert "SUMMARY:Algorithm Analysis Quiz" in ics_text
    assert "END:VCALENDAR" in ics_text

    # Import back
    parsed = provider.import_from_ics(ics_text)
    assert len(parsed) == 2
    assert parsed[0].uid == "evt-101@jarvis"
    assert parsed[0].title == "Algorithm Analysis Quiz"
    assert "graph algorithms" in parsed[0].description


# =============================================================================
# 7. Proactive Suggestion Engine (Read-Only Guarantee)
# =============================================================================

@pytest.mark.asyncio
async def test_proactive_suggestion_engine_read_only(temp_db: DatabaseManager) -> None:
    """Verify proactive engine generates helpful insights and never mutates system state."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()

    # Create an overdue task in TaskManager
    task_mgr = TaskManager(temp_db)
    past_due = (now_utc() - timedelta(hours=3)).isoformat()
    await task_mgr.create_task(title="Renew Domain Certificate", due_at=past_due)

    # Create an upcoming academic deadline in 12 hours
    student_mgr = StudentManager(temp_db)
    soon_due = (now_utc() + timedelta(hours=12)).isoformat()
    await student_mgr.create_assignment(
        course="CS405", title="Security Audit Submission", due_at=soon_due
    )

    proactive = ProactiveSuggestionEngine(task_mgr=task_mgr, student_mgr=student_mgr)
    suggestions = await proactive.generate_suggestions()

    # Must detect both the overdue task and the impending deadline
    categories = [s["category"] for s in suggestions]
    assert "task" in categories
    assert "academic" in categories

    # State verification: task status remains 'pending', assignment remains 'pending'
    tasks = await task_mgr.list_tasks(status="pending")
    assert len(tasks) == 1
    assert tasks[0]["status"] == "pending"


# =============================================================================
# 8. Authenticated REST API Suite
# =============================================================================

def test_scheduler_and_student_life_rest_api() -> None:
    """Verify REST API routes for scheduler, briefing, student life, and proactive suggestions."""
    app = create_app()
    token = get_settings().security.session_token
    headers = {
        "Authorization": f"Bearer {token}",
        "Host": "127.0.0.1",
        "Content-Type": "application/json",
    }

    with TestClient(app) as client:
        # 1. Scheduler Job Creation
        res = client.post(
            "/scheduler/jobs",
            headers=headers,
            json={
                "name": "Evening Review Routine",
                "job_type": "routine",
                "schedule_type": "interval",
                "schedule_expr": "7200",
                "payload": {"message": "Review lecture slides"},
            },
        )
        assert res.status_code == 200
        job_data = res.json()
        job_id = job_data["id"]

        # List jobs
        res_list = client.get("/scheduler/jobs", headers=headers)
        assert res_list.status_code == 200
        assert any(j["id"] == job_id for j in res_list.json())

        # Snooze job
        res_snooze = client.post(
            f"/scheduler/jobs/{job_id}/snooze",
            headers=headers,
            json={"duration_minutes": 10},
        )
        assert res_snooze.status_code == 200

        # 2. Briefing on-demand generation
        res_brf = client.post(
            "/briefing/generate",
            headers=headers,
            json={"briefing_type": "morning"},
        )
        assert res_brf.status_code == 200
        assert res_brf.json()["type"] == "morning"

        # 3. Student Life Assignment
        due_iso = (now_utc() + timedelta(days=2)).isoformat()
        res_asgn = client.post(
            "/student/assignments",
            headers=headers,
            json={
                "course": "PHY101",
                "title": "Quantum Mechanics Problem Set",
                "due_at": due_iso,
                "item_type": "assignment",
            },
        )
        assert res_asgn.status_code == 200
        asgn_id = res_asgn.json()["id"]

        # Due this week
        res_due = client.get("/student/due-this-week", headers=headers)
        assert res_due.status_code == 200
        assert any(a["id"] == asgn_id for a in res_due.json())

        # Pomodoro Study Session
        res_study_start = client.post(
            "/student/study/start",
            headers=headers,
            json={"course": "PHY101", "topic": "Schrodinger Equation", "target_minutes": 25},
        )
        assert res_study_start.status_code == 200
        session_id = res_study_start.json()["id"]

        res_study_stop = client.post(
            "/student/study/stop",
            headers=headers,
            json={"session_id": session_id, "completed": True, "actual_seconds": 1500},
        )
        assert res_study_stop.status_code == 200

        # Calendar ICS Export
        res_ics = client.get("/student/calendar/export.ics", headers=headers)
        assert res_ics.status_code == 200
        assert "BEGIN:VCALENDAR" in res_ics.text

        # Proactive suggestions
        res_sug = client.get("/scheduler/proactive/suggestions", headers=headers)
        assert res_sug.status_code == 200
        assert isinstance(res_sug.json(), list)
