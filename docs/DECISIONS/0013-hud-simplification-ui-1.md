# ADR 0013: UI-1 HUD Simplification and Clean UX Architecture

## Status
Accepted

## Context
The Phase 1–9.5 JARVIS interface evolved through multiple incremental phases with tactical military/sci-fi visual elements ("Mark-LXXXV", arc reactor matrix, tactical radar, orb-cycle demo buttons, 12 top-level tabs, and simulated execution telemetry cards). While visually striking, these decorative elements added visual noise, cluttered daily workflows, and included simulated metrics (`0.42s · 128 tok · 32.4 tok/s`) that contradicted the project's permanent reality-over-demos contract (`AGENTS.md` §1).

Additionally, when disconnected, multiple duplicate "Auth Required" toasts were emitted instead of providing a calm, actionable setup flow.

## Decision
1. **Removed Completely (Zero Simulated or Movie-Prop Elements)**:
   - Eliminated `TacticalRadar.tsx`, `HardwareTelemetry.tsx` matrix, Mark-LXXXV crests, fake arc-reactor metrics (quantum logic, sat link, core temp, inference buffer, grid, resolve).
   - Eliminated orb cycle demo buttons (idle/listening/thinking/speaking/error).
   - Eliminated fake telemetry cards under chat messages.
   - Removed filmic scanline overlay by default.

2. **Consolidated into 6 Clean Primary Sections via Slim Left Navigation**:
   - `HOME`: Large chat column (min 14px body typography, system fonts), small real status orb indicator next to input, push-to-talk mic button, Stop button when streaming. Prominent inline pending approval banner (`HomeApprovalCard`) at top when actions await confirmation (supporting A/D keyboard shortcuts). Slim active run progress card (`ActiveRunCard`) when agent or computer-use is active. Collapsible `TodaySidebar` with daily briefing synthesis, next 3 reminders, and "due this week" academic tracker.
   - `TASKS`: Segmented control for Reminders & Scheduler, Student Life, and Briefings.
   - `ACTIVITY`: Approvals queue, Append-only Audit ledger (with JSON/CSV export), Agent executions loop, Computer-Use automation log, and clean placeholder for Phase 11 Desktop Operator workflows.
   - `MEMORY & FILES`: Long-Term neural memories (with True Wipe T4 confirmation modal), Knowledge Base status, and Snapshots.
   - `RESEARCH`: Web/ArXiv search with citations, deep reports, YouTube transcripts, and page monitors.
   - `SETTINGS`: Full-page configuration covering Models & AI Brain role mapping (fast/deep/vision), Voice & Speech stack, Autonomy & Trust Grants, Security Allowlists, System Health & Diagnostics (real hardware metrics or "—" when disconnected), Data & Privacy, and Weather Location.

3. **Connection & Error UX**:
   - Replaced duplicate auth toasts with `SetupConnectionCard` displaying PowerShell initialization command (`scripts\dev.ps1`) with a one-click copy button, token input, and Retry Connection button.
   - Implemented toast deduplication, max 3 notifications, and 4-second auto-dismiss for non-critical alerts.

4. **Multi-Resolution and Accessibility Hardening**:
   - Verified clean visual layouts across 1920x1080, 1366x768, and 1024x768 without horizontal scrollbars or clipping.
   - Evaluated all 6 sections with axe-core: 0 accessibility rule violations.
   - Complete network isolation verified with 0 external outbound requests.

## Consequences
- Clean, focused interface suitable for daily productive use.
- Every metric displayed on screen is backed by real local APIs (`psutil`, SQLite, Ollama).
- Clear visual hierarchy and human-in-the-loop confirmation cues.
