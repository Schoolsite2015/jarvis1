"""Controlled agent execution loop with state persistence, verification, and circuit breakers."""

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from backend.agent.planner import Plan
from backend.agent.subagents import get_subagent
from backend.agent.verifier import step_verifier
from backend.core.events import Event, event_bus
from backend.core.logging import get_logger
from backend.security.confirmation import ApprovalStatus, confirmation_broker
from backend.security.kill_switch import kill_switch
from backend.security.permissions import PermissionTier
from backend.storage.database import db_manager
from backend.tools.executor import tool_executor
from backend.tools.registry import tool_registry

logger = get_logger("agent.loop")


@dataclass
class AgentStep:
    """Represents a discrete step within an agent execution."""

    id: str
    execution_id: str
    step_index: int
    title: str
    tool_name: str
    arguments: dict[str, Any]
    status: str = "pending"  # pending, in_progress, verified, failed, skipped
    result: dict[str, Any] | None = None
    verification_result: str | None = None
    retry_count: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    completed_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "execution_id": self.execution_id,
            "step_index": self.step_index,
            "title": self.title,
            "tool_name": self.tool_name,
            "arguments": self.arguments,
            "status": self.status,
            "result": self.result,
            "verification_result": self.verification_result,
            "retry_count": self.retry_count,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
        }


