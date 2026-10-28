import asyncio
import json
import re
import time
from typing import Any

from backend.core.config import get_settings
from backend.core.logging import get_logger
from backend.security.confirmation import confirmation_broker
from backend.security.permissions import AutonomyLevel, PermissionEngine, PermissionTier
from backend.security.taint import taint_tracker
from backend.storage.audit import audit_manager
from backend.tools.base import ToolResult
from backend.tools.registry import ToolRegistry, tool_registry

logger = get_logger("tools.executor")


class MalformedToolCallError(Exception):
    """Raised when model output cannot be parsed into a valid tool invocation."""

    pass


class ToolExecutionError(Exception):
    """Raised when tool execution fails unexpectedly."""

    pass


class ToolExecutor:
    """Orchestrates schema validation, permission checks, timeouts, and audit logging."""

    def __init__(
        self,
        registry: ToolRegistry | None = None,
        permission_engine: PermissionEngine | None = None,
    ) -> None:
        self.registry = registry or tool_registry
        self.permission_engine = permission_engine or PermissionEngine()

    def repair_json(self, raw: str) -> dict[str, Any]:
        """Repair loop for malformed model JSON outputs."""
        cleaned = raw.strip()

        # 1. Remove markdown fences
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()

        # 2. Direct JSON load attempt
        try:
            val = json.loads(cleaned)
            if isinstance(val, dict):
                return val
        except Exception:
            pass

        # 3. Regex extraction: match first { ... }
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            candidate = match.group(0)
            try:
                val = json.loads(candidate)
                if isinstance(val, dict):
                    return val
            except Exception:
                # Replace single quotes with double quotes (common LLM failure)
                fixed_quotes = re.sub(r"'([^']*)'", r'"\1"', candidate)
                try:
                    val = json.loads(fixed_quotes)
                    if isinstance(val, dict):
                        return val
                except Exception:
                    pass

        # 4. Repair unclosed braces if truncated
        if cleaned.startswith("{") and not cleaned.endswith("}"):
            try:
                val = json.loads(cleaned + "}")
                if isinstance(val, dict):
                    return val
            except Exception:
                pass

        raise MalformedToolCallError(
            f"Could not parse valid JSON arguments from model output: {raw[:120]}"
        )

    async def execute_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | str,
        autonomy_level: AutonomyLevel = AutonomyLevel.BALANCED,
        is_turbo_scoped: bool = False,
        is_kill_switch_active: bool = False,
        dry_run: bool = False,
        confirmed: bool = False,
        approval_id: str | None = None,
        turn_id: str | None = None,
        caller: str = "user",
    ) -> ToolResult:
        """Execute a tool with full validation, security gating, and audit logging."""
        t_start = time.perf_counter()
        is_kill_switch_active = is_kill_switch_active or get_settings().security.kill_switch_active

        # 1. Resolve Tool
        tool = self.registry.get(tool_name)
        if not tool:
            return ToolResult(
                tool_name=tool_name,
                tier=PermissionTier.T0,
                success=False,
                error=f"Tool '{tool_name}' not found in registry.",
            )

        from backend.security.private_mode import protected

        if protected() and (tool.__class__.__module__.endswith((".computer_use", ".desktop", ".forms")) or tool_name.startswith("operator_")):
            return ToolResult(tool_name=tool_name, tier=tool.tier, success=False,
                              error="Screen/UI tools paused while a private vault display is open")

        if not tool.is_enabled:
            return ToolResult(
                tool_name=tool_name,
                tier=tool.tier,
                success=False,
                error=f"Tool '{tool_name}' is currently disabled.",
            )

        # 2. Parse & Validate Arguments
        if isinstance(arguments, str):
            try:
                args_dict = self.repair_json(arguments)
            except MalformedToolCallError as err:
                return ToolResult(
                    tool_name=tool_name,
                    tier=tool.tier,
                    success=False,
                    error=str(err),
                )
        else:
            args_dict = arguments or {}

        # Validate required parameters
        schema = tool.parameters_schema
        required_fields = schema.get("required", [])
        missing = [req for req in required_fields if req not in args_dict]
        if missing:
            return ToolResult(
                tool_name=tool_name,
                tier=tool.tier,
                success=False,
                error=f"Missing required parameter(s): {', '.join(missing)}",
            )

        # 3. Security & Permission Evaluation
        audit_args = {key: "<redacted>" if key in tool.redacted_parameters else value for key, value in args_dict.items()}
        decision = self.permission_engine.evaluate(
            tier=tool.tier,
            autonomy_level=autonomy_level,
            is_turbo_scoped=is_turbo_scoped,
            is_kill_switch_active=is_kill_switch_active,
        )

        # Immediate Halt or Refusal
        if not decision.allowed:
            await audit_manager.log_audit(
                tier=tool.tier.value,
                action=f"tool_execution:{tool_name}",
                status="halted" if is_kill_switch_active else "denied",
                details=f"Reason: {decision.reason} | Args: {audit_args}",
                caller=caller,
            )
            return ToolResult(
                tool_name=tool_name,
                tier=tool.tier,
                success=False,
                error=decision.reason,
            )

        # 4. Taint & Confirmation Broker Gating
        is_tainted = taint_tracker.is_tainted(turn_id)
        taint_requires_confirmation = taint_tracker.requires_approval_under_taint(
            turn_id, tool.tier
        )
        needs_confirmation = decision.requires_confirmation or taint_requires_confirmation or tool.require_exact_approval

        # Scoped Trust Grant check (T2 only)
        if (
            needs_confirmation
            and tool.tier == PermissionTier.T2
            and not tool.require_exact_approval
            and not is_tainted
            and autonomy_level != AutonomyLevel.ASK_EVERYTHING
            and confirmation_broker.check_scoped_trust(tool.tier, tool_name, args_dict)
        ):
            needs_confirmation = False

        # T3 and T4 ALWAYS require confirmation every single time. Turbo never covers T3/T4.
        if tool.tier in (PermissionTier.T3, PermissionTier.T4):
            needs_confirmation = True

        # For untainted T0/T1, explicit confirmed=True satisfies confirmation
        if (
            needs_confirmation
            and not is_tainted
            and tool.tier not in (PermissionTier.T2, PermissionTier.T3, PermissionTier.T4)
            and confirmed
        ):
            needs_confirmation = False

        if needs_confirmation:
            if approval_id:
                try:
                    confirmation_broker.consume_approval(approval_id, tool_name, args_dict)
                except PermissionError as err:
                    await audit_manager.log_audit(
                        tier=tool.tier.value,
                        action=f"tool_execution:{tool_name}",
                        status="denied",
                        details=f"Approval validation failed: {err} | Args: {audit_args}",
                        caller=caller,
                    )
                    return ToolResult(
                        tool_name=tool_name,
                        tier=tool.tier,
                        success=False,
                        error=str(err),
                    )
            else:
                # No valid consumed approval; create pending approval via broker
                preview = await tool.dry_run(**args_dict)
                if tool.untrusted_output and turn_id:
                    taint_tracker.mark_tainted(turn_id, tool_name, "Preview contains untrusted source data")
                approval = confirmation_broker.create_request(
                    tool_name=tool_name,
                    arguments=args_dict,
                    tier=tool.tier,
                    human_readable_preview=preview,
                    trace_id=turn_id or "",
                )
                await audit_manager.log_audit(
                    tier=tool.tier.value,
                    action=f"tool_preview:{tool_name}",
                    status="pending_confirmation",
                    details=f"Approval requested [{approval.id}] for {tool_name} with args {audit_args}",
                    caller=caller,
                )
                return ToolResult(
                    tool_name=tool_name,
                    tier=tool.tier,
                    success=True,
                    requires_confirmation=True,
                    approval_id=approval.id,
                    preview=preview,
                    untrusted_output=tool.untrusted_output,
                    output=f"Action requires user confirmation before execution. Approval ID: {approval.id}",
                )

        # 5. Dry-Run Handling
        if dry_run:
            preview = await tool.dry_run(**args_dict)
            if tool.untrusted_output and turn_id:
                taint_tracker.mark_tainted(turn_id, tool_name, "Preview contains untrusted source data")
            return ToolResult(
                tool_name=tool_name,
                tier=tool.tier,
                success=True,
                preview=preview,
                untrusted_output=tool.untrusted_output,
                output="Simulated dry-run executed successfully.",
            )

        # 6. Real Execution with Timeout
        try:
            output = await asyncio.wait_for(
                tool.execute(**args_dict),
                timeout=tool.timeout_seconds,
            )
            elapsed_ms = round((time.perf_counter() - t_start) * 1000, 2)

            if tool.untrusted_output and turn_id:
                taint_tracker.mark_tainted(turn_id, tool_name, "Tool returned untrusted document excerpts")

            await audit_manager.log_audit(
                tier=tool.tier.value,
                action=f"tool_execution:{tool_name}",
                status="completed",
                details=f"Duration: {elapsed_ms}ms | Args: {audit_args}",
                caller=caller,
            )

            return ToolResult(
                tool_name=tool_name,
                tier=tool.tier,
                success=True,
                output=output,
                execution_time_ms=elapsed_ms,
                untrusted_output=tool.untrusted_output,
            )

        except TimeoutError:
            elapsed_ms = round((time.perf_counter() - t_start) * 1000, 2)
            error_msg = f"Tool '{tool_name}' timed out after {tool.timeout_seconds} seconds."
            await audit_manager.log_audit(
                tier=tool.tier.value,
                action=f"tool_execution:{tool_name}",
                status="timeout",
                details=error_msg,
                caller=caller,
            )
            return ToolResult(
                tool_name=tool_name,
                tier=tool.tier,
                success=False,
                error=error_msg,
                execution_time_ms=elapsed_ms,
            )

        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - t_start) * 1000, 2)
            logger.exception("Error executing tool %s: %s", tool_name, exc)
            await audit_manager.log_audit(
                tier=tool.tier.value,
                action=f"tool_execution:{tool_name}",
                status="error",
                details=str(exc),
                caller=caller,
            )
            return ToolResult(
                tool_name=tool_name,
                tier=tool.tier,
                success=False,
                error=str(exc),
                execution_time_ms=elapsed_ms,
            )


tool_executor = ToolExecutor()
