# ADR 0009: Phase 8 Agent Planner, Multi-Step Execution Loop, Independent Verification, and Specialist Sub-Agents

- **Status**: Accepted
- **Date**: 2026-10-20
- **Context**:
  Complex user instructions often require multi-step tool sequences (e.g., researching a topic, creating folders, moving files, scheduling tasks, and querying system telemetry). Without a disciplined agent loop, autonomous execution easily diverges, executes unauthorized actions, or reports false positives ("demos masquerading as execution").
  
  Per [`AGENTS.md`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/AGENTS.md) and [`JARVIS_MASTER_PROMPT.md`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/JARVIS_MASTER_PROMPT.md), the agent execution subsystem must satisfy strict non-negotiable requirements:
  - **Reality Over Demos (§1.1 & §1.5)**: Never mark a step done without independent verification checking observable system or disk state.
  - **Controlled Execution Cycle (§1.2)**: Strict 8-stage sequence: `understand` -> `plan` -> `validate args` -> `permission check` -> `execute` -> `independent verification` -> `reflect/repair` -> `report`.
  - **Safety Boundaries & Limits (§2.2)**: Max steps (10), max execution time (120s), max step retries (2), circuit breaker tripping after 3 consecutive failures.
  - **Strict Permission Tiers (§2.1)**: Specialist sub-agents inherit and never exceed permission ceilings. Untrusted or read-only roles cannot invoke state-modifying or destructive tools.
  - **Global Kill Switch (§2.2)**: Active executions must instantly halt upon emergency kill switch activation.
  - **State Machine Persistence**: Plans and execution progress must persist in SQLite (`agent_executions`, `agent_steps`) to support pause, resume, cancel, and survival across process restarts.
  - **Scripted Reliability Harness**: Evaluation suite with 6 benchmark scenarios testing happy paths, verification failure handling, permission enforcement, circuit breaking, and kill switch interrupts.

- **Decision**:
  1. **Specialist Sub-Agents (`backend/agent/subagents.py`)**:
     - `SubAgent` base class enforcing role definitions, allowed tools allowlists, and maximum permission tier ceilings.
     - Six specialized profiles:
       - `SupervisorAgent` (T4 ceiling): Full-system orchestrator and general planner.
       - `ResearcherAgent` (T0 ceiling): Read-only web search, webpage fetching, transcript extraction, and knowledge querying.
       - `FileOrganizerAgent` (T4 ceiling): Local workspace file indexing, organization, moving, copying, and safe deletion.
       - `CoderAgent` (T2 ceiling): Codebase search, document reading, and documentation generation.
       - `SchedulerAgent` (T2 ceiling): Task management, routines, and webpage monitors.
       - `SystemAgent` (T2 ceiling): CPU, RAM, active processes, volume, and clipboard queries.
     - `can_use_tool()` validates both tool name allowlists and numeric tier hierarchy ceilings before execution.
  2. **Goal Planner (`backend/agent/planner.py`)**:
     - `GoalPlanner` selects the most appropriate specialist sub-agent based on user prompt intent.
     - Generates structured JSON plans matching a strict step schema (`index`, `title`, `tool_name`, `arguments`, `expected_verification`) via Ollama LLM provider.
     - Implements deterministic heuristic plan fallback when the local model is offline or returns malformed structures.
     - Validates all planned steps against `ToolRegistry` and the assigned sub-agent's permission boundaries.
  3. **Independent Step Verifier (`backend/agent/verifier.py`)**:
     - `StepVerifier` performs decoupled post-execution checks against observable system and disk state:
       - `create_folder`: verifies directory exists on filesystem.
       - `move_file`: verifies destination file exists and source file has been removed.
       - `copy_file`: verifies both destination and source files exist with matching file sizes.
       - `safe_delete`: verifies target file no longer exists in original location and is moved to recycle bin.
       - `generate_document`: verifies created document exists on disk with non-zero size.
       - `create_task`: queries SQLite database to verify new task was persisted.
       - `page_monitor`: queries SQLite database to verify monitor record was stored.
       - Search and system tools: verifies structured non-empty results from actual tool outputs.
  4. **Multi-Step Execution Loop (`backend/agent/loop.py`)**:
     - Manages multi-step plans with explicit state machine (`pending`, `running`, `paused`, `completed`, `failed`, `cancelled`).
     - Enforces circuit breaker tripping upon 3 consecutive failures.
     - Automatic retries (up to 2 per step) with error logging.
     - Subscribes to and checks `KillSwitchManager` before and after every step.
     - Emits structured progress events on `EventBus` (`agent:plan_created`, `agent:step_started`, `agent:step_completed`, `agent:step_failed`, `agent:circuit_breaker_tripped`, `agent:completed`, `agent:failed`).
     - Supports live control: `pause()`, `resume()`, `cancel()`, and `retry_failed()`.
  5. **SQLite Persistence & Migration 4 (`backend/storage/migrations.py`)**:
     - Added migration `0004_agent_executions_and_steps`:
       - `agent_executions`: stores goal, agent_type, status, current_step_index, step_count, error_message, created_at, updated_at.
       - `agent_steps`: stores execution_id, step_index, title, tool_name, arguments_json, result_json, status, error_message, retry_count, verified, verification_notes, started_at, completed_at.
  6. **Evaluation Harness (`backend/agent/eval_harness.py`)**:
     - 6 scripted benchmark scenarios:
       1. Research query planning and dispatch.
       2. File organization workflow (folder creation, file move, verification).
       3. Verification failure handling (discrepancy caught when file missing).
       4. Unauthorized tool ceiling enforcement (Researcher blocked from T2 file creation).
       5. Circuit breaker tripping after consecutive step errors.
       6. Global kill switch immediate execution interruption.
  7. **REST APIs & UI Endpoints (`backend/api/app.py`)**:
     - Routes: `/agent/plan`, `/agent/execute`, `/agent/executions`, `/agent/executions/{id}`, `/agent/executions/{id}/pause`, `/agent/executions/{id}/resume`, `/agent/executions/{id}/cancel`, `/agent/executions/{id}/retry`, `/agent/subagents`, `/agent/scenarios/run`.

- **Consequences**:
  - Complex tasks are safely orchestrated without user micromanagement, yet with deterministic guardrails.
  - Independent verification guarantees that fake successes are impossible; state changes must exist in reality.
  - Specialist sub-agents prevent tool confusion and eliminate the risk of privilege escalation.
  - Plans and steps survive process restarts, power interruptions, and can be inspected in the audit trail.
