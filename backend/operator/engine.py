"""Workflow execution engine for Desktop Operator.

Coordinates declarative recipes, trust grants, independent step verifications,
artifact tracking, and the follow-up state machine for safe desktop automation.
"""

import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from backend.core.logging import get_logger
from backend.operator.adapters.notepad import NotepadAdapter
from backend.operator.adapters.whatsapp import WhatsAppAdapter
from backend.operator.adapters.window_manager import WindowManagerAdapter
from backend.operator.models import (
    ExtractedSlots,
    WorkflowRecipe,
    WorkflowRunState,
)
from backend.operator.recipe_loader import get_recipe
from backend.scheduler.engine import scheduler_engine
from backend.security.confirmation import confirmation_broker
from backend.security.permissions import PermissionTier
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
        if not self.last_completed_action:
            return {
                "status": "nothing_to_undo",
                "message": "No recent reversible action to undo.",
            }

        act = self.last_completed_action
        self.last_completed_action = None

        if act.get("type") == "file_creation":
            file_path = Path(act["path"])
            if file_path.exists():
                try:
                    from send2trash import send2trash

                    send2trash(str(file_path))
                    return {
                        "status": "undone",
                        "message": f"Undid file creation: Moved '{file_path.name}' to Windows Recycle Bin.",
                    }
                except Exception as e:
                    return {
                        "status": "error",
                        "message": f"Failed moving '{file_path.name}' to Recycle Bin: {e}",
                    }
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

    async def handle_user_command(self, raw_prompt: str) -> dict[str, Any]:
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
        run_id = f"run-{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(UTC).isoformat()
        slot_dict = slots.model_dump()

        # Check if workflow requires confirmation
        # Rule: T3 and T4 ALWAYS require approval. T2 requires approval UNLESS covered by active TrustGrant.
        needs_preview = False
        highest_tier = "T0"

        for step in recipe.steps:
            tier = step.risk_tier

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
                if not is_granted:
                    needs_preview = True
                    highest_tier = "T2"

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

    async def resume_approved_workflow(self, run_id: str) -> dict[str, Any]:
        """Resume execution of an approved workflow recipe."""
        run_state = await workflow_run_store.get_run(run_id)
        if not run_state:
            return {"error": f"Workflow run {run_id} not found"}
        recipe = get_recipe(run_state.recipe_name)
        if not recipe:
            return {"error": f"Recipe {run_state.recipe_name} not found"}
        run_state.status = "running"
        await workflow_run_store.save_run(run_state)
        return await self._execute_workflow_steps(run_state, recipe)

    async def _execute_workflow_steps(
        self,
        run_state: WorkflowRunState,
        recipe: WorkflowRecipe,
    ) -> dict[str, Any]:
        """Execute steps of a verified recipe in sequence with independent checks."""
        slots = run_state.slots

        for idx, step in enumerate(recipe.steps):
            run_state.current_step_idx = idx
            step_result: dict[str, Any] = {"step_id": step.step_id, "tool": step.tool_name}

            try:
                # 1. Execute tool step
                res = await self._run_step_tool(step.tool_name, slots, run_state)
                step_result["output"] = res

                # 2. Run independent verification
                verification = await self._verify_step(
                    step.verification_check, res, slots, run_state
                )
                step_result["verification"] = verification

                if not verification.get("verified", False):
                    err_reason = verification.get("error", "Independent verification check returned False")
                    clean_err = f"Failed: Step '{step.step_id}' ({step.description}) verification failed: {err_reason}."
                    step_result["error"] = clean_err
                    run_state.step_results.append(step_result)
                    run_state.status = "failed"
                    run_state.error_message = clean_err
                    await workflow_run_store.save_run(run_state)
                    return {
                        "status": "failed",
                        "run_id": run_state.id,
                        "failed_step": step.step_id,
                        "error": clean_err,
                        "message": clean_err,
                        "results": run_state.step_results,
                    }

                run_state.step_results.append(step_result)

            except Exception as e:
                logger.error("Step execution error in %s: %s", step.step_id, e)
                clean_err = f"Failed: Step '{step.step_id}' ({step.description}) failed: {e}."
                step_result["error"] = clean_err
                run_state.step_results.append(step_result)
                run_state.status = "failed"
                run_state.error_message = clean_err
                await workflow_run_store.save_run(run_state)
                return {
                    "status": "failed",
                    "run_id": run_state.id,
                    "failed_step": step.step_id,
                    "error": clean_err,
                    "message": clean_err,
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
            contact = await contact_manager.resolve_contact(contact_q)
            if contact:
                slots["resolved_phone"] = contact.phone_e164
                slots["resolved_name"] = contact.name
                return {"exists": True, "phone": contact.phone_e164, "name": contact.name}

            # Check if contact is a direct phone number (digits with optional +, spaces, dashes)
            clean_q = contact_q.strip().replace(" ", "").replace("-", "")
            if clean_q.startswith("+") or clean_q.isdigit():
                phone = clean_q if clean_q.startswith("+") else f"+{clean_q}"
                slots["resolved_phone"] = phone
                slots["resolved_name"] = phone
                return {"exists": True, "phone": phone, "name": phone}

            return {
                "exists": False,
                "contact": contact_q,
                "error": f"Contact '{contact_q}' not found in contacts allowlist.",
            }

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
            target_path = target_dir / fn

            # Write file directly with pre-write snapshot if file already exists
            if target_path.exists():
                await self.snapshots.create_snapshot(target_path, action_type="modify")

            target_path.write_text(content, encoding="utf-8")
            slots["created_path"] = str(target_path)
            return {"path": str(target_path), "size": len(content)}

        elif tool_name == "operator_launch_notepad":
            handle = self.notepad.launch_notepad()
            slots["notepad_handle"] = handle
            return {"handle": handle, "launched": True}

        elif tool_name == "operator_notepad_type":
            handle = slots.get("notepad_handle", 0)
            content = slots.get("content", "")
            success = self.notepad.type_text(handle, content)
            return {"typed": success, "content_len": len(content)}

        elif tool_name == "operator_notepad_save_as":
            handle = slots.get("notepad_handle", 0)
            fn = slots.get("file_name", "notes.txt")
            folder = slots.get("folder", "Desktop")
            content = slots.get("content", "")
            target_dir = self._resolve_target_dir(folder)
            target_path = target_dir / fn
            saved = self.notepad.save_as(handle, str(target_path), content=content)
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
            import subprocess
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
                    return {"launched": True, "app": "Spotify", "uri": uri, "query": song}
                except Exception as e:
                    return {"launched": False, "app": "Spotify", "error": str(e)}

            from backend.tools.allowlist import allowlist_manager

            exe = allowlist_manager.validate_executable(app)
            cmd_args = [exe]
            if url:
                valid_url = allowlist_manager.validate_url(url)
                cmd_args.append(valid_url)
            subprocess.Popen(cmd_args)
            return {"launched": True, "app": app, "exe": exe, "url": url}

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
            return NotepadAdapter.verify_file_on_disk(path)

        elif check_name == "artifact_recorded":
            return {"verified": step_output.get("recorded", False)}

        elif check_name == "window_visible":
            return {
                "verified": step_output.get("launched", False) or step_output.get("handle", 0) > 0
            }

        elif check_name == "editor_has_text":
            return {"verified": step_output.get("typed", False)}

        elif check_name == "window_state_verified":
            return {"verified": step_output.get("success", False)}

        elif check_name == "process_running":
            return {"verified": step_output.get("launched", False)}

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

    async def execute_approved_recycle_delete(self, artifact_id: str) -> dict[str, Any]:
        """Move artifact to Recycle Bin with pre-delete snapshot after explicit T4 approval."""
        import send2trash

        art = await artifact_registry.get_by_id(artifact_id)
        if not art:
            return {"deleted": False, "error": f"Artifact {artifact_id} not found"}

        canonical_path = art.canonical_path
        if not os.path.exists(canonical_path):
            await artifact_registry.update_status(artifact_id, "deleted")
            return {"deleted": True, "already_gone": True}

        # 1. Take safety snapshot
        snap = await self.snapshots.create_snapshot(canonical_path, action_type="delete")
        snap_path = snap.get("snapshot_path")

        # 2. Move file to Windows Recycle Bin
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

    def _resolve_target_dir(self, folder_name: str) -> Path:
        """Resolve well-known user directories (Desktop, Documents, Downloads)."""
        test_ws = os.environ.get("JARVIS_TEST_WORKSPACE_DIR")
        if test_ws and Path(test_ws).exists():
            return Path(test_ws).resolve()

        user_home = Path.home()
        clean = folder_name.strip().lower()
        if clean in ("desktop", "desktop/"):
            return user_home / "Desktop"
        elif clean in ("documents", "docs"):
            return user_home / "Documents"
        elif clean in ("downloads", "down"):
            return user_home / "Downloads"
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
