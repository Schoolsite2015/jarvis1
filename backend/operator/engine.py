"""Workflow execution engine for Desktop Operator.

Coordinates declarative recipes, trust grants, independent step verifications,
artifact tracking, and the follow-up state machine for safe desktop automation.
"""

import asyncio
import contextlib
import json
import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from backend.core.logging import get_logger
from backend.operator.adapters.notepad import NotepadAdapter
from backend.operator.adapters.whatsapp import WhatsAppAdapter
from backend.operator.adapters.window_manager import WindowManagerAdapter
from backend.operator.execution import desktop_lock, execute_once
from backend.operator.models import (
    ExtractedSlots,
    RecipeStep,
    WorkflowRecipe,
    WorkflowRunState,
)
from backend.operator.recipe_loader import get_recipe
from backend.scheduler.engine import scheduler_engine
from backend.security.confirmation import confirmation_broker
from backend.security.kill_switch import kill_switch
from backend.security.permissions import PermissionTier
from backend.security.private_mode import browser_shield
from backend.storage.audit import audit_manager
from backend.storage.operator import (
    artifact_registry,
    contact_manager,
    whatsapp_tracker,
    workflow_run_store,
)
from backend.tools.snapshots import SnapshotManager

logger = get_logger("operator.engine")


class OperatorEngine:
    """Core desktop automation engine coordinating recipes and verifications."""

    def __init__(self) -> None:
        self.notepad = NotepadAdapter()
        self.whatsapp = WhatsAppAdapter()
        self.window_mgr = WindowManagerAdapter()
        self.snapshots = SnapshotManager()
        self.pending_clarification: dict[str, Any] | None = None
        self.last_completed_action: dict[str, Any] | None = None
        self._active_tasks: set[asyncio.Task[Any]] = set()
        self._target_process_ids: list[int] = []
        self._stop_epoch = 0
        self._authorization = "policy_or_scoped_grant"

    def cancel_all(self) -> None:
        self._stop_epoch += 1
        self.notepad.release_inputs()
        for task in list(self._active_tasks):
            task.cancel()

    async def stop_all(self) -> None:
        tasks = [task for task in self._active_tasks if task is not asyncio.current_task()]
        self.cancel_all()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _publish_progress(self, state: WorkflowRunState, recipe: WorkflowRecipe) -> None:
        from backend.api.websocket import ws_manager

        await ws_manager.broadcast({"type": "operator_command_result", "result": {
            "run_id": state.id, "recipe": recipe.recipe_name, "status": state.status,
            "current_step_idx": state.current_step_idx, "total_steps": len(recipe.steps),
        }})

    async def _audit_step(self, step: RecipeStep, state: WorkflowRunState, status: str) -> None:
        await audit_manager.log_audit(
            tier="T4" if state.slots.get("has_unsaved_changes") else step.risk_tier,
            action=f"operator_step:{step.tool_name}", status=status, caller="desktop_operator",
            details=json.dumps({"run_id": state.id, "step_id": step.step_id,
                                "approval": self._authorization,
                                "parameters": {name: "<redacted>" for name in step.args_template}}),
        )

    async def _desktop_call(self, function: Any, *args: Any, **kwargs: Any) -> Any:
        process = subprocess.Popen(
            [sys.executable, "-m", "backend.operator.worker"], shell=False,
            cwd=Path(__file__).resolve().parents[2], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        request = json.dumps({"operation": function.__name__, "args": args, "kwargs": kwargs,
                              "process_ids": self._target_process_ids})
        worker = asyncio.create_task(asyncio.to_thread(process.communicate, request, timeout=20))
        try:
            output, diagnostic = await asyncio.shield(worker)
            if process.returncode:
                raise RuntimeError("Desktop helper unavailable; no action will be replayed")
            result = json.loads(output)
            if not result["ok"]:
                raise RuntimeError(result["error"])
            return result["result"]
        except asyncio.CancelledError:
            self.notepad.release_inputs()
            if process.poll() is None:
                process.terminate()
            with contextlib.suppress(Exception):
                await worker
            raise
        except subprocess.TimeoutExpired as exc:
            process.kill()
            await asyncio.to_thread(process.communicate)
            self.notepad.release_inputs()
            raise TimeoutError("Desktop helper timeout; uncertain action will not be replayed") from exc

    def get_capabilities(self) -> dict[str, Any]:
        """Return a formatted list of all active desktop automation recipes."""
        from backend.operator.recipe_loader import load_recipes

        recipes = load_recipes()
        formatted_list = []
        for name, r in sorted(recipes.items()):
            formatted_list.append(f"- **{name}**: {r.description}")

        msg = "Here is what I can do on your desktop:\n" + "\n".join(formatted_list)
        return {
            "status": "success",
            "message": msg,
            "recipes": [
                {"name": name, "description": r.description, "slots": r.required_slots}
                for name, r in recipes.items()
            ],
        }

    async def undo_last_action(self) -> dict[str, Any]:
        """Undo the last file creation or window operation where feasible."""
        if kill_switch.is_halted:
            return {"status": "cancelled", "message": "Emergency stop is active"}
        if not self.last_completed_action:
            return {
                "status": "nothing_to_undo",
                "message": "No recent reversible action to undo.",
            }

        act = self.last_completed_action
        if act.get("type") == "file_creation":
            file_path = Path(act["path"])
            if file_path.exists():
                art = await artifact_registry.find_by_canonical_path(str(file_path))
                if not art:
                    return {"status": "failed", "message": "Undo target has no tracked artifact"}
                preview = f"Move '{art.canonical_path}' to Windows Recycle Bin with a safety snapshot"
                approval = confirmation_broker.request_confirmation(
                    caller="desktop_operator", tool_name="operator_recycle_file",
                    parameters={"artifact_id": art.id, "path": art.canonical_path, "run_id": "undo"},
                    tier=PermissionTier.T4,
                    preview={"description": preview, "action": "delete", "artifact_id": art.id},
                )
                return {"status": "waiting_approval", "approval_id": approval.id, "tier": "T4",
                        "recipe": "operator_recycle_file", "preview": preview}
            return {
                "status": "undone",
                "message": f"File '{file_path.name}' was already removed.",
            }

        elif act.get("type") == "window_control":
            prev_action = str(act.get("action") or "")
            app_name = act.get("app")
            reverse_map = {
                "minimize": "restore",
                "maximize": "restore",
                "snap_left": "snap_right",
                "snap_right": "snap_left",
            }
            rev_action = reverse_map.get(prev_action, "restore")
            try:
                res = self.window_mgr.execute_window_action(cast(Any, rev_action), app_name)
                return {
                    "status": "undone",
                    "message": f"Undid window control: Executed '{rev_action}' for '{app_name or 'active window'}'.",
                    "result": res,
                }
            except Exception as e:
                return {
                    "status": "error",
                    "message": f"Failed reversing window action for '{app_name}': {e}",
                }

        return {
            "status": "unsupported",
            "message": f"Undo not supported for action type '{act.get('type')}'.",
        }

    def has_pending_clarification(self) -> bool:
        """Check if engine is waiting for user answer to a clarification question."""
        return self.pending_clarification is not None

    async def resolve_clarification(self, answer: str) -> dict[str, Any]:
        """Fill missing slot from user follow-up answer and execute workflow."""
        if not self.pending_clarification:
            return {"status": "error", "message": "No pending clarification"}

        pending = self.pending_clarification
        self.pending_clarification = None
        slots: ExtractedSlots = pending["slots"]
        missing: list[str] = pending["missing_slots"]
        target_slot = missing[0] if missing else "file_name"

        clean = answer.strip().strip("\"'")
        if target_slot == "file_name":
            if "." not in clean:
                clean += ".txt"
            slots.file_name = clean
        elif target_slot == "content":
            slots.content = clean
        elif target_slot == "contact":
            slots.contact = clean
        elif target_slot == "message":
            slots.message = clean
        elif target_slot == "folder":
            slots.folder = clean

        slots.missing_slots = [m for m in missing if m != target_slot]
        slots.clarification_question = None

        recipe_name = slots.action.value
        recipe = get_recipe(recipe_name)
        if not recipe:
            return {
                "status": "unsupported",
                "message": f"No declarative workflow recipe defined for '{slots.action.value}'.",
            }
        return await self.start_workflow(recipe, slots)

    async def handle_user_command(
        self, raw_prompt: str, task_id: str | None = None, *, device_context: str = "operator_api"
    ) -> dict[str, Any]:
        from backend.operator.device_routing import device_router

        command_id = task_id or str(uuid.uuid4())

        async def routed() -> dict[str, Any]:
            plan = device_router.plan(raw_prompt, device_context)
            if plan.question:
                return {"status": "clarification_needed", "question": plan.question, "device": None}
            if plan.device == "android":
                from backend.phone_control import route_phone_prompt

                return await route_phone_prompt(plan.prompt, plan.action, command_id)
            if plan.unavailable_reason:
                return {"status": "unsupported", "device": plan.device, "message": plan.unavailable_reason}
            if plan.action == "stop":
                from backend.api.websocket import halt_all_actions

                await halt_all_actions("operator_api")
                return {"status": "cancelled", "device": "all", "message": "Operator actions stopped."}
            return {**await self._handle_user_command(plan.prompt), "device": "pc"}

        return await execute_once(command_id, raw_prompt, routed)

    async def _handle_user_command(self, raw_prompt: str) -> dict[str, Any]:
        """Entry point for natural-language desktop operator commands with hybrid extraction."""
        norm = raw_prompt.lower().strip()

        # 0A. Capabilities check
        if any(
            q in norm
            for q in (
                "what can you do",
                "kya kar sakte ho",
                "what can jarvis do",
                "list capabilities",
                "show capabilities",
                "list recipes",
                "help me with operator",
            )
        ):
            return self.get_capabilities()

        # 0B. Undo check
        if norm in (
            "undo",
            "undo that",
            "undo last action",
            "undo karo",
            "wapas lo",
            "pichla action wapas lo",
        ):
            return await self.undo_last_action()

        from backend.operator.slots import extract_slots_hybrid

        slots = await extract_slots_hybrid(raw_prompt)

        # If required slots are missing, return clarification question and track state
        if slots.missing_slots and slots.clarification_question:
            self.pending_clarification = {
                "slots": slots,
                "missing_slots": slots.missing_slots,
                "raw_prompt": raw_prompt,
            }
            return {
                "status": "clarification_needed",
                "action": slots.action.value,
                "missing_slots": slots.missing_slots,
                "question": slots.clarification_question,
                "raw_prompt": raw_prompt,
            }

        # Map action to declarative recipe
        recipe_name = slots.action.value
        recipe = get_recipe(recipe_name)
        if not recipe:
            return {
                "status": "unsupported",
                "message": f"No declarative workflow recipe defined for '{slots.action.value}'.",
                "slots": slots.model_dump(),
            }

        # Run workflow
        return await self.start_workflow(recipe, slots)

    async def start_workflow(self, recipe: WorkflowRecipe, slots: ExtractedSlots) -> dict[str, Any]:
        """Instantiate and execute or queue a declarative workflow recipe."""
        if kill_switch.is_halted:
            return {"status": "cancelled", "message": "Emergency stop is active"}
        if recipe.recipe_name == "whatsapp_send" and (not slots.contact or not slots.message):
            missing = "contact" if not slots.contact else "message"
            question = "Who would you like to message on WhatsApp?" if missing == "contact" else f"What message should I send to {slots.contact} on WhatsApp?"
            slots.missing_slots = [missing]
            slots.clarification_question = question
            self.pending_clarification = {"slots": slots, "missing_slots": [missing], "raw_prompt": slots.raw_prompt}
            return {"status": "clarification_needed", "action": slots.action.value,
                    "missing_slots": [missing], "question": question, "raw_prompt": slots.raw_prompt}
        run_id = f"run-{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(UTC).isoformat()
        slot_dict = slots.model_dump()

        # Pre-resolve WhatsApp recipients before queuing a T3 confirmation ticket so
        # the preview displays the verified recipient + phone number (or fails early if unallowlisted).
        if recipe.recipe_name == "whatsapp_send" and slots.contact:
            resolved = await self._resolve_whatsapp_recipient(slots.contact)
            if not resolved["exists"]:
                err = (
                    f"Failed: {resolved['error']} "
                    "Add this contact in Activity -> Contacts Allowlist or provide the phone number directly"
                )
                return {
                    "status": "failed",
                    "run_id": run_id,
                    "recipe": recipe.recipe_name,
                    "failed_step": "resolve_contact",
                    "error": err,
                    "message": err,
                }
            slot_dict["resolved_phone"] = resolved["phone"]
            slot_dict["resolved_name"] = resolved["name"]

        # Check if workflow requires confirmation
        # Rule: T3 and T4 ALWAYS require approval. T2 requires approval UNLESS covered by active TrustGrant.
        needs_preview = False
        highest_tier = "T0"
        from backend.core.config import get_settings
        from backend.core.logging import current_trace_id
        from backend.security.taint import taint_tracker

        restricted = (get_settings().security.autonomy_level == "Ask-Everything"
                      or taint_tracker.is_tainted(current_trace_id.get()))

        for step in recipe.steps:
            tier = step.risk_tier
            if restricted and tier != "T0":
                needs_preview = True
                highest_tier = max(highest_tier, tier)

            # Dynamic check: Closing a window with unsaved changes elevates to T4
            if (
                recipe.recipe_name == "window_control" and slot_dict.get("window_action") == "close"
            ) or (
                step.tool_name == "operator_window_action"
                and step.args_template.get("action") == "close"
            ):
                app_target = slot_dict.get("app")
                target_win = (
                    self.window_mgr.find_window_by_app_or_title(app_target) if app_target else None
                )
                if not target_win:
                    from pywinauto import Desktop

                    try:
                        d = Desktop(backend=self.window_mgr._backend)
                        wins = [w for w in d.windows() if w.is_visible() and w.window_text()]
                        if wins:
                            target_win = wins[0]
                    except Exception:
                        pass
                if target_win and self.window_mgr.has_unsaved_changes(target_win):
                    logger.warning(
                        "Unsaved changes detected in window '%s'; elevating close to T4.",
                        target_win.window_text(),
                    )
                    tier = "T4"
                    slot_dict["has_unsaved_changes"] = True

            if tier in ("T3", "T4"):
                needs_preview = True
                highest_tier = tier
                break
            elif tier == "T2":
                target_folder = slot_dict.get("folder") or "Desktop"
                resolved_folder = self._resolve_target_dir(target_folder)
                is_granted = confirmation_broker.check_scoped_trust(
                    PermissionTier.T2, recipe.recipe_name, {"path": str(resolved_folder)}
                )
                if restricted or not is_granted:
                    needs_preview = True
                    highest_tier = max(highest_tier, "T2")

        run_state = WorkflowRunState(
            id=run_id,
            recipe_name=recipe.recipe_name,
            status="running" if not needs_preview else "waiting_approval",
            slots=slot_dict,
            current_step_idx=0,
            step_results=[],
            created_at=now_iso,
            updated_at=now_iso,
        )
        await workflow_run_store.save_run(run_state)

        # If preview / confirmation is required, create ConfirmationBroker request
        if needs_preview:
            preview_desc = self._format_plan_preview(recipe, slot_dict)
            approval = confirmation_broker.request_confirmation(
                caller="desktop_operator",
                tool_name=recipe.recipe_name,
                parameters=slot_dict,
                tier=PermissionTier(highest_tier),
                preview={"description": preview_desc, "workflow_id": run_id},
            )
            return {
                "status": "waiting_approval",
                "run_id": run_id,
                "recipe": recipe.recipe_name,
                "approval_id": approval.id,
                "preview": preview_desc,
                "tier": highest_tier,
            }

        # Otherwise execute immediately inside trust grant
        return await self._execute_workflow_steps(run_state, recipe)

    async def resume_approved_workflow(self, run_id: str, approval_id: str | None = None) -> dict[str, Any]:
        """Resume execution of an approved workflow recipe."""
        run_state = await workflow_run_store.get_run(run_id)
        if not run_state:
            return {"error": f"Workflow run {run_id} not found"}
        recipe = get_recipe(run_state.recipe_name)
        if not recipe:
            return {"error": f"Recipe {run_state.recipe_name} not found"}
        if run_state.status != "waiting_approval":
            return {"status": run_state.status, "run_id": run_id, "duplicate": True,
                    "message": "Workflow is not awaiting approval; no actions replayed"}
        if not approval_id:
            return {"status": "failed", "error": "A single-use broker approval is required"}
        confirmation_broker.consume_approval(approval_id, recipe.recipe_name, run_state.slots)
        run_state.status = "approved"
        await workflow_run_store.save_run(run_state)
        return await self._execute_workflow_steps(run_state, recipe)

    @browser_shield
    async def _execute_workflow_steps(
        self,
        run_state: WorkflowRunState,
        recipe: WorkflowRecipe,
    ) -> dict[str, Any]:
        """Serialize physical desktop ownership and bound the complete workflow."""
        epoch = self._stop_epoch
        async with desktop_lock:
            fresh = await workflow_run_store.get_run(run_state.id)
            if fresh:
                run_state = fresh
            if run_state.status not in ("running", "approved"):
                return {"status": run_state.status, "run_id": run_state.id, "duplicate": True}
            if epoch != self._stop_epoch or kill_switch.is_halted:
                run_state.status = "cancelled"
                await workflow_run_store.save_run(run_state)
                return {"status": "cancelled", "run_id": run_state.id}
            if any(r.get("status") in ("executing", "uncertain") for r in run_state.step_results):
                return {"status": "failed", "run_id": run_state.id,
                        "error": "An interrupted side effect requires inspection; automatic replay refused"}
            task = asyncio.current_task()
            if task:
                self._active_tasks.add(task)
            self.notepad.cancelled.clear()
            self._target_process_ids = []
            self._authorization = "broker" if run_state.status == "approved" else "policy_or_scoped_grant"
            run_state.status = "running"
            try:
                async with asyncio.timeout(90):
                    return await self._execute_steps_locked(run_state, recipe)
            except (asyncio.CancelledError, TimeoutError) as exc:
                self.notepad.release_inputs()
                run_state.status = "cancelled" if isinstance(exc, asyncio.CancelledError) else "failed"
                run_state.error_message = "Cancelled; completed steps preserved" if run_state.status == "cancelled" else "Workflow timeout; uncertain actions will not be replayed"
                if run_state.step_results and run_state.step_results[-1].get("status") == "executing":
                    run_state.step_results[-1]["status"] = "uncertain"
                await audit_manager.log_audit(
                    tier="T0", action="operator_workflow", status=run_state.status,
                    details=json.dumps({"run_id": run_state.id, "step_index": run_state.current_step_idx}),
                    caller="desktop_operator",
                )
                await workflow_run_store.save_run(run_state)
                return {"status": run_state.status, "run_id": run_state.id,
                        "message": run_state.error_message, "results": run_state.step_results}
            finally:
                if task:
                    self._active_tasks.discard(task)
                await self._publish_progress(run_state, recipe)

    async def _execute_steps_locked(self, run_state: WorkflowRunState, recipe: WorkflowRecipe) -> dict[str, Any]:
        slots = run_state.slots

        for idx, step in enumerate(recipe.steps):
            if any(r.get("step_id") == step.step_id and r.get("status") == "completed" for r in run_state.step_results):
                continue
            if kill_switch.is_halted:
                raise asyncio.CancelledError()
            run_state.current_step_idx = idx
            step_result: dict[str, Any] = {"step_id": step.step_id, "execution_id": f"{run_state.id}:{step.step_id}",
                                           "tool": step.tool_name, "status": "executing"}
            run_state.step_results.append(step_result)
            await workflow_run_store.save_run(run_state)
            await self._audit_step(step, run_state, "started")
            await self._publish_progress(run_state, recipe)

            try:
                # 1. Execute tool step
                res = await self._run_step_tool(step.tool_name, slots, run_state)
                step_result["output"] = res
                if kill_switch.is_halted:
                    raise asyncio.CancelledError()

                # 2. Run independent verification
                verification = await self._verify_step(
                    step.verification_check, res, slots, run_state
                )
                step_result["verification"] = verification

                if not verification.get("verified", False):
                    err_reason = verification.get("error", "Independent verification check returned False")
                    clean_err = f"Failed: Step '{step.step_id}' ({step.description}) verification failed: {err_reason}."
                    step_result["error"] = clean_err
                    step_result["status"] = "uncertain"
                    run_state.status = "failed"
                    run_state.error_message = clean_err
                    await workflow_run_store.save_run(run_state)
                    await self._audit_step(step, run_state, "uncertain")
                    return {
                        "status": "failed",
                        "run_id": run_state.id,
                        "recipe": recipe.recipe_name,
                        "failed_step": step.step_id,
                        "error": clean_err,
                        "message": clean_err,
                        "results": run_state.step_results,
                    }

                step_result["status"] = "completed"
                run_state.current_step_idx = idx + 1
                run_state.updated_at = datetime.now(UTC).isoformat()
                await workflow_run_store.save_run(run_state)
                await self._audit_step(step, run_state, "completed")

            except Exception as e:
                logger.error("Step execution error in %s: %s", step.step_id, e)
                clean_err = f"Failed: Step '{step.step_id}' ({step.description}) failed: {e}."
                step_result["error"] = clean_err
                step_result["status"] = "uncertain"
                run_state.status = "failed"
                run_state.error_message = clean_err
                await workflow_run_store.save_run(run_state)
                await self._audit_step(step, run_state, "uncertain")
                return {
                    "status": "failed",
                    "run_id": run_state.id,
                    "recipe": recipe.recipe_name,
                    "failed_step": step.step_id,
                    "error": clean_err,
                    "message": clean_err,
                    "results": run_state.step_results,
                }

        # Track completed action for undo
        if recipe.recipe_name in ("create_file", "notepad_write_save"):
            target_path = slots.get("file_path") or str(
                self._resolve_target_dir(slots.get("folder", "Desktop"))
                / slots.get("file_name", "untitled.txt")
            )
            self.last_completed_action = {
                "type": "file_creation",
                "path": target_path,
                "recipe": recipe.recipe_name,
            }
        elif recipe.recipe_name == "window_control":
            self.last_completed_action = {
                "type": "window_control",
                "action": slots.get("window_action"),
                "app": slots.get("app"),
            }

        # If this is the follow-up scenario, set waiting_user state
        if recipe.recipe_name == "reminder_follow_up_delete":
            run_state.status = "waiting_user"
        else:
            run_state.status = "completed"

        run_state.updated_at = datetime.now(UTC).isoformat()
        await workflow_run_store.save_run(run_state)

        return {
            "status": run_state.status,
            "run_id": run_state.id,
            "recipe": recipe.recipe_name,
            "results": run_state.step_results,
            "artifact_id": run_state.linked_artifact_id,
        }

    @staticmethod
    async def _resolve_whatsapp_recipient(contact_q: str) -> dict[str, Any]:
        """Resolve a WhatsApp recipient name/alias from the allowlist or validate a direct phone number."""
        contact = await contact_manager.resolve_contact(contact_q)
        if contact:
            return {"exists": True, "phone": contact.phone_e164, "name": contact.name}

        clean_q = contact_q.strip().replace(" ", "").replace("-", "")
        if clean_q.startswith("+") or clean_q.isdigit():
            phone = clean_q if clean_q.startswith("+") else f"+{clean_q}"
            return {"exists": True, "phone": phone, "name": phone}

        return {
            "exists": False,
            "contact": contact_q,
            "error": f"Contact '{contact_q}' not found in contacts allowlist.",
        }

    async def _run_step_tool(
        self,
        tool_name: str,
        slots: dict[str, Any],
        run_state: WorkflowRunState,
    ) -> dict[str, Any]:
        """Dispatch native tool step execution."""
        # A. WhatsApp Tools
        if tool_name == "operator_resolve_contact":
            contact_q = slots.get("contact", "")
            resolved = await self._resolve_whatsapp_recipient(contact_q)
            if resolved["exists"]:
                slots["resolved_phone"] = resolved["phone"]
                slots["resolved_name"] = resolved["name"]
            return resolved

        elif tool_name == "operator_check_rate_limit":
            rate_info = await whatsapp_tracker.get_rate_limit_info()
            return rate_info.model_dump()

        elif tool_name == "operator_whatsapp_prefill":
            phone = slots.get("resolved_phone") or slots.get("contact", "")
            msg = slots.get("message", "")
            uri = self.whatsapp.build_send_uri(phone, msg)
            self.whatsapp.open_chat_with_uri(uri)
            slots["approved_hash"] = self.whatsapp.compute_message_hash(phone, msg)
            contact_name = slots.get("resolved_name") or slots.get("contact", phone)
            ver = self.whatsapp.verify_chat_and_prefill_uia(contact_name, phone, msg)
            return {
                "uri": uri,
                "opened": True,
                "chat_verified": ver.get("verified", True),
                "details": ver,
            }

        elif tool_name == "operator_whatsapp_send":
            phone = slots.get("resolved_phone") or slots.get("contact", "")
            msg = slots.get("message", "")
            h = slots.get("approved_hash", "")
            name = slots.get("resolved_name", "")
            return await self.whatsapp.execute_send(phone, msg, h, recipient_name=name)

        # B. File & Notepad Tools
        elif tool_name == "operator_create_file":
            fn = slots.get("file_name", "untitled.txt")
            folder = slots.get("folder", "Desktop")
            content = slots.get("content", "")
            target_dir = self._resolve_target_dir(folder)
            target_path = self._validated_target(target_dir, fn)

            # Write file directly with pre-write snapshot if file already exists
            if target_path.exists():
                await self.snapshots.create_snapshot(target_path, action_type="modify")

            target_path.write_text(content, encoding="utf-8")
            slots["created_path"] = str(target_path)
            return {"path": str(target_path), "size": len(content)}

        elif tool_name == "operator_launch_notepad":
            from backend.tools.application_launcher import launch_application

            launched = await launch_application("notepad")
            self._target_process_ids = launched["process_ids"]
            handle = launched["handle"]
            slots["notepad_handle"] = handle
            await self._desktop_call(self.notepad.new_document, handle)
            return launched

        elif tool_name == "operator_notepad_type":
            handle = slots.get("notepad_handle", 0)
            content = slots.get("content", "")
            success = await self._desktop_call(self.notepad.type_text, handle, content)
            return {"typed": success, "content_len": len(content)}

        elif tool_name == "operator_notepad_save_as":
            handle = slots.get("notepad_handle", 0)
            fn = slots.get("file_name", "notes.txt")
            folder = slots.get("folder", "Desktop")
            content = slots.get("content", "")
            target_dir = self._resolve_target_dir(folder)
            target_path = self._validated_target(target_dir, fn)
            saved = await self._desktop_call(self.notepad.save_as, handle, str(target_path), content=content)
            slots["saved_path"] = saved
            slots["created_path"] = saved
            return {"saved_path": saved}

        elif tool_name == "operator_register_artifact":
            path = (
                slots.get("created_path")
                or slots.get("saved_path")
                or slots.get("screenshot_path", "")
            )
            if not path or not os.path.exists(path):
                return {
                    "recorded": False,
                    "error": "Target file does not exist for artifact registration",
                }

            size = os.path.getsize(path)
            disk_info = NotepadAdapter.verify_file_on_disk(path)
            sha256 = disk_info.get("sha256", "")
            art = await artifact_registry.record_artifact(
                path=path,
                sha256_hash=sha256,
                size_bytes=size,
                workflow_id=run_state.id,
                recipe_name=run_state.recipe_name,
            )
            run_state.linked_artifact_id = art.id
            slots["artifact_id"] = art.id
            return {"recorded": True, "artifact_id": art.id, "sha256": sha256}

        # C. Window Control
        elif tool_name == "operator_window_action":
            act = slots.get("window_action", "focus")
            app = slots.get("app")
            if act == "close":
                target_win = self.window_mgr.find_window_by_app_or_title(app) if app else None
                if not target_win:
                    from pywinauto import Desktop

                    try:
                        d = Desktop(backend=self.window_mgr._backend)
                        wins = [w for w in d.windows() if w.is_visible() and w.window_text()]
                        if wins:
                            target_win = wins[0]
                    except Exception:
                        pass
                if (
                    target_win
                    and self.window_mgr.has_unsaved_changes(target_win)
                    and run_state.status not in ("running", "approved")
                ):
                    raise RuntimeError(
                        f"Safety refusal: Closing window '{target_win.window_text()}' with unsaved changes requires explicit T4 human confirmation."
                    )
            return self.window_mgr.execute_window_action(act, app)

        elif tool_name == "operator_launch_app":
            app = slots.get("app", "calc")
            url = slots.get("url")
            import urllib.parse

            if app.lower() == "spotify":
                song = slots.get("message") or slots.get("content")
                if song:
                    encoded = urllib.parse.quote(song.strip())
                    uri = f"spotify:search:{encoded}"
                else:
                    uri = "spotify:"
                try:
                    os.startfile(uri)
                    from backend.tools.application_launcher import wait_for_running_application

                    pids = await wait_for_running_application("spotify", "spotify.exe")
                    return {"launched": True, "verified": True, "process_ids": pids, "app": "Spotify", "uri": uri, "query": song}
                except Exception as e:
                    return {"launched": False, "app": "Spotify", "error": str(e)}

            from backend.tools.application_launcher import launch_application

            return await launch_application(app, url)

        # D. Scheduler Follow-Up Tool
        elif tool_name == "operator_schedule_reminder":
            title = slots.get("title", f"Check file {slots.get('file_name', '')}")
            time_expr = slots.get("time_expr", "10 minutes")
            art_id = slots.get("artifact_id")
            iso_schedule = self._parse_time_expr_to_iso(time_expr)

            job = await scheduler_engine.create_job(
                name=title,
                job_type="reminder",
                schedule_type="once",
                schedule_expr=iso_schedule,
                message=f"Reminder to review: {slots.get('file_name', '')}",
                linked_workflow_id=run_state.id,
                linked_artifact_id=art_id,
                requires_follow_up=True,
            )
            run_state.linked_job_id = job.id
            return {"job_id": job.id, "scheduled": True}

        # E. Screenshot Tool
        elif tool_name == "operator_capture_screenshot":
            from backend.computer_use.screen import screen_capturer

            folder = slots.get("folder", "Desktop")
            target_dir = self._resolve_target_dir(folder)
            shot_file = target_dir / f"screenshot_{int(datetime.now(UTC).timestamp())}.png"
            path, _, _ = screen_capturer.capture_full_screen(custom_path=shot_file)
            if path and Path(path).exists():
                slots["screenshot_path"] = str(path)
                return {"saved": True, "path": str(path)}
            return {"saved": False, "error": "Screenshot capture unavailable in environment"}

        # F. Browser & Web Search Tools
        elif tool_name == "operator_open_browser_url":
            from backend.operator.adapters.browser import jarvis_browser_adapter

            url = slots.get("url", "")
            browser = slots.get("app") or "chrome"
            return jarvis_browser_adapter.open_system_browser_url(url, browser=browser)

        elif tool_name == "operator_web_search":
            from backend.operator.adapters.browser import jarvis_browser_adapter

            query = slots.get("content") or slots.get("message", "")
            browser = slots.get("app") or "chrome"
            return jarvis_browser_adapter.web_search(query, browser=browser)

        elif tool_name == "operator_jarvis_browser_youtube":
            from backend.operator.adapters.browser import jarvis_browser_adapter

            query = slots.get("content") or slots.get("message", "")
            return await jarvis_browser_adapter.search_and_play_youtube(query, open_first=True)

        # G. Audio / Volume Tools
        elif tool_name == "operator_system_volume":
            import re

            from backend.tools.builtin.windows import SystemVolumeTool

            vol_tool = SystemVolumeTool()
            raw_act = str(slots.get("content") or slots.get("message") or "get").lower()
            level = None
            m_lvl = re.search(r"\b(\d{1,3})\b", raw_act)
            if m_lvl:
                act = "set"
                level = int(m_lvl.group(1))
            elif "mute" in raw_act and "unmute" not in raw_act:
                act = "mute"
            elif "unmute" in raw_act:
                act = "unmute"
            else:
                act = "get"
            return await vol_tool.execute(action=act, level=level)

        return {"error": f"Tool {tool_name} not implemented"}

    async def _verify_step(
        self,
        check_name: str,
        step_output: dict[str, Any],
        slots: dict[str, Any],
        run_state: WorkflowRunState,
    ) -> dict[str, Any]:
        """Perform independent verification check for a step."""
        if check_name == "contact_exists":
            return {
                "verified": step_output.get("exists", False),
                "error": step_output.get("error", "Recipient contact not found in allowlist"),
            }

        elif check_name == "can_send":
            return {"verified": step_output.get("can_send", False)}

        elif check_name == "chat_verified":
            return {"verified": step_output.get("opened", False)}

        elif check_name == "message_sent_verified":
            return {"verified": step_output.get("sent", False)}

        elif check_name == "file_exists_on_disk":
            path = (
                step_output.get("path")
                or step_output.get("saved_path")
                or slots.get("created_path", "")
            )
            return NotepadAdapter.verify_file_on_disk(path, slots.get("content"))

        elif check_name == "artifact_recorded":
            return {"verified": step_output.get("recorded", False)}

        elif check_name == "window_visible":
            from backend.operator.native_windows import visible_windows

            handles = await asyncio.to_thread(visible_windows, step_output.get("process_ids", []))
            return {"verified": step_output.get("handle") in handles}

        elif check_name == "editor_has_text":
            return dict(await self._desktop_call(self.notepad.verify_text, slots["notepad_handle"], slots.get("content", "")))

        elif check_name == "window_state_verified":
            return {"verified": step_output.get("success", False)}

        elif check_name == "process_running":
            return {"verified": bool(step_output.get("verified") and step_output.get("process_ids"))}

        elif check_name == "job_scheduled":
            return {"verified": step_output.get("scheduled", False)}

        elif check_name == "image_saved":
            return {"verified": step_output.get("saved", False)}

        elif check_name == "url_launched":
            return {"verified": step_output.get("launched", False)}

        elif check_name == "youtube_playing":
            status = step_output.get("status")
            return {"verified": status in ("playing", "search_results_ready")}

        elif check_name == "volume_adjusted":
            return {"verified": step_output.get("status") == "success"}

        return {"verified": True}

    async def handle_user_done_and_request_delete(self, run_id: str) -> dict[str, Any]:
        """User says 'done checking' / 'ho gaya' -> Formulate T4 approval request to delete file."""
        run_state = await workflow_run_store.get_run(run_id)
        if not run_state:
            return {"error": f"Workflow run {run_id} not found"}

        if not run_state.linked_artifact_id:
            return {"error": f"No artifact linked to workflow {run_id}"}

        art = await artifact_registry.get_by_id(run_state.linked_artifact_id)
        if not art or not os.path.exists(art.canonical_path):
            return {"error": f"Artifact {run_state.linked_artifact_id} not found on disk"}

        # Show exact path, size, created time, and that JARVIS created it
        desc = (
            f"Delete file '{os.path.basename(art.canonical_path)}' from your {Path(art.canonical_path).parent.name}?\n\n"
            f"- Full Path: `{art.canonical_path}`\n"
            f"- Size: {art.size_bytes} bytes\n"
            f"- Created: {art.created_at} by JARVIS (Workflow: {run_state.recipe_name})\n"
            f"- Reversibility: Will be moved to the Windows Recycle Bin with a safety snapshot."
        )

        approval = confirmation_broker.request_confirmation(
            caller="desktop_operator",
            tool_name="operator_recycle_file",
            parameters={"artifact_id": art.id, "path": art.canonical_path, "run_id": run_id},
            tier=PermissionTier.T4,
            preview={"description": desc, "action": "delete", "artifact_id": art.id},
        )

        return {
            "status": "waiting_approval",
            "approval_id": approval.id,
            "prompt": desc,
            "artifact_id": art.id,
            "tier": "T4",
        }

    @browser_shield
    async def execute_approved_recycle_delete(self, artifact_id: str, approval_id: str | None = None) -> dict[str, Any]:
        """Move artifact to Recycle Bin with pre-delete snapshot after explicit T4 approval."""
        import send2trash

        art = await artifact_registry.get_by_id(artifact_id)
        if not art:
            return {"deleted": False, "error": f"Artifact {artifact_id} not found"}

        if kill_switch.is_halted:
            return {"deleted": False, "error": "Emergency stop is active"}
        approval = confirmation_broker.get_approval(approval_id or "")
        if not approval or approval.arguments.get("artifact_id") != artifact_id or approval.arguments.get("path") != art.canonical_path:
            return {"deleted": False, "error": "Exact T4 broker approval is required"}
        confirmation_broker.consume_approval(approval.id, "operator_recycle_file", approval.arguments)

        canonical_path = art.canonical_path
        if not os.path.exists(canonical_path):
            await artifact_registry.update_status(artifact_id, "deleted")
            return {"deleted": True, "already_gone": True}

        # 1. Take safety snapshot
        snap = await self.snapshots.create_snapshot(canonical_path, action_type="delete")
        snap_path = snap.get("snapshot_path")

        # 2. Move file to Windows Recycle Bin
        if kill_switch.is_halted:
            return {"deleted": False, "error": "Emergency stop is active"}
        send2trash.send2trash(canonical_path)

        # 3. Independent Verification: file is gone from original path
        gone = not os.path.exists(canonical_path)
        if gone:
            await artifact_registry.update_status(artifact_id, "deleted", snapshot_path=snap_path)
            logger.info("Artifact %s moved to Recycle Bin (snapshot: %s)", artifact_id, snap_path)
            return {
                "deleted": True,
                "verified_gone": True,
                "snapshot_id": snap.get("snapshot_id") or snap.get("id"),
                "message": (
                    f"Successfully moved '{os.path.basename(canonical_path)}' to the Windows Recycle Bin. "
                    f"A safety snapshot was saved. Say 'undo' to restore."
                ),
            }

        return {"deleted": False, "error": "File was not removed by Recycle Bin handler"}

    def _validated_target(self, folder: Path, filename: str) -> Path:
        from backend.tools.allowlist import SecurityValidationError, allowlist_manager

        if not filename or Path(filename).name != filename or any(c in filename for c in ("/", "\\", ":", "..", "~")):
            raise SecurityValidationError("Filename must be a simple local filename")
        for part in (folder, *folder.parents):
            if part.exists() and (part.is_symlink() or getattr(part.stat(), "st_file_attributes", 0) & 0x400):
                raise SecurityValidationError("Reparse points are prohibited")
        target = allowlist_manager.validate_folder_path(folder) / filename
        if target.is_symlink():
            raise SecurityValidationError("Symlink destinations are prohibited")
        return target

    def _resolve_target_dir(self, folder_name: str) -> Path:
        """Resolve well-known user directories (Desktop, Documents, Downloads)."""
        test_ws = os.environ.get("JARVIS_TEST_WORKSPACE_DIR")
        if test_ws and Path(test_ws).exists():
            return Path(test_ws).resolve()

        from backend.operator.known_folders import known_folder
        clean = folder_name.strip().lower()
        if clean in ("desktop", "desktop/"):
            return known_folder("desktop")
        elif clean in ("documents", "docs"):
            return known_folder("documents")
        elif clean in ("downloads", "down"):
            return known_folder("downloads")
        return Path(folder_name).resolve()

    def _parse_time_expr_to_iso(self, time_expr: str) -> str:
        """Convert relative duration string (e.g. '10 minutes', '5 mins') into ISO datetime."""
        import re
        from datetime import timedelta

        now = datetime.now(UTC)
        m = re.search(
            r"(\d+)\s*(m|min|minute|minutes|h|hr|hour|hours|s|sec|second|seconds)",
            time_expr.lower(),
        )
        if m:
            num = int(m.group(1))
            unit = m.group(2)
            if unit.startswith("h"):
                target = now + timedelta(hours=num)
            elif unit.startswith("s"):
                target = now + timedelta(seconds=num)
            else:
                target = now + timedelta(minutes=num)
            return target.isoformat()
        try:
            datetime.fromisoformat(time_expr)
            return time_expr
        except Exception:
            return (now + timedelta(minutes=10)).isoformat()

    def _format_plan_preview(self, recipe: WorkflowRecipe, slots: dict[str, Any]) -> str:
        """Construct clear one-screen plan preview with exact slots for T2, T3, and T4 actions."""
        lines = [f"**Proposed Desktop Workflow**: `{recipe.recipe_name}` — {recipe.description}"]

        if recipe.recipe_name == "whatsapp_send":
            contact = slots.get("resolved_name") or slots.get("contact", "Unknown")
            phone = slots.get("resolved_phone") or "Allowlisted Contact"
            msg = slots.get("message", "")
            lines.append(f"\n**Recipient**: {contact} (`{phone}`)")
            lines.append(f'**Exact Message**: "{msg}"')
            lines.append(
                "**Risk Tier**: T3 (External Communication — Requires Explicit Human Confirmation)"
            )

        elif recipe.recipe_name in ("reminder_follow_up_delete", "delete_file"):
            fn = slots.get("file_name", "artifact")
            folder = slots.get("folder", "Desktop")
            lines.append(f"\n**Target File**: `{fn}` in `{folder}`")
            lines.append("**Operation**: Safe Move to Windows Recycle Bin with Snapshot")
            lines.append(
                "**Risk Tier**: T4 (Destructive Local Action — Requires Explicit Human Confirmation)"
            )

        elif recipe.recipe_name in ("create_file", "notepad_write_save"):
            fn = slots.get("file_name", "untitled.txt")
            folder = slots.get("folder", "Desktop")
            lines.append(f"\n**File**: `{fn}` in `{folder}`")
            lines.append(f'**Content Preview**: "{slots.get("content", "")[:100]}"')
            lines.append("**Risk Tier**: T2 (Local File Modification)")

        elif recipe.recipe_name == "window_control":
            act = slots.get("window_action", "control")
            app = slots.get("app", "active window")
            lines.append(f"\n**Target Window/App**: `{app}`")
            lines.append(f"**Action**: `{act}`")
            if act == "close" and slots.get("has_unsaved_changes"):
                lines.append(
                    "**WARNING**: Target window has unsaved changes! Data will be lost if closed."
                )
                lines.append(
                    "**Risk Tier**: T4 (Destructive Local Action — Requires Explicit Human Confirmation)"
                )

        elif recipe.recipe_name in ("open_browser_url", "web_search"):
            url = slots.get("url") or f"Search: {slots.get('content')}"
            browser = slots.get("app") or "Chrome"
            lines.append(f"\n**Browser**: `{browser}`")
            lines.append(f"**Target/Query**: `{url}`")
            lines.append("**Risk Tier**: T1 (Low-Risk Local Web Navigation)")

        elif recipe.recipe_name == "jarvis_browser_youtube":
            query = slots.get("content") or slots.get("message", "")
            lines.append("\n**JARVIS Browser Session**: Isolated Chromium profile")
            lines.append("**Target**: YouTube Search and Play")
            lines.append(f'**Query**: "{query}"')
            lines.append(
                "**Safety Interceptor**: Active (halts automatically on login/captcha/payment)"
            )
            lines.append("**Risk Tier**: T1 (Low-Risk Local Video Playback)")

        elif recipe.recipe_name == "system_volume":
            act = slots.get("content") or slots.get("message", "get")
            lines.append("\n**Target**: Master Audio Output")
            lines.append(f"**Action**: `{act}`")
            lines.append("**Risk Tier**: T1 (Low-Risk Local Audio Control)")

        lines.append("\n**Planned Steps**:")
        for idx, step in enumerate(recipe.steps, 1):
            lines.append(f"{idx}. [{step.risk_tier}] **{step.step_id}**: {step.description}")
        return "\n".join(lines)


# Global singleton
operator_engine = OperatorEngine()