@dataclass
class AgentExecution:
    """Represents a long-running, resumable agent plan execution."""

    id: str
    goal: str
    agent_type: str
    status: str = "pending"  # pending, running, paused, completed, failed, cancelled
    current_step_index: int = 0
    total_steps: int = 0
    steps: list[AgentStep] = field(default_factory=list)
    error_message: str | None = None
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "goal": self.goal,
            "agent_type": self.agent_type,
            "status": self.status,
            "current_step_index": self.current_step_index,
            "total_steps": self.total_steps,
            "steps": [s.to_dict() for s in self.steps],
            "error_message": self.error_message,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class AgentLoopController:
    """Manages the controlled execution of multi-step plans with state persistence."""

    def __init__(self) -> None:
        self._paused_executions: set[str] = set()
        self._cancelled_executions: set[str] = set()
        self.circuit_breaker_threshold: int = 3
        self.max_step_retries: int = 2
        self._execution_locks: dict[str, asyncio.Lock] = {}

    async def _emit(self, name: str, payload: dict[str, Any]) -> None:
        try:
            await event_bus.publish(Event(name=name, payload=payload))
        except Exception as exc:
            logger.debug("Failed publishing event %s: %s", name, exc)

    async def create_execution(self, plan: Plan) -> AgentExecution:
        """Initialize and persist an execution record from a plan."""
        execution_id = f"exec_{uuid.uuid4().hex[:12]}"
        now = datetime.now(UTC).isoformat()

        execution = AgentExecution(
            id=execution_id,
            goal=plan.goal,
            agent_type=plan.agent_type,
            status="pending",
            current_step_index=0,
            total_steps=len(plan.steps),
            created_at=now,
            updated_at=now,
        )

        steps: list[AgentStep] = []
        for p_step in plan.steps:
            step_id = f"step_{uuid.uuid4().hex[:12]}"
            step = AgentStep(
                id=step_id,
                execution_id=execution_id,
                step_index=p_step.index,
                title=p_step.title,
                tool_name=p_step.tool_name,
                arguments=p_step.arguments,
                status="pending",
                created_at=now,
            )
            steps.append(step)

        execution.steps = steps

        # Persist to SQLite
        await db_manager.execute_query(
            """
            INSERT INTO agent_executions
            (id, goal, agent_type, status, current_step_index, total_steps, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                execution.id,
                execution.goal,
                execution.agent_type,
                execution.status,
                execution.current_step_index,
                execution.total_steps,
                execution.created_at,
                execution.updated_at,
            ),
        )

        for s in steps:
            await db_manager.execute_query(
                """
                INSERT INTO agent_steps
                (id, execution_id, step_index, title, tool_name, arguments, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    s.id,
                    s.execution_id,
                    s.step_index,
                    s.title,
                    s.tool_name,
                    json.dumps(s.arguments),
                    s.status,
                    s.created_at,
                ),
            )

        await self._emit(
            "agent:plan_created",
            {
                "execution_id": execution.id,
                "goal": execution.goal,
                "agent_type": execution.agent_type,
                "total_steps": execution.total_steps,
            },
        )
        return execution

    async def run_execution(
        self,
        execution_id: str,
        max_runtime_seconds: int = 120,
    ) -> AgentExecution:
        """Prevent concurrent deliveries of one execution from repeating steps."""
        lock = self._execution_locks.setdefault(execution_id, asyncio.Lock())
        async with lock:
            return await self._run_execution_locked(execution_id, max_runtime_seconds)

    async def _run_execution_locked(self, execution_id: str, max_runtime_seconds: int) -> AgentExecution:
        execution = await self.get_execution(execution_id)
        if not execution:
            raise ValueError(f"Execution {execution_id} not found.")

        if execution.status in ("completed", "cancelled", "failed"):
            return execution

        if execution_id in self._paused_executions:
            return execution

        execution.status = "running"
        await self._update_execution_status(execution)

        subagent = get_subagent(execution.agent_type)
        start_time = time.monotonic()
        consecutive_failures = 0

        for step in execution.steps:
            if step.status == "verified":
                continue
            if step.status in ("in_progress", "failed"):
                execution.status = "failed"
                execution.error_message = "Interrupted or failed step requires inspection; side effects will not be replayed"
                await self._update_execution_status(execution)
                return execution

            # Check pause / cancel requests
            if execution_id in self._paused_executions:
                execution.status = "paused"
                await self._update_execution_status(execution)
                await self._emit("agent:paused", {"execution_id": execution_id})
                return execution

            if execution_id in self._cancelled_executions or kill_switch.is_halted:
                execution.status = "cancelled"
                execution.error_message = (
                    "Halted by kill switch" if kill_switch.is_halted else "Cancelled by user"
                )
                await self._update_execution_status(execution)
                await self._emit(
                    "agent:cancelled",
                    {"execution_id": execution_id, "reason": execution.error_message},
                )
                return execution

            # Check execution timeout
            if time.monotonic() - start_time > max_runtime_seconds:
                execution.status = "failed"
                execution.error_message = (
                    f"Execution exceeded timeout limit ({max_runtime_seconds}s)"
                )
                await self._update_execution_status(execution)
                await self._emit(
                    "agent:step_failed",
                    {"execution_id": execution_id, "error": execution.error_message},
                )
                return execution

            # Execute the step with independent verification and retry loop
            execution.current_step_index = step.step_index
            step_success = await self._execute_and_verify_step(step, subagent)

            if step_success:
                consecutive_failures = 0
            else:
                consecutive_failures += 1
                if consecutive_failures >= self.circuit_breaker_threshold:
                    execution.status = "paused"
                    execution.error_message = (
                        f"Circuit breaker tripped: "
                        f"{consecutive_failures} consecutive step failures."
                    )
                    await self._update_execution_status(execution)
                    await self._emit(
                        "agent:circuit_breaker_tripped",
                        {"execution_id": execution_id, "reason": execution.error_message},
                    )
                    return execution
                execution.status = "failed"
                execution.error_message = "Step failed; dependent steps were not executed"
                await self._update_execution_status(execution)
                return execution

        # Post-loop completion check
        if any(s.status == "failed" for s in execution.steps):
            execution.status = "failed"
            execution.error_message = "One or more steps failed verification."
            await self._update_execution_status(execution)
            return execution

        # All steps completed and verified
        execution.status = "completed"
        execution.error_message = None
        await self._update_execution_status(execution)
        await self._emit(
            "agent:completed",
            {
                "execution_id": execution_id,
                "goal": execution.goal,
                "total_steps": execution.total_steps,
            },
        )
        return execution

    async def _execute_and_verify_step(
        self,
        step: AgentStep,
        subagent: Any,
    ) -> bool:
        """Execute a single step, independently verify results, and handle bounded retries."""
        step.status = "in_progress"
        await self._update_step_db(step)

        await self._emit(
            "agent:step_started",
            {
                "execution_id": step.execution_id,
                "step_index": step.step_index,
                "title": step.title,
                "tool_name": step.tool_name,
            },
        )

        # 1. Check tool boundary permissions
        tool = tool_registry.get(step.tool_name)
        if not tool:
            step.status = "failed"
            step.verification_result = f"Tool '{step.tool_name}' not registered."
            await self._update_step_db(step)
            return False

        auth, reason = subagent.can_use_tool(step.tool_name, tool.tier)
        if not auth:
            step.status = "failed"
            step.verification_result = f"Subagent permission denied: {reason}"
            await self._update_step_db(step)
            return False

        # 2. Execution and Verification with retries
        attempts = self.max_step_retries + 1 if tool.tier == PermissionTier.T0 else 1
        for attempt in range(attempts):
            step.retry_count = attempt

            # Check kill switch before every retry attempt
            if kill_switch.is_halted or step.execution_id in self._cancelled_executions:
                step.status = "failed"
                step.verification_result = "Kill switch active; execution halted."
                await self._update_step_db(step)
                return False

            approval_id = None
            # Check scoped trust grant for T2 actions (trust grant or Turbo)
            has_scoped_trust = False
            if tool.tier == PermissionTier.T2 and confirmation_broker.check_scoped_trust(
                tool.tier, step.tool_name, step.arguments
            ):
                has_scoped_trust = True

            # T2 (unless covered by scoped trust grant), T3, and T4 REQUIRE broker confirmation
            if not has_scoped_trust and tool.tier in (
                PermissionTier.T2,
                PermissionTier.T3,
                PermissionTier.T4,
            ):
                preview = await tool.dry_run(**step.arguments)
                approval = confirmation_broker.create_request(
                    tool_name=step.tool_name,
                    arguments=step.arguments,
                    tier=tool.tier,
                    human_readable_preview=preview,
                    trace_id=step.execution_id,
                )
                step.status = "awaiting_approval"
                await self._update_step_db(step)
                await self._emit(
                    "agent:step_awaiting_approval",
                    {
                        "execution_id": step.execution_id,
                        "step_index": step.step_index,
                        "approval_id": approval.id,
                        "tool_name": step.tool_name,
                        "tier": tool.tier.value,
                        "preview": preview,
                        "expires_at": approval.expires_at,
                    },
                )
                # Pause execution and wait for human decision
                decision = await confirmation_broker.await_decision(approval.id, timeout=120.0)
                if decision.status != ApprovalStatus.APPROVED:
                    step.status = "denied" if decision.status == ApprovalStatus.DENIED else "failed"
                    step.verification_result = f"Step approval {decision.status.value}: {decision.decision_reason or 'Operation blocked'}"
                    await self._update_step_db(step)
                    await self._emit(
                        "agent:step_denied",
                        {
                            "execution_id": step.execution_id,
                            "step_index": step.step_index,
                            "status": decision.status.value,
                        },
                    )
                    return False

                approval_id = approval.id
                step.status = "in_progress"
                await self._update_step_db(step)

            # Execute via ToolExecutor with consumed approval
            tool_res = await tool_executor.execute_tool(
                tool_name=step.tool_name,
                arguments=step.arguments,
                approval_id=approval_id,
                caller=f"agent_{subagent.name}",
            )
            if not tool_res.success:
                result = {"status": "error", "error": tool_res.error or "Tool execution failed"}
            elif isinstance(tool_res.output, dict):
                result = tool_res.output
            else:
                result = {"status": "success", "output": tool_res.output}
            step.result = result

            # 3. Independent Verification Check
            verified, v_detail = await step_verifier.verify(
                tool_name=step.tool_name,
                arguments=step.arguments,
                result=result,
            )
            step.verification_result = v_detail

            await self._emit(
                "agent:step_verification",
                {
                    "execution_id": step.execution_id,
                    "step_index": step.step_index,
                    "verified": verified,
                    "details": v_detail,
                    "attempt": attempt + 1,
                },
            )

            if verified:
                step.status = "verified"
                step.completed_at = datetime.now(UTC).isoformat()
                await self._update_step_db(step)
                await self._emit(
                    "agent:step_completed",
                    {
                        "execution_id": step.execution_id,
                        "step_index": step.step_index,
                        "title": step.title,
                    },
                )
                return True

            # If verification failed and we have retries left, wait briefly and retry
            if attempt + 1 < attempts:
                logger.info(
                    "Step %d verification failed (%s). Retrying (attempt %d/%d)...",
                    step.step_index,
                    v_detail,
                    attempt + 1,
                    self.max_step_retries,
                )
                await asyncio.sleep(0.5)

        # Retries exhausted
        step.status = "failed"
        step.completed_at = datetime.now(UTC).isoformat()
        await self._update_step_db(step)
        await self._emit(
            "agent:step_failed",
            {
                "execution_id": step.execution_id,
                "step_index": step.step_index,
                "error": step.verification_result,
            },
        )
        return False

    async def pause_execution(self, execution_id: str) -> bool:
        """Signal an active execution to pause gracefully after its current step."""
        self._paused_executions.add(execution_id)
        exec_obj = await self.get_execution(execution_id)
        if exec_obj:
            exec_obj.status = "paused"
            await self._update_execution_status(exec_obj)
            return True
        return False

    async def resume_execution(self, execution_id: str) -> AgentExecution:
        """Resume a paused or interrupted execution."""
        self._paused_executions.discard(execution_id)
        exec_obj = await self.get_execution(execution_id)
        if exec_obj and exec_obj.status == "paused":
            exec_obj.status = "running"
            await self._update_execution_status(exec_obj)
        return await self.run_execution(execution_id)

    async def cancel_execution(self, execution_id: str) -> bool:
        """Cancel an execution and halt further step processing."""
        self._cancelled_executions.add(execution_id)
        exec_obj = await self.get_execution(execution_id)
        if exec_obj:
            exec_obj.status = "cancelled"
            exec_obj.error_message = "Cancelled by user"
            await self._update_execution_status(exec_obj)
            return True
        return False

    async def retry_step(self, execution_id: str, step_index: int) -> AgentStep:
        lock = self._execution_locks.setdefault(execution_id, asyncio.Lock())
        async with lock:
            return await self._retry_step_locked(execution_id, step_index)

    async def _retry_step_locked(self, execution_id: str, step_index: int) -> AgentStep:
        exec_obj = await self.get_execution(execution_id)
        if not exec_obj:
            raise ValueError(f"Execution {execution_id} not found.")

        target_step = next((s for s in exec_obj.steps if s.step_index == step_index), None)
        if not target_step:
            raise ValueError(f"Step {step_index} not found in execution {execution_id}.")
        if target_step.status == "verified":
            return target_step
        tool = tool_registry.get(target_step.tool_name)
        if tool and tool.tier != PermissionTier.T0 and target_step.status in ("failed", "in_progress"):
            raise ValueError("Side effect outcome is uncertain; inspect actual state and create a new reviewed task")

        subagent = get_subagent(exec_obj.agent_type)
        await self._execute_and_verify_step(target_step, subagent)
        return target_step

    async def get_execution(self, execution_id: str) -> AgentExecution | None:
        """Fetch execution and all associated steps from the SQLite database."""
        row = await db_manager.fetch_one(
            """
            SELECT id, goal, agent_type, status, current_step_index, total_steps,
                   error_message, created_at, updated_at
            FROM agent_executions WHERE id = ?;
            """,
            (execution_id,),
        )
        if not row:
            return None

        step_rows = await db_manager.fetch_all(
            """
            SELECT id, execution_id, step_index, title, tool_name, arguments,
                   status, result, verification_result, retry_count, created_at, completed_at
            FROM agent_steps WHERE execution_id = ? ORDER BY step_index ASC;
            """,
            (execution_id,),
        )

        steps: list[AgentStep] = []
        for s in step_rows:
            steps.append(
                AgentStep(
                    id=s["id"],
                    execution_id=s["execution_id"],
                    step_index=s["step_index"],
                    title=s["title"],
                    tool_name=s["tool_name"],
                    arguments=json.loads(s["arguments"]) if s["arguments"] else {},
                    status=s["status"],
                    result=json.loads(s["result"]) if s["result"] else None,
                    verification_result=s["verification_result"],
                    retry_count=s["retry_count"],
                    created_at=s["created_at"],
                    completed_at=s["completed_at"],
                )
            )

        return AgentExecution(
            id=row["id"],
            goal=row["goal"],
            agent_type=row["agent_type"],
            status=row["status"],
            current_step_index=row["current_step_index"],
            total_steps=row["total_steps"],
            steps=steps,
            error_message=row["error_message"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def list_executions(self, limit: int = 20) -> list[dict[str, Any]]:
        """List past and active execution sessions."""
        rows = await db_manager.fetch_all(
            """
            SELECT id, goal, agent_type, status, current_step_index, total_steps,
                   error_message, created_at, updated_at
            FROM agent_executions ORDER BY created_at DESC LIMIT ?;
            """,
            (limit,),
        )
        return [dict(r) for r in rows]

    async def _update_execution_status(self, execution: AgentExecution) -> None:
        execution.updated_at = datetime.now(UTC).isoformat()
        await db_manager.execute_query(
            """
            UPDATE agent_executions
            SET status = ?, current_step_index = ?, error_message = ?, updated_at = ?
            WHERE id = ?;
            """,
            (
                execution.status,
                execution.current_step_index,
                execution.error_message,
                execution.updated_at,
                execution.id,
            ),
        )

    async def _update_step_db(self, step: AgentStep) -> None:
        await db_manager.execute_query(
            """
            UPDATE agent_steps
            SET status = ?, result = ?, verification_result = ?, retry_count = ?, completed_at = ?
            WHERE id = ?;
            """,
            (
                step.status,
                json.dumps(step.result) if step.result else None,
                step.verification_result,
                step.retry_count,
                step.completed_at,
                step.id,
            ),
        )


loop_controller = AgentLoopController()
