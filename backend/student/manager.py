"""Student Life manager: assignment and exam tracking, Pomodoro study sessions, and ICS sync."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from backend.core.logging import get_logger
from backend.storage.database import DatabaseManager, db
from backend.student.calendar_provider import CalendarEvent, ics_provider

logger = get_logger("student.manager")


class StudentManager:
    """Manages student academic deadlines, focus timers, and calendar sync."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db

    # =========================================================================
    # 1. Assignment & Exam Tracker
    # =========================================================================

    async def create_assignment(
        self,
        course: str,
        title: str,
        due_at: str,
        description: str = "",
        item_type: str = "assignment",
        weight_pct: float = 0.0,
        priority: str = "medium",
    ) -> dict[str, Any]:
        """Create a new tracked academic assignment or exam."""
        asgn_id = f"asgn-{uuid.uuid4().hex[:8]}"
        now_iso = datetime.now(UTC).isoformat()

        sql = """
        INSERT INTO student_assignments (
            id, course, title, description, item_type, due_at, weight_pct, priority,
            status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?);
        """
        await self.db.execute_query(
            sql,
            (
                asgn_id,
                course.strip(),
                title.strip(),
                description.strip(),
                item_type.lower(),
                due_at.strip(),
                weight_pct,
                priority.lower(),
                now_iso,
                now_iso,
            ),
        )

        logger.info("Created %s %s: '%s' for %s", item_type, asgn_id, title, course)
        return await self.get_assignment(asgn_id) or {}

    async def get_assignment(self, asgn_id: str) -> dict[str, Any] | None:
        """Fetch single assignment by ID."""
        row = await self.db.fetch_one("SELECT * FROM student_assignments WHERE id = ?;", (asgn_id,))
        if not row:
            return None
        return {
            "id": str(row["id"]),
            "course": str(row["course"]),
            "title": str(row["title"]),
            "description": str(row["description"]),
            "item_type": str(row["item_type"]),
            "due_at": str(row["due_at"]),
            "weight_pct": float(row["weight_pct"]),
            "priority": str(row["priority"]),
            "status": str(row["status"]),
            "grade": str(row["grade"]) if row["grade"] else None,
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }

    async def list_assignments(
        self,
        status: str | None = None,
        course: str | None = None,
        item_type: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """List assignments with optional filters."""
        clauses = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if course:
            clauses.append("course = ?")
            params.append(course)
        if item_type:
            clauses.append("item_type = ?")
            params.append(item_type)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM student_assignments {where} ORDER BY due_at ASC LIMIT ?;"
        params.append(limit)

        rows = await self.db.fetch_all(sql, tuple(params))
        return [
            {
                "id": str(r["id"]),
                "course": str(r["course"]),
                "title": str(r["title"]),
                "description": str(r["description"]),
                "item_type": str(r["item_type"]),
                "due_at": str(r["due_at"]),
                "weight_pct": float(r["weight_pct"]),
                "priority": str(r["priority"]),
                "status": str(r["status"]),
                "grade": str(r["grade"]) if r["grade"] else None,
                "created_at": str(r["created_at"]),
                "updated_at": str(r["updated_at"]),
            }
            for r in rows
        ]

    async def update_assignment(
        self,
        asgn_id: str,
        status: str | None = None,
        grade: str | None = None,
        priority: str | None = None,
        due_at: str | None = None,
    ) -> dict[str, Any] | None:
        """Update status, grade, or deadline of an assignment."""
        existing = await self.get_assignment(asgn_id)
        if not existing:
            return None

        new_status = status or existing["status"]
        new_grade = grade if grade is not None else existing["grade"]
        new_priority = priority or existing["priority"]
        new_due = due_at or existing["due_at"]
        now_iso = datetime.now(UTC).isoformat()

        sql = """
        UPDATE student_assignments
        SET status = ?, grade = ?, priority = ?, due_at = ?, updated_at = ?
        WHERE id = ?;
        """
        await self.db.execute_query(
            sql, (new_status, new_grade, new_priority, new_due, now_iso, asgn_id)
        )
        return await self.get_assignment(asgn_id)

    async def delete_assignment(self, asgn_id: str) -> bool:
        """Delete an assignment."""
        sql = "DELETE FROM student_assignments WHERE id = ?;"
        affected = await self.db.execute_query(sql, (asgn_id,))
        return affected > 0

    async def get_due_this_week(self) -> list[dict[str, Any]]:
        """Return assignments and exams due in the next 7 days that are not completed."""
        now_dt = datetime.now(UTC)
        end_dt = now_dt + timedelta(days=7)
        now_iso = now_dt.isoformat()
        end_iso = end_dt.isoformat()

        sql = """
        SELECT * FROM student_assignments
        WHERE status != 'submitted' AND status != 'graded'
          AND due_at >= ? AND due_at <= ?
        ORDER BY due_at ASC;
        """
        rows = await self.db.fetch_all(sql, (now_iso, end_iso))
        return [
            {
                "id": str(r["id"]),
                "course": str(r["course"]),
                "title": str(r["title"]),
                "description": str(r["description"]),
                "item_type": str(r["item_type"]),
                "due_at": str(r["due_at"]),
                "priority": str(r["priority"]),
                "status": str(r["status"]),
            }
            for r in rows
        ]

    # =========================================================================
    # 2. Pomodoro & Study Focus Timer
    # =========================================================================

    async def start_study_session(
        self,
        course: str = "General",
        topic: str = "",
        target_minutes: int = 25,
        mode: str = "pomodoro",
    ) -> dict[str, Any]:
        """Start a new active focus/study session."""
        session_id = f"study-{uuid.uuid4().hex[:8]}"
        now_iso = datetime.now(UTC).isoformat()

        sql = """
        INSERT INTO study_sessions (
            id, course, topic, target_duration_minutes, actual_duration_seconds,
            mode, status, started_at
        ) VALUES (?, ?, ?, ?, 0, ?, 'in_progress', ?);
        """
        await self.db.execute_query(
            sql, (session_id, course.strip(), topic.strip(), target_minutes, mode, now_iso)
        )
        return {
            "id": session_id,
            "course": course,
            "topic": topic,
            "target_duration_minutes": target_minutes,
            "actual_duration_seconds": 0,
            "mode": mode,
            "status": "in_progress",
            "started_at": now_iso,
        }

    async def stop_study_session(
        self,
        session_id: str,
        completed: bool = True,
        actual_seconds: int | None = None,
    ) -> dict[str, Any] | None:
        """Complete or stop an active study session and save actual focus time."""
        row = await self.db.fetch_one("SELECT * FROM study_sessions WHERE id = ?;", (session_id,))
        if not row:
            return None

        now_dt = datetime.now(UTC)
        start_dt = datetime.fromisoformat(str(row["started_at"]).replace("Z", "+00:00"))
        duration = (
            actual_seconds
            if actual_seconds is not None
            else int((now_dt - start_dt).total_seconds())
        )
        new_status = "completed" if completed else "abandoned"
        now_iso = now_dt.isoformat()

        sql = "UPDATE study_sessions SET actual_duration_seconds = ?, status = ?, ended_at = ? WHERE id = ?;"
        await self.db.execute_query(sql, (duration, new_status, now_iso, session_id))

        return {
            "id": session_id,
            "course": str(row["course"]),
            "topic": str(row["topic"]),
            "actual_duration_seconds": duration,
            "status": new_status,
            "ended_at": now_iso,
        }

    async def get_today_study_seconds(self) -> int:
        """Sum total study focus seconds recorded today in UTC."""
        today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0).isoformat()
        sql = """
        SELECT SUM(actual_duration_seconds) as total_sec FROM study_sessions
        WHERE started_at >= ? AND status = 'completed';
        """
        row = await self.db.fetch_one(sql, (today_start,))
        return int(row["total_sec"]) if row and row["total_sec"] else 0

    # =========================================================================
    # 3. RFC 5545 ICS Import / Export
    # =========================================================================

    async def export_schedule_ics(self) -> str:
        """Export all assignments, exams, and routines as an RFC 5545 iCalendar string."""
        assignments = await self.list_assignments(limit=500)
        events: list[CalendarEvent] = []

        for a in assignments:
            events.append(
                CalendarEvent(
                    uid=f"{a['id']}@jarvis.local",
                    title=f"[{a['course']}] {a['title']}",
                    start_time=a["due_at"],
                    description=a["description"]
                    or f"Type: {a['item_type']}, Priority: {a['priority']}",
                )
            )

        return ics_provider.export_to_ics(events)

    async def import_schedule_ics(self, ics_text: str) -> dict[str, int]:
        """Import an RFC 5545 iCalendar string into tracked assignments and reminders."""
        events = ics_provider.import_from_ics(ics_text)
        imported_count = 0

        for ev in events:
            # Parse course if bracketed, e.g. "[CS101] Midterm Exam"
            course = "General"
            title = ev.title
            if title.startswith("[") and "]" in title:
                course = title[1 : title.index("]")].strip()
                title = title[title.index("]") + 1 :].strip()

            item_type = (
                "exam"
                if "exam" in title.lower() or "midterm" in title.lower() or "final" in title.lower()
                else "assignment"
            )
            await self.create_assignment(
                course=course,
                title=title,
                due_at=ev.start_time,
                description=ev.description,
                item_type=item_type,
            )
            imported_count += 1

        return {"total_imported": imported_count}


student_manager = StudentManager()
