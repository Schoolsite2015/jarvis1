# ADR 0012: Autonomous Scheduler, Notification Delivery, Morning Briefing, and Student Life Tracker (Phase 10)

## Status
Accepted

## Context
JARVIS requires an autonomous, persistent local scheduler that handles recurring routines, reminders, alarms, and timers without depending on cloud SaaS services or external schedulers. Key requirements and security constraints:
1. **Persistence & Restart Survivability**: Scheduled jobs must survive application crashes and OS restarts with atomic SQLite state management.
2. **Missed-Run Downtime Recovery**: When JARVIS starts after system downtime, it must detect missed jobs and execute or mark them per policy (`fire_on_boot` vs `mark_missed`) with clear indicators, avoiding spam loops.
3. **Timezone & Recurrence**: All scheduling defaults to `Asia/Kolkata` with standard 5-field cron parsing and interval support that is daylight-saving and timezone-aware.
4. **Duplicate-Fire Prevention**: Multi-worker or concurrent ticks must never execute a scheduled job twice on the same tick; atomic compare-and-swap on SQLite `next_run_at` must guarantee single execution.
5. **Security Gating (ConfirmationBroker)**: Scheduled jobs requesting actions beyond T1 (T2 state modifications, T3 external side-effects, T4 destructive actions) MUST NOT execute autonomously. They must create an approval request in `ConfirmationBroker` and pause with `pending_approval` status until user confirmation.
6. **Multi-Channel Notification Delivery**: Alerts must deliver to HUD WebSocket, Windows OS toast (PowerShell WinRT), and Windows TTS voice with channel-level fault isolation.
7. **Morning Briefing & End-of-Day Summary**: Synthesize tactical environmental, task, academic, and system telemetry with transparent source citations (`[Source: Open-Meteo Public API]`, `[Source: Local SQLite Tasks]`, `[Source: Local Scheduler]`, `[Source: Student Life DB]`, `[Source: Windows psutil]`).
8. **Student Life Basics & RFC 5545**: Track assignments, exams, and Pomodoro study sessions; provide decoupled `CalendarProvider` with pure standard library RFC 5545 iCalendar (`.ics`) import/export rather than coupling to Google Calendar OAuth.
9. **Proactive Suggestion Engine**: Proactively identify overdue directives, impending deadlines (<48h), and system resource pressure (>85% RAM). Strictly read-only and notify-only; never mutates data or executes tools autonomously.

## Decision
1. **Database Schema (`0005_scheduler_and_student_life`)**: Added tables `scheduled_jobs`, `job_execution_logs`, `student_assignments`, `study_sessions`, and `briefing_logs` with WAL mode and foreign key cascading. Included in `wipe_system_data` for "everything" scope.
2. **Atomic Optimistic Locking**: Scheduler implements `_atomic_claim_and_advance` using atomic SQL `WHERE id = ? AND state = 'active' AND next_run_at = ?`, mathematically guaranteeing single execution even under concurrent tick invocations.
3. **Follow-Up State Machine**: Reminders support follow-up tracking (`waiting_user_done`, `snoozed`, `acknowledged`) and operator linkage (`linked_workflow_id`, `linked_artifact_id`).
4. **Hard Security Broker Enforcement**: The scheduler inspects tool tiers in `tool_registry`. When a scheduled routine requests a T2+ tool, it calls `confirmation_broker.request_confirmation(...)`, logs `pending_approval`, and alerts the HUD without running the tool.
5. **Decoupled Calendar Provider**: Implemented `IcsCalendarProvider` compliant with RFC 5545 (VCALENDAR / VEVENT) without adding third-party unpinned packages, leaving an abstract `CalendarProvider` interface for future OAuth integrations.
6. **HUD Subsystem Expansion**: Created 3 dedicated HUD panels (`RemindersSchedulerPanel`, `BriefingPanel`, `StudentDashboardPanel`) connected via authenticated REST APIs and WebSockets, tested with Vitest and Playwright.

## Consequences
- Full autonomous routine and reminder lifecycle surviving restarts.
- Zero autonomous bypass of the ConfirmationBroker: scheduled routines are as strictly permission-gated as user chat inputs.
- Transparent source attribution on every briefing item.
- Decoupled RFC 5545 import/export enables university timetable sync without Google OAuth complexity.
- Strict read-only guarantee for proactive intelligence.
