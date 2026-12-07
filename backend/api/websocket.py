"""WebSocket connection manager and protocol router for JARVIS Core."""

import asyncio
import base64
import json
import re
import time
import uuid
from datetime import UTC, datetime
from typing import Any

import psutil
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.brain.benchmark import HardwareBenchmark
from backend.brain.context import ContextBuilder
from backend.brain.ollama import OllamaProvider, OllamaProviderError
from backend.brain.router import ModelRole
from backend.brain.router import model_router as model_router
from backend.core.config import get_settings
from backend.core.logging import current_trace_id, get_logger
from backend.security.auth import (
    get_host_allowlist_pattern,
    get_origin_allowlist_pattern,
    verify_session_token,
)
from backend.security.confirmation import confirmation_broker
from backend.security.permissions import AutonomyLevel
from backend.storage.audit import audit_manager
from backend.storage.conversations import conversation_manager
from backend.storage.memories import memory_manager
from backend.storage.tasks import task_manager
from backend.tools.executor import tool_executor
from backend.tools.registry import tool_registry
from backend.voice.dialogue import voice_coordinator
from backend.voice.stt import stt_engine
from backend.voice.tts import tts_manager
from backend.voice.wake_word import wake_word_detector

logger = get_logger("websocket")
router = APIRouter()


class ConnectionManager:
    """Manages active WebSocket client connections and broadcasts."""

    def __init__(self) -> None:
        self.active_connections: list[WebSocket] = []
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, subprotocol: str | None = None) -> None:
        await websocket.accept(subprotocol=subprotocol)
        async with self._lock:
            self.active_connections.append(websocket)
        logger.info(
            "WebSocket client connected. Total clients: %d",
            len(self.active_connections),
        )

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            if websocket in self.active_connections:
                self.active_connections.remove(websocket)
        logger.info(
            "WebSocket client disconnected. Total clients: %d",
            len(self.active_connections),
        )

    async def send_json(self, websocket: WebSocket, data: dict[str, Any]) -> None:
        """Send a JSON payload to a specific connection."""
        try:
            await websocket.send_text(json.dumps(data))
        except Exception as err:
            logger.warning("Failed to send message to websocket client: %s", err)

    async def broadcast(self, data: dict[str, Any]) -> None:
        """Broadcast a JSON payload to all active clients."""
        payload = json.dumps(data)
        async with self._lock:
            dead_connections: list[WebSocket] = []
            for connection in self.active_connections:
                try:
                    await connection.send_text(payload)
                except Exception:
                    dead_connections.append(connection)

            for dead in dead_connections:
                if dead in self.active_connections:
                    self.active_connections.remove(dead)


# Global instances for WebSocket operations
ws_manager = ConnectionManager()
ollama_provider = OllamaProvider()
context_builder = ContextBuilder()
benchmark_runner = HardwareBenchmark(ollama_provider)

# In-memory session state
conversation_history: list[dict[str, str]] = []
active_streaming_tasks: dict[WebSocket, asyncio.Task[None]] = {}
command_tasks: dict[asyncio.Task[None], WebSocket] = {}


def track_command_task(websocket: WebSocket, task: asyncio.Task[None]) -> None:
    active_streaming_tasks[websocket] = task
    command_tasks[task] = websocket
    task.add_done_callback(lambda done: command_tasks.pop(done, None))


async def stop_command_tasks(websocket: WebSocket | None = None) -> None:
    if websocket is None:
        from backend.companion import companion_service
        from backend.phone_control import phone_control

        await companion_service.cancel_all()
        await phone_control.cancel()
        from backend.receptionist.engine import call_lab

        await call_lab.stop_all()
    targets = [task for task, owner in list(command_tasks.items())
               if (websocket is None or owner is websocket) and task is not asyncio.current_task()]
    for task in targets:
        if not task.cancelling():
            task.cancel()
    if targets:
        await asyncio.gather(*targets, return_exceptions=True)
    tts_manager.cancel_speech()


async def halt_all_actions(updated_by: str) -> None:
    """Shared owner stop boundary for voice, text and direct operator commands."""
    from backend.operator.engine import operator_engine

    get_settings().security.kill_switch_active = True
    await operator_engine.stop_all()
    await stop_command_tasks()
    await ws_manager.broadcast({"type": "kill_switch_state", "active": True, "updated_by": updated_by})


active_robotics_tasks: dict[WebSocket, asyncio.Task[None]] = {}


async def stream_robotics_telemetry(ws: WebSocket, rate_hz: int = 20, auto_step: bool = True) -> None:
    """Stream robotics simulation body poses and telemetry at 10-30 Hz to client."""
    from backend.robotics.bridge import robotics_bridge

    hz = max(1, min(30, rate_hz))
    interval = 1.0 / hz
    try:
        while True:
            t0 = time.monotonic()
            if not robotics_bridge.is_configured:
                await asyncio.sleep(1.0)
                continue
            try:
                if auto_step:
                    state = await robotics_bridge.step_simulation(action=None, steps=5)
                else:
                    state = await robotics_bridge.get_state()
                await ws_manager.send_json(
                    ws,
                    {
                        "type": "robotics_telemetry",
                        "data": state.model_dump(),
                    },
                )
            except Exception as err:
                logger.error("Telemetry fetch error: %s", err)
            elapsed = time.monotonic() - t0
            await asyncio.sleep(max(0.001, interval - elapsed))
    except asyncio.CancelledError:
        pass


def get_system_metrics() -> dict[str, Any]:
    """Gather non-blocking system metrics."""
    mem = psutil.virtual_memory()
    disks = []
    for p in psutil.disk_partitions():
        if "fixed" in p.opts or not p.opts:
            try:
                du = psutil.disk_usage(p.mountpoint)
                disks.append(
                    {
                        "mount": p.mountpoint,
                        "used_gb": round(du.used / (1024**3), 1),
                        "total_gb": round(du.total / (1024**3), 1),
                        "percent": du.percent,
                    }
                )
            except Exception:
                continue

    return {
        "cpu_percent": psutil.cpu_percent(),
        "cpu_per_core": psutil.cpu_percent(percpu=True),
        "ram_used_gb": round(mem.used / (1024**3), 2),
        "ram_total_gb": round(mem.total / (1024**3), 2),
        "disks": disks,
        "timestamp": datetime.now(UTC).isoformat(),
    }


async def synthesize_and_broadcast_sentence(
    sentence: str, session_id: str, sentence_idx: int, reply_id: str
) -> None:
    """Synthesize a single sentence chunk and stream its audio over WebSocket."""
    if not tts_manager.is_session_active(session_id) or tts_manager.is_muted:
        return

    clean_text = re.sub(r"\[TOOL_CALL:[^\]]+\]", "", sentence)
    clean_text = re.sub(r"[*_#`]", "", clean_text).strip()
    if not clean_text or clean_text.startswith("```"):
        return

    try:
        wav_bytes, _ = await tts_manager.synthesize_sentence(clean_text, session_id=session_id)
        if wav_bytes and tts_manager.is_session_active(session_id):
            audio_b64 = base64.b64encode(wav_bytes).decode("ascii")
            await ws_manager.broadcast(
                {
                    "type": "tts_audio_chunk",
                    "session_id": session_id,
                    "reply_id": reply_id,
                    "sentence_idx": sentence_idx,
                    "text": clean_text,
                    "audio_base64": audio_b64,
                }
            )
    except Exception as exc:
        logger.warning("TTS sentence synthesis failed: %s", exc)


async def stream_chat_generation(
    websocket: WebSocket,
    user_text: str,
    reply_id: str,
) -> None:
    # 1. Check if Ollama daemon is reachable
    is_online = await ollama_provider.is_reachable()
    if not is_online:
        await ws_manager.broadcast({"type": "state_change", "state": "error"})
        error_msg = (
            "**Ollama Offline**: Cannot generate response.\n\n"
            "The local Ollama daemon is not responding on `127.0.0.1:11434`.\n\n"
            "To start the local brain service, run:\n"
            "```powershell\nollama serve\n```\n"
            "Then try your request again."
        )
        await ws_manager.broadcast(
            {
                "type": "chat_message",
                "id": reply_id,
                "sender": "assistant",
                "text": error_msg,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )
        await ws_manager.broadcast({"type": "state_change", "state": "idle"})
        return

    # 2. Resolve installed models and active model
    try:
        installed_models = await ollama_provider.list_models()
        model_names = [m.get("name", "") for m in installed_models if m.get("name")]
        if model_names:
            model_router.auto_assign_from_installed(model_names)
    except Exception as err:
        logger.warning("Could not auto-assign models: %s", err)
        model_names = []

    active_model = model_router.get_model_for_role(ModelRole.FAST_CHAT)
    if not model_names:
        await ws_manager.broadcast({"type": "state_change", "state": "error"})
        no_model_msg = (
            "**No Models Found in Ollama**: Please pull a model to enable conversation.\n\n"
            "Recommended lightweight candidates for your Intel i5 CPU:\n"
            "```powershell\n"
            "ollama pull qwen3:0.6b\n"
            "# or\n"
            "ollama pull qwen2.5:3b\n"
            "```"
        )
        await ws_manager.broadcast(
            {
                "type": "chat_message",
                "id": reply_id,
                "sender": "assistant",
                "text": no_model_msg,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )
        await ws_manager.broadcast({"type": "state_change", "state": "idle"})
        return

    # 3. Retrieve relevant long-term memories for explainable context injection
    relevant_memories = await memory_manager.search_memories_hybrid(query=user_text, limit=3)
    memory_snippets = [m["content"] for m in relevant_memories] if relevant_memories else None
    if relevant_memories:
        from backend.security.taint import taint_tracker

        taint_tracker.mark_tainted(reply_id, "saved_memory", "User-entered facts are untrusted data")

    # 4. Build messages with context builder including available tools
    tool_defs = tool_registry.get_capabilities()
    messages = context_builder.build_chat_messages(
        history=conversation_history,
        new_prompt=user_text,
        memory_snippets=memory_snippets,
        tool_definitions=tool_defs,
    )

    if relevant_memories:
        await ws_manager.broadcast(
            {
                "type": "memory_used",
                "memories": relevant_memories,
            }
        )

    await ws_manager.broadcast({"type": "state_change", "state": "speaking"})

    # Prepare speech session
    speech_session_id = tts_manager.new_session()
    voice_coordinator.on_tts_start(speech_session_id)
    sentence_buffer = ""
    sentence_idx = 0

    accumulated_text = ""
    try:
        async for chunk in ollama_provider.chat_stream(
            model=active_model,
            messages=messages,
            temperature=0.7,
            num_ctx=2048,
            max_tokens=512,
        ):
            accumulated_text += chunk
            sentence_buffer += chunk

            await ws_manager.broadcast(
                {
                    "type": "chat_stream",
                    "id": reply_id,
                    "chunk": chunk,
                    "done": False,
                }
            )

            # Check for sentence boundary to synthesize and stream audio early
            if re.search(r"[.!?\n]\s*$", sentence_buffer) and len(sentence_buffer.strip()) >= 15:
                curr_sentence = sentence_buffer.strip()
                sentence_buffer = ""
                idx_to_send = sentence_idx
                sentence_idx += 1

                asyncio.create_task(
                    synthesize_and_broadcast_sentence(
                        curr_sentence, speech_session_id, idx_to_send, reply_id
                    )
                )

            # Yield control briefly to ensure WebSocket buffers flush
            await asyncio.sleep(0.005)

        # Synthesize any remaining sentence buffer
        if sentence_buffer.strip() and tts_manager.is_session_active(speech_session_id):
            asyncio.create_task(
                synthesize_and_broadcast_sentence(
                    sentence_buffer.strip(), speech_session_id, sentence_idx, reply_id
                )
            )

        voice_coordinator.on_tts_finish(speech_session_id)

        # Check for tool call invocations in accumulated text
        tool_call_pattern = re.compile(r"\[TOOL_CALL:\s*([a-zA-Z0-9_-]+)\s*(\{.*?\})\]", re.DOTALL)
        tool_matches = list(tool_call_pattern.finditer(accumulated_text))
        if tool_matches:
            settings = get_settings()
            seen_calls: set[str] = set()
            for match in tool_matches[:12]:
                t_name = match.group(1)
                t_args_raw = match.group(2)
                try:
                    args = tool_executor.repair_json(t_args_raw)
                    signature = t_name + json.dumps(args, sort_keys=True)
                    if signature in seen_calls:
                        continue
                    seen_calls.add(signature)
                    tool_res = await tool_executor.execute_tool(
                        tool_name=t_name,
                        arguments=args,
                        autonomy_level=AutonomyLevel(settings.security.autonomy_level),
                        is_kill_switch_active=settings.security.kill_switch_active,
                        caller="llm_agent",
                        turn_id=reply_id,
                    )
                    # Broadcast tool execution event to UI
                    await ws_manager.broadcast(
                        {
                            "type": "tool_executed",
                            "tool_name": tool_res.tool_name,
                            "tier": tool_res.tier.value,
                            "success": tool_res.success,
                            "output": tool_res.output,
                            "error": tool_res.error,
                            "requires_confirmation": tool_res.requires_confirmation,
                            "preview": tool_res.preview,
                            "execution_time_ms": tool_res.execution_time_ms,
                            "timestamp": datetime.now(UTC).isoformat(),
                        }
                    )

                    if tool_res.requires_confirmation:
                        tool_append = (
                            f"\n\n> ⚠️ **Action Requires Confirmation ({tool_res.tier.value}):**\n"
                            f"> {tool_res.preview or tool_res.output}\n"
                        )
                    elif tool_res.success:
                        out_str = (
                            json.dumps(tool_res.output, indent=2)
                            if isinstance(tool_res.output, (dict, list))
                            else str(tool_res.output)
                        )
                        tool_append = (
                            f"\n\n**Tool Output (`{t_name}`):**\n```json\n{out_str}\n```\n"
                        )
                    else:
                        tool_append = f"\n\n❌ **Tool Error (`{t_name}`):** {tool_res.error}\n"

                    if tool_res.untrusted_output:
                        from backend.security.taint import (
                            DOCUMENT_RESULT_MARKER,
                            neutralize_untrusted_content,
                        )

                        tool_append = f"\n\n{DOCUMENT_RESULT_MARKER}\n{neutralize_untrusted_content(tool_append)}"

                    accumulated_text += tool_append
                    await ws_manager.broadcast(
                        {
                            "type": "chat_stream",
                            "id": reply_id,
                            "chunk": tool_append,
                            "done": False,
                        }
                    )
                except Exception as t_err:
                    logger.error("Failed to execute detected tool call %s: %s", t_name, t_err)

        # Signal completion
        await ws_manager.broadcast(
            {
                "type": "chat_stream",
                "id": reply_id,
                "chunk": "",
                "done": True,
            }
        )

        # Append turn to conversation history (in-memory and SQLite)
        conversation_history.append({"role": "user", "content": user_text})
        conversation_history.append({"role": "assistant", "content": accumulated_text})

        try:
            conv = await conversation_manager.get_or_create_default_conversation()
            await conversation_manager.add_message(conv["id"], "user", user_text)
            await conversation_manager.add_message(conv["id"], "assistant", accumulated_text)
        except Exception as err:
            logger.warning("Failed to persist conversation turn: %s", err)

        # Record persistent audit log entry
        audit_record = await audit_manager.log_audit(
            tier="T0",
            action=f"llm_inference ({active_model})",
            status="completed",
            details=f"Generated {len(accumulated_text)} characters on CPU"
            + (f" (Used {len(relevant_memories)} memories)" if relevant_memories else ""),
        )
        await ws_manager.broadcast(
            {
                "type": "audit_entry",
                **audit_record,
            }
        )

    except asyncio.CancelledError:
        logger.info("Generation cancelled by user for reply_id: %s", reply_id)
        tts_manager.cancel_speech()
        voice_coordinator.on_tts_finish(speech_session_id)
        await ws_manager.broadcast({"type": "tts_audio_cancelled", "session_id": speech_session_id})
        await ws_manager.broadcast(
            {
                "type": "chat_stream",
                "id": reply_id,
                "chunk": "\n\n*(Generation stopped by user)*",
                "done": True,
            }
        )
    except OllamaProviderError as err:
        logger.error("Ollama streaming error: %s", err)
        await ws_manager.broadcast(
            {
                "type": "chat_message",
                "id": reply_id,
                "sender": "assistant",
                "text": f"**Inference Error**: {err}",
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )
    finally:
        await ws_manager.broadcast({"type": "state_change", "state": "idle"})
        from backend.security.taint import taint_tracker

        taint_tracker.clear_turn(reply_id)
        if active_streaming_tasks.get(websocket) is asyncio.current_task():
            active_streaming_tasks.pop(websocket, None)


async def resume_operator_and_report(wf_id: str, approval_id: str) -> None:
    from backend.operator.engine import operator_engine

    await ws_manager.broadcast({"type": "state_change", "state": "thinking"})
    wf_res = await operator_engine.resume_approved_workflow(wf_id, approval_id)
    await ws_manager.broadcast(
        {
            "type": "operator_command_result",
            "result": wf_res,
        }
    )

    # Announce outcome to user in chat and speech
    reply_id = f"jarvis-{int(datetime.now(UTC).timestamp() * 1000)}"
    st = wf_res.get("status")
    rec = wf_res.get("recipe", "operator action")
    if st == "completed":
        if rec == "whatsapp_send":
            last_step = wf_res.get("results", [])[-1].get("output", {})
            wa_status = last_step.get("status", "")
            recipient = last_step.get("recipient", "recipient")
            if wa_status == "sent_and_verified":
                msg = f"WhatsApp message to {recipient} has been sent and verified."
            elif wa_status == "fallback_manual_send":
                msg = f"WhatsApp chat with {recipient} has been opened and prefilled. Please review and press Send."
            else:
                msg = f"WhatsApp message to {recipient} dispatched ({wa_status})."
        elif rec == "notepad_write_save":
            msg = "File written and saved successfully."
        elif rec == "open_app":
            msg = "Application opened successfully."
        else:
            msg = f"Workflow '{rec}' completed successfully."
    elif st == "waiting_user":
        msg = f"Workflow '{rec}' is waiting for your review."
    else:
        err_detail = wf_res.get("error") or wf_res.get("message") or "Verification failed"
        msg = f"Workflow '{rec}' could not complete: {err_detail}"

    await ws_manager.broadcast(
        {
            "type": "chat_message",
            "id": reply_id,
            "sender": "assistant",
            "text": msg,
            "timestamp": datetime.now(UTC).isoformat(),
        }
    )
    asyncio.create_task(
        synthesize_and_broadcast_sentence(
            msg,
            session_id=f"ann-{int(datetime.now(UTC).timestamp())}",
            sentence_idx=0,
            reply_id=reply_id,
        )
    )
    await ws_manager.broadcast({"type": "state_change", "state": "idle"})


async def run_operator_command_and_report(websocket: WebSocket, prompt: str, task_id: str) -> None:
    from backend.operator.engine import operator_engine

    result = await operator_engine.handle_user_command(prompt, task_id)
    await ws_manager.send_json(websocket, {"type": "operator_command_result", "result": result})



async def dispatch_user_turn(websocket: WebSocket, user_text: str, user_msg_id: str) -> None:
    from backend.operator.execution import execute_once

    async def dispatch() -> dict[str, Any]:
        await _dispatch_user_turn(websocket, user_text, user_msg_id)
        return {"status": "dispatched"}

    receipt = await execute_once("turn:" + user_msg_id, user_text, dispatch)
    if receipt.get("duplicate") or receipt.get("status") == "failed":
        await ws_manager.send_json(websocket, {"type": "operator_command_result", "result": {
            **receipt, "task_id": user_msg_id, "device": None,
            "message": receipt.get("error") or "This task was already received. No action was repeated."}})


async def _deliver_local_result(websocket: WebSocket, user_text: str, user_msg_id: str, result: tuple[str, dict[str, Any]]) -> None:
    reply_text, tool_result = result
    if tool_result.get("requires_confirmation"):
        await ws_manager.broadcast({"type": "approval_requested", "approval": {
            "id": tool_result.get("approval_id"), "tool_name": tool_result["tool_name"],
            "tier": tool_result["tier"], "preview": tool_result.get("preview") or {},
        }})
    reply_id = f"jarvis-{int(datetime.now(UTC).timestamp() * 1000)}"
    if tool_result.get("tool_name") == "live_form_workflow":
        websocket.scope["jarvis_form_waiting_url"] = tool_result["output"]["state"] == "awaiting_url"
        await ws_manager.send_json(websocket, {"type": "tool_result", "result": tool_result})
    else:
        await ws_manager.broadcast({"type": "tool_result", "result": tool_result})
    await ws_manager.broadcast({"type": "chat_message", "id": reply_id,
                               "sender": "assistant", "text": reply_text,
                               "timestamp": datetime.now(UTC).isoformat()})
    conversation = await conversation_manager.get_or_create_default_conversation()
    stored_user_text = "[Live form request; private details omitted]" if tool_result.get("private_form_input") else "[Sensitive personal-memory input refused; value not retained]" if tool_result.get("sensitive_input_refused") else user_text
    await conversation_manager.add_message(conversation["id"], "user", stored_user_text)
    await conversation_manager.add_message(conversation["id"], "assistant", reply_text)
    conversation_history.extend([{"role": "user", "content": stored_user_text}, {"role": "assistant", "content": reply_text}])
    del conversation_history[:-40]
    session = tts_manager.new_session()
    asyncio.create_task(synthesize_and_broadcast_sentence(reply_text, session, 0, reply_id))
    await ws_manager.broadcast({"type": "state_change", "state": "idle"})
    if tool_result.get("untrusted_output"):
        from backend.security.taint import taint_tracker

        taint_tracker.clear_turn(user_msg_id)
    return


async def _dispatch_user_turn(websocket: WebSocket, user_text: str, user_msg_id: str) -> None:
    """Route user input (from chat text or voice transcript) to Operator or Brain streaming."""
    from backend.forms.commands import form_command

    if form_result := form_command(user_text, user_msg_id, websocket.scope.get("jarvis_form_waiting_url") is True):
        await _deliver_local_result(websocket, user_text, user_msg_id, form_result)
        return

    from backend.operator.device_routing import device_router
    from backend.operator.engine import operator_engine
    from backend.operator.models import OperatorAction
    from backend.operator.slots import extract_slots, extract_slots_hybrid
    from backend.storage.operator import workflow_run_store

    context = websocket.scope.get("jarvis_device_context")
    if not isinstance(context, str):
        context = uuid.uuid4().hex
        websocket.scope["jarvis_device_context"] = context
    plan = device_router.plan(user_text, context)
    if plan.action == "stop":
        await halt_all_actions("voice_or_text")
        await ws_manager.broadcast({"type": "operator_command_result", "result": {
            "status": "cancelled", "task_id": user_msg_id, "device": "all", "message": "Emergency stop active"}})
        await ws_manager.broadcast({"type": "chat_message", "id": "stop-" + user_msg_id, "sender": "assistant",
                                   "text": "Stopped JARVIS actions and speech.", "timestamp": datetime.now(UTC).isoformat()})
        await ws_manager.broadcast({"type": "state_change", "state": "idle"})
        return
    if plan.device == "android" and not plan.question:
        result = await operator_engine.handle_user_command(user_text, user_msg_id, device_context=context)
        await ws_manager.send_json(websocket, {"type": "operator_command_result", "result": result})
        if result.get("approval_id"):
            await ws_manager.broadcast({"type": "approval_requested", "approval": {
                "id": result["approval_id"], "tool_name": "phone_app_action", "tier": "T1", "preview": result.get("preview")}})
        await ws_manager.send_json(websocket, {"type": "chat_message", "id": "route-" + user_msg_id, "sender": "assistant",
                                            "text": result.get("message", "Phone action unavailable."), "timestamp": datetime.now(UTC).isoformat()})
        await ws_manager.send_json(websocket, {"type": "state_change", "state": "idle"})
        return
    if plan.question or plan.unavailable_reason:
        result = {"status": "clarification_needed" if plan.question else "unsupported" if plan.unavailable_reason else "permission_required", "task_id": user_msg_id,
                  "device": plan.device, "message": plan.question or plan.unavailable_reason or "Phone control is not enabled yet. No PC action was executed."}
        await ws_manager.send_json(websocket, {"type": "operator_command_result", "result": result})
        await ws_manager.send_json(websocket, {"type": "chat_message", "id": "route-" + user_msg_id, "sender": "assistant",
                                            "text": result["message"], "timestamp": datetime.now(UTC).isoformat()})
        await ws_manager.send_json(websocket, {"type": "state_change", "state": "idle"})
        return
    if plan.explicit:
        await ws_manager.send_json(websocket, {"type": "operator_command_result", "result": {
            "status": "routing", "task_id": user_msg_id, "device": "pc", "message": "Target: PC"}})
        user_text = plan.prompt

    lower_text = user_text.lower().strip()

    from backend.assistant.local_commands import run_local_command

    local_result = await run_local_command(user_text, user_msg_id)
    if local_result is not None:
        await _deliver_local_result(websocket, user_text, user_msg_id, local_result)
        return

    # 0a. Check for standalone wake word / greeting
    wake_greetings = {
        "hey jarvis",
        "ok jarvis",
        "okay jarvis",
        "jarvis",
        "hello jarvis",
        "hi jarvis",
        "arre jarvis",
        "sun jarvis",
        "bhai jarvis",
        "listen jarvis",
    }
    clean_greeting = re.sub(r"^[,\.\s!]+|[,\.\s!]+$", "", lower_text)
    if clean_greeting in wake_greetings:
        reply_id = f"jarvis-{int(datetime.now(UTC).timestamp() * 1000)}"
        reply_text = "Yes, I'm listening. How can I help you?"
        await ws_manager.broadcast(
            {
                "type": "chat_message",
                "id": reply_id,
                "sender": "assistant",
                "text": reply_text,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )
        await ws_manager.broadcast({"type": "state_change", "state": "listening"})
        asyncio.create_task(
            synthesize_and_broadcast_sentence(
                reply_text,
                session_id=f"ann-{int(datetime.now(UTC).timestamp())}",
                sentence_idx=0,
                reply_id=reply_id,
            )
        )
        return

    # 0b. Check if user is answering an active operator clarification question
    if operator_engine.has_pending_clarification():
        op_result = await operator_engine.resolve_clarification(user_text)
        await ws_manager.broadcast(
            {
                "type": "operator_command_result",
                "result": op_result,
            }
        )
        status = op_result.get("status")
        if status == "waiting_approval" and op_result.get("approval_id"):
            await ws_manager.broadcast(
                {
                    "type": "approval_requested",
                    "approval": {
                        "id": op_result.get("approval_id"),
                        "tool_name": op_result.get("recipe", "operator_action"),
                        "tier": op_result.get("tier", "T2"),
                        "preview": {
                            "description": op_result.get("preview", ""),
                            "workflow_id": op_result.get("run_id"),
                        },
                    },
                }
            )
        reply_id = f"jarvis-{int(datetime.now(UTC).timestamp() * 1000)}"
        if status == "waiting_approval":
            recipe = op_result.get("recipe", "operator action")
            tier = op_result.get("tier", "T2")
            reply_text = f"Thank you. I have prepared the plan for `{recipe}` ({tier}). Please review and approve on the confirmation card."
        elif status == "completed":
            reply_text = op_result.get("message") or "Workflow executed successfully."
        else:
            reply_text = f"Operator action initiated ({status})."

        await ws_manager.broadcast(
            {
                "type": "chat_message",
                "id": reply_id,
                "sender": "assistant",
                "text": reply_text,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )
        await ws_manager.broadcast({"type": "state_change", "state": "idle"})
        return

    # 1. Check if user is signalling completion of a follow-up workflow (e.g. "done", "kaam ho gaya")
    done_phrases = [
        "done",
        "kaam ho gaya",
        "ho gaya",
        "hogaya",
        "finished",
        "i'm done",
        "im done",
        "delete it",
        "delete file",
    ]
    is_done_msg = any(
        lower_text == p or lower_text.startswith(p + " ") or lower_text.endswith(" " + p)
        for p in done_phrases
    )

    if is_done_msg:
        recent_runs = await workflow_run_store.list_runs(limit=5)
        waiting_run = next(
            (r for r in recent_runs if r.status in ("waiting_user", "waiting_follow_up")), None
        )
        if waiting_run:
            follow_res = await operator_engine.handle_user_done_and_request_delete(waiting_run.id)
            await ws_manager.broadcast(
                {
                    "type": "operator_follow_up_result",
                    "result": follow_res,
                }
            )
            if follow_res.get("status") == "waiting_approval" and follow_res.get("approval_id"):
                await ws_manager.broadcast(
                    {
                        "type": "approval_requested",
                        "approval": {
                            "id": follow_res.get("approval_id"),
                            "tool_name": "operator_recycle_file",
                            "tier": follow_res.get("tier", "T4"),
                            "preview": {"description": follow_res.get("prompt", "")},
                        },
                    }
                )
            reply_id = f"jarvis-{int(datetime.now(UTC).timestamp() * 1000)}"
            if follow_res.get("status") == "waiting_approval":
                reply_text = (
                    f"Understood. I have prepared the file removal ticket ({follow_res.get('tier', 'T4')}) "
                    f"to move the file to the Windows Recycle Bin with a safety snapshot. Please confirm on the approval card."
                )
            else:
                reply_text = (
                    follow_res.get("message") or follow_res.get("error") or "Follow-up processed."
                )

            await ws_manager.broadcast(
                {
                    "type": "chat_message",
                    "id": reply_id,
                    "sender": "assistant",
                    "text": reply_text,
                    "timestamp": datetime.now(UTC).isoformat(),
                }
            )
            await ws_manager.broadcast({"type": "state_change", "state": "idle"})
            return

    # 2. Check if intent matches an operator recipe
    try:
        slots = extract_slots(user_text)
        if slots.action == OperatorAction.GENERAL_COMMAND and re.match(
            r"^(?:please\s+)?(?:open|launch|close|create|write|send|find|set|move|rename|delete|kholo|bhejo)\b", lower_text
        ):
            slots = await extract_slots_hybrid(user_text)
        if slots.action != OperatorAction.GENERAL_COMMAND:
            await ws_manager.broadcast({"type": "state_change", "state": "thinking"})
            op_result = await operator_engine.handle_user_command(user_text, user_msg_id, device_context=context)
            await ws_manager.broadcast(
                {
                    "type": "operator_command_result",
                    "result": op_result,
                }
            )
            status = op_result.get("status")
            if status == "waiting_approval" and op_result.get("approval_id"):
                await ws_manager.broadcast(
                    {
                        "type": "approval_requested",
                        "approval": {
                            "id": op_result.get("approval_id"),
                            "tool_name": op_result.get("recipe", "operator_action"),
                            "tier": op_result.get("tier", "T2"),
                            "preview": {
                                "description": op_result.get("preview", ""),
                                "workflow_id": op_result.get("run_id"),
                            },
                        },
                    }
                )
            reply_id = f"jarvis-{int(datetime.now(UTC).timestamp() * 1000)}"
            if status == "clarification_needed":
                reply_text = (
                    op_result.get("question") or "Could you clarify what you would like me to do?"
                )
            elif status == "waiting_approval":
                recipe = op_result.get("recipe", "operator action")
                tier = op_result.get("tier", "T2")
                reply_text = f"I've prepared a plan for `{recipe}` ({tier}). Please review and approve on the confirmation card."
            elif status == "completed":
                reply_text = op_result.get("message") or "Workflow executed successfully."
            elif status == "unsupported":
                reply_text = op_result.get("message") or "That operator workflow is not supported."
            elif status == "failed":
                err_msg = op_result.get("error") or op_result.get("message") or "Execution failed"
                reply_text = f"Action could not be completed: {err_msg}."
            else:
                reply_text = f"Operator action initiated ({status})."

            await ws_manager.broadcast(
                {
                    "type": "chat_message",
                    "id": reply_id,
                    "sender": "assistant",
                    "text": reply_text,
                    "timestamp": datetime.now(UTC).isoformat(),
                }
            )
            await ws_manager.broadcast({"type": "state_change", "state": "idle"})
            return
    except Exception as e:
        logger.warning(
            "Operator routing failed; refusing to replay through another executor: %s", e
        )
        await ws_manager.broadcast({"type": "operator_command_result", "result": {
            "status": "failed", "task_id": user_msg_id,
            "error": "Operator routing failed. Inspect task state before retrying."}})
        await ws_manager.broadcast({"type": "state_change", "state": "idle"})
        return

    # 3. Default: Fall back to normal LLM generation stream
    reply_id = f"jarvis-{int(datetime.now(UTC).timestamp() * 1000)}"
    await ws_manager.broadcast({"type": "state_change", "state": "thinking"})
    task = asyncio.create_task(stream_chat_generation(websocket, user_text, reply_id))
    track_command_task(websocket, task)


async def process_voice_audio(websocket: WebSocket, audio_b64: str, language: str, task_id: str | None = None) -> None:
    """Transcribe without blocking receipt of emergency stop and cancellation messages."""
    try:
        if get_settings().security.kill_switch_active:
            raise ValueError("Microphone input refused: emergency stop is active")
        if len(audio_b64) > 16 * 1024 * 1024:
            raise ValueError("Audio exceeds the 12 MB recording limit")
        audio_bytes = base64.b64decode(audio_b64, validate=True)
        result = await stt_engine.transcribe_bytes(audio_bytes, language=language)
        if get_settings().security.kill_switch_active:
            return
        transcript = result.get("text", "").strip()
        user_id = task_id or str(uuid.uuid4())
        await ws_manager.send_json(websocket, {"type": "voice_transcript", **result, "transcript": transcript,
                                             "task_id": user_id})
        if not transcript:
            await ws_manager.send_json(websocket, {"type": "state_change", "state": "idle"})
            return
        await ws_manager.broadcast({"type": "chat_message", "id": user_id, "sender": "user",
                                   "text": transcript, "timestamp": datetime.now(UTC).isoformat()})
        await dispatch_user_turn(websocket, transcript, user_id)
    except Exception as error:
        logger.warning("Voice processing unavailable: %s", error)
        await ws_manager.send_json(websocket, {"type": "voice_error", "message": str(error)})
        await ws_manager.send_json(websocket, {"type": "state_change", "state": "idle"})


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
) -> None:
    """WebSocket telemetry, control, and streaming endpoint with strict auth and allowlist checks."""
    settings = get_settings()
    configured_token = settings.security.session_token

    # 1. Host allowlist check (blocks DNS rebinding)
    host_pattern = get_host_allowlist_pattern()
    host_header = websocket.headers.get("host", "").split(",")[0].strip()
    origin_header = websocket.headers.get("origin")
    logger.info(
        "WS connection attempt: host='%s', origin='%s' (authentication redacted)",
        host_header,
        origin_header,
    )
    if not host_header or not host_pattern.match(host_header):
        logger.warning("Rejected WebSocket connection with invalid Host: '%s'", host_header)
        await websocket.close(code=1008, reason="Policy Violation: Invalid Host")
        return

    # 2. Origin check (reject non-local origins)
    origin_pattern = get_origin_allowlist_pattern()
    origin_header = websocket.headers.get("origin")
    if origin_header and not origin_pattern.match(origin_header.strip()):
        logger.warning("Rejected WebSocket connection with untrusted Origin: '%s'", origin_header)
        await websocket.close(code=1008, reason="Policy Violation: Untrusted Origin")
        return

    # 3. Authenticate via Bearer header or Sec-WebSocket-Protocol
    auth_header = websocket.headers.get("authorization", "")
    client_token = None
    if auth_header.startswith("Bearer "):
        client_token = auth_header[7:].strip()

    selected_subprotocol: str | None = None
    ws_proto = websocket.headers.get("sec-websocket-protocol", "")
    if ws_proto:
        parts = [p.strip() for p in ws_proto.split(",")]
        if len(parts) >= 2 and parts[0] == "jarvis-token":
            if not client_token:
                client_token = parts[1]
            selected_subprotocol = "jarvis-token"
        elif "jarvis-token" in parts:
            selected_subprotocol = "jarvis-token"

    if client_token:
        if not verify_session_token(client_token, configured_token):
            logger.warning("Unauthorized WebSocket connection rejected: invalid bearer token.")
            await websocket.close(code=1008, reason="Policy Violation: Unauthorized")
            return
        await ws_manager.connect(websocket, subprotocol=selected_subprotocol)
    else:
        # First-message authentication within 5 seconds
        await websocket.accept()
        try:
            raw_msg = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
            first_msg = json.loads(raw_msg)
            if first_msg.get("type") != "authenticate" or not verify_session_token(
                first_msg.get("token"), configured_token
            ):
                logger.warning("Unauthorized WebSocket: first message authentication failed.")
                await websocket.close(code=1008, reason="Policy Violation: Unauthorized")
                return
            async with ws_manager._lock:
                ws_manager.active_connections.append(websocket)
        except Exception as e:
            logger.warning("WebSocket first-message auth failed or timed out: %s", e)
            await websocket.close(code=1008, reason="Policy Violation: Auth timeout")
            return

    # Detect Ollama models on connect
    ollama_online = await ollama_provider.is_reachable()
    installed_models: list[str] = []
    if ollama_online:
        try:
            models_info = await ollama_provider.list_models()
            installed_models = [m.get("name", "") for m in models_info if m.get("name")]
            if installed_models:
                model_router.auto_assign_from_installed(installed_models)
        except Exception as err:
            logger.debug("Failed listing models on connect: %s", err)

    active_model = model_router.get_model_for_role(ModelRole.FAST_CHAT)

    # Fetch initial tasks and audit logs from persistent store
    initial_tasks = await task_manager.list_tasks(limit=30)
    initial_audit = await audit_manager.get_audit_logs(limit=30)
    conversation = await conversation_manager.get_or_create_default_conversation()
    saved_messages = await conversation_manager.get_messages(conversation["id"], limit=40)
    if not conversation_history:
        conversation_history.extend({"role": msg["sender"], "content": msg["text"]} for msg in saved_messages if msg["sender"] in ("user", "assistant"))

    # Send initial connection acknowledgment & system state
    await ws_manager.send_json(
        websocket,
        {
            "type": "connection_ack",
            "status": "authenticated",
            "app": "jarvis-core",
            "version": "0.1.0",
            "autonomy_level": settings.security.autonomy_level,
            "kill_switch_active": settings.security.kill_switch_active,
            "ollama_online": ollama_online,
            "installed_models": installed_models,
            "active_model": active_model,
            "tasks": initial_tasks,
            "audit_logs": initial_audit,
            "conversation_messages": saved_messages,
            "voice_stack": {
                "active_voice": tts_manager.active_voice,
                "speech_rate": tts_manager.speech_rate,
                "is_muted": tts_manager.is_muted,
                "wake_word_enabled": wake_word_detector.enabled,
                "wake_word_sensitivity": wake_word_detector.sensitivity,
            },
            "system_metrics": get_system_metrics(),
            "tools": [t["name"] for t in tool_registry.get_capabilities()],
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )

    try:
        while True:
            raw_text = await websocket.receive_text()
            try:
                message = json.loads(raw_text)
            except json.JSONDecodeError:
                await ws_manager.send_json(
                    websocket,
                    {"type": "error", "message": "Invalid JSON payload received"},
                )
                continue

            msg_type = message.get("type", "unknown")
            trace_id = message.get("trace_id", "ws-turn")
            current_trace_id.set(trace_id)

            if msg_type == "ping":
                await ws_manager.send_json(
                    websocket,
                    {"type": "pong", "timestamp": datetime.now(UTC).isoformat()},
                )

            elif msg_type == "get_metrics":
                await ws_manager.send_json(
                    websocket,
                    {"type": "system_metrics", "metrics": get_system_metrics()},
                )

            elif msg_type == "kill_switch":
                active = bool(message.get("active", False))
                settings.security.kill_switch_active = active
                if active:
                    from backend.vault.service import vault

                    vault.revoke()
                logger.warning("Kill switch state updated: ACTIVE=%s", active)

                # If active, cancel any currently streaming generation immediately
                if active:
                    from backend.operator.engine import operator_engine

                    await operator_engine.stop_all()
                    await stop_command_tasks()

                await ws_manager.broadcast(
                    {
                        "type": "kill_switch_state",
                        "active": active,
                        "updated_by": "client_ui",
                        "timestamp": datetime.now(UTC).isoformat(),
                    }
                )
                new_state = "error" if active else "idle"
                await ws_manager.broadcast(
                    {
                        "type": "state_change",
                        "state": new_state,
                    }
                )

            elif msg_type == "stop_generation":
                await stop_command_tasks(websocket)
                await ws_manager.broadcast({"type": "state_change", "state": "idle"})

            elif msg_type == "select_model":
                new_model = message.get("model")
                try:
                    if not isinstance(new_model, str):
                        raise ValueError("Model name must be a string")
                    selection_result = await model_router.save_role_models({ModelRole.FAST_CHAT: new_model})
                except ValueError as error:
                    await ws_manager.send_json(websocket, {"type": "error", "message": str(error)})
                except Exception as error:
                    logger.error("Model preference save failed: %s", error)
                    await ws_manager.send_json(websocket, {"type": "error", "message": "Model preference could not be saved; current selection kept"})
                else:
                    await ws_manager.broadcast({"type": "model_selected", "model": selection_result["config"]["fast_chat"],
                                                "persisted": True, "timestamp": datetime.now(UTC).isoformat()})

            elif msg_type == "run_benchmark":
                bench_model = message.get("model") or model_router.get_model_for_role(
                    ModelRole.FAST_CHAT
                )
                logger.info("Initiating hardware benchmark for: %s", bench_model)
                await ws_manager.broadcast(
                    {
                        "type": "benchmark_started",
                        "model": bench_model,
                    }
                )
                try:
                    bench_res = await benchmark_runner.run_benchmark(bench_model)
                    await ws_manager.broadcast(
                        {
                            "type": "benchmark_completed",
                            "results": bench_res.to_dict(),
                        }
                    )
                except Exception as err:
                    logger.error("Benchmark failed: %s", err)
                    await ws_manager.broadcast(
                        {
                            "type": "benchmark_error",
                            "error": str(err),
                        }
                    )

            elif msg_type == "set_autonomy":
                new_autonomy = message.get("level")
                if new_autonomy in [e.value for e in AutonomyLevel]:
                    settings.security.autonomy_level = AutonomyLevel(new_autonomy).value
                    logger.info("Autonomy level changed to %s", new_autonomy)
                    await ws_manager.broadcast(
                        {
                            "type": "autonomy_state",
                            "level": new_autonomy,
                            "timestamp": datetime.now(UTC).isoformat(),
                        }
                    )
                else:
                    await ws_manager.send_json(
                        websocket,
                        {"type": "error", "message": f"Invalid autonomy level: {new_autonomy}"},
                    )

            elif msg_type == "set_state":
                state = message.get("state", "idle")
                if state in ("idle", "listening", "thinking", "speaking", "error"):
                    await ws_manager.broadcast(
                        {
                            "type": "state_change",
                            "state": state,
                        }
                    )

            elif msg_type == "user_message":
                user_text = message.get("text", "").strip()
                if not user_text:
                    continue

                if settings.security.kill_switch_active:
                    await ws_manager.send_json(
                        websocket,
                        {
                            "type": "chat_message",
                            "id": f"msg-{int(datetime.now(UTC).timestamp() * 1000)}",
                            "sender": "system",
                            "text": "Cannot process command: Global Kill Switch is ACTIVE.",
                            "timestamp": datetime.now(UTC).isoformat(),
                        },
                    )
                    continue

                # Echo user message into chat stream
                user_msg_id = str(message.get("task_id") or uuid.uuid4())
                await ws_manager.broadcast(
                    {
                        "type": "chat_message",
                        "id": user_msg_id,
                        "sender": "user",
                        "text": user_text,
                        "timestamp": datetime.now(UTC).isoformat(),
                    }
                )

                # Dispatch turn to operator or LLM stream
                task = asyncio.create_task(dispatch_user_turn(websocket, user_text, user_msg_id))
                track_command_task(websocket, task)

            elif msg_type == "get_tasks":
                tasks = await task_manager.list_tasks(limit=50)
                await ws_manager.send_json(websocket, {"type": "tasks_list", "tasks": tasks})

            elif msg_type == "create_task":
                title = message.get("title", "").strip()
                if title:
                    new_task = await task_manager.create_task(
                        title=title,
                        description=message.get("description", ""),
                        priority=message.get("priority", "medium"),
                        due_at=message.get("due_at"),
                    )
                    await ws_manager.broadcast({"type": "task_created", "task": new_task})

            elif msg_type == "toggle_task":
                task_id = message.get("task_id", "")
                if task_id:
                    updated_task = await task_manager.toggle_task_status(task_id)
                    if updated_task:
                        await ws_manager.broadcast({"type": "task_updated", "task": updated_task})

            elif msg_type == "delete_task":
                task_id = message.get("task_id", "")
                if task_id:
                    await task_manager.delete_task(task_id)
                    await ws_manager.broadcast({"type": "task_deleted", "task_id": task_id})

            # Phase 5: Tool Execution Handlers
            elif msg_type == "execute_tool":
                tool_name = message.get("tool_name", "")
                arguments = message.get("arguments", {})
                approval_id = message.get("approval_id")
                turn_id = message.get("turn_id")
                dry_run = bool(message.get("dry_run", False))

                result = await tool_executor.execute_tool(
                    tool_name=tool_name,
                    arguments=arguments,
                    autonomy_level=AutonomyLevel(settings.security.autonomy_level),
                    is_kill_switch_active=settings.security.kill_switch_active,
                    dry_run=dry_run,
                    approval_id=approval_id,
                    turn_id=turn_id,
                    caller="websocket_client",
                )

                response_data = {
                    "type": "tool_executed",
                    "tool_name": result.tool_name,
                    "tier": result.tier.value,
                    "success": result.success,
                    "output": result.output,
                    "error": result.error,
                    "requires_confirmation": result.requires_confirmation,
                    "preview": result.preview,
                    "approval_id": result.approval_id,
                    "execution_time_ms": result.execution_time_ms,
                    "timestamp": datetime.now(UTC).isoformat(),
                }
                await ws_manager.send_json(websocket, response_data)
                if result.requires_confirmation and result.approval_id:
                    await ws_manager.broadcast(
                        {
                            "type": "approval_requested",
                            "approval": {
                                "id": result.approval_id,
                                "tool_name": result.tool_name,
                                "tier": result.tier.value,
                                "preview": result.preview,
                            },
                        }
                    )
                elif result.success and not dry_run and not result.requires_confirmation:
                    await ws_manager.broadcast(response_data)

            elif msg_type == "approval_decision":
                approval_id = message.get("approval_id", "")
                decision = message.get("decision", "deny")
                reason = message.get("reason", "")
                try:
                    res = confirmation_broker.resolve_decision(approval_id, decision, reason)
                    await ws_manager.broadcast(
                        {
                            "type": "approval_resolved",
                            "approval_id": approval_id,
                            "status": res.status.value,
                            "decision": decision,
                            "timestamp": datetime.now(UTC).isoformat(),
                        }
                    )

                    # Resume operator workflow or execute delete if this was an operator approval
                    if decision == "approve":
                        from backend.operator.engine import operator_engine

                        wf_id = res.preview.get("workflow_id")
                        if wf_id:
                            task = asyncio.create_task(resume_operator_and_report(wf_id, approval_id))
                            track_command_task(websocket, task)

                        elif res.preview.get("action") == "delete" and res.preview.get(
                            "artifact_id"
                        ):
                            del_res = await operator_engine.execute_approved_recycle_delete(
                                res.preview["artifact_id"], approval_id
                            )
                            await ws_manager.broadcast(
                                {
                                    "type": "operator_follow_up_result",
                                    "result": del_res,
                                }
                            )
                            reply_id = f"jarvis-{int(datetime.now(UTC).timestamp() * 1000)}"
                            del_msg = (
                                del_res.get("message")
                                or "File moved to Windows Recycle Bin with safety snapshot."
                            )
                            await ws_manager.broadcast(
                                {
                                    "type": "chat_message",
                                    "id": reply_id,
                                    "sender": "assistant",
                                    "text": del_msg,
                                    "timestamp": datetime.now(UTC).isoformat(),
                                }
                            )
                            asyncio.create_task(
                                synthesize_and_broadcast_sentence(
                                    del_msg,
                                    session_id=f"ann-{int(datetime.now(UTC).timestamp())}",
                                    sentence_idx=0,
                                    reply_id=reply_id,
                                )
                            )
                        else:
                            tool_result = await tool_executor.execute_tool(
                                res.tool_name, res.arguments,
                                autonomy_level=AutonomyLevel(settings.security.autonomy_level),
                                is_kill_switch_active=settings.security.kill_switch_active,
                                approval_id=res.id, turn_id=res.trace_id, caller="approved_hud_action",
                            )
                            await ws_manager.broadcast({"type": "tool_executed", **tool_result.model_dump(mode="json")})
                            phone_queued = res.tool_name == "phone_app_action" and tool_result.success and not tool_result.requires_confirmation
                            if phone_queued:
                                await ws_manager.broadcast({"type": "operator_command_result", "result": tool_result.output})
                            await ws_manager.broadcast({"type": "chat_message",
                                "id": f"approval-result-{res.id}", "sender": "assistant",
                                "text": "Phone task queued; awaiting device verification." if phone_queued else f"Approved action `{res.tool_name}` completed: {json.dumps(tool_result.output)}" if tool_result.success and not tool_result.requires_confirmation else f"Action unavailable: {tool_result.error or 'approval required'}",
                                "timestamp": datetime.now(UTC).isoformat()})
                    elif decision == "deny":
                        reply_id = f"jarvis-{int(datetime.now(UTC).timestamp() * 1000)}"
                        deny_msg = (
                            f"Action cancelled. Confirmation ticket [{approval_id}] was denied."
                        )
                        await ws_manager.broadcast(
                            {
                                "type": "chat_message",
                                "id": reply_id,
                                "sender": "assistant",
                                "text": deny_msg,
                                "timestamp": datetime.now(UTC).isoformat(),
                            }
                        )
                except Exception as err:
                    await ws_manager.send_json(websocket, {"type": "error", "message": str(err)})

            elif msg_type == "get_pending_approvals":
                pending = confirmation_broker.list_pending()
                await ws_manager.send_json(
                    websocket,
                    {
                        "type": "pending_approvals_list",
                        "approvals": [a.model_dump() for a in pending],
                    },
                )

            elif msg_type == "get_tools":
                capabilities = tool_registry.get_capabilities()
                await ws_manager.send_json(
                    websocket,
                    {"type": "tools_list", "tools": capabilities},
                )

            # Phase 4: Voice Stack Event Handlers
            elif msg_type == "voice_audio_complete":
                audio_b64 = message.get("audio_base64", "")
                language = message.get("language", "auto")
                if audio_b64:
                    previous = active_streaming_tasks.get(websocket)
                    if previous and not previous.done():
                        previous.cancel()
                    task = asyncio.create_task(
                        process_voice_audio(websocket, audio_b64, language, str(message.get("task_id") or uuid.uuid4()))
                    )
                    track_command_task(websocket, task)

            elif msg_type == "barge_in":
                # User interrupted active audio
                logger.info("Received barge_in signal.")
                if websocket in active_streaming_tasks:
                    active_streaming_tasks[websocket].cancel()
                interrupted_info = voice_coordinator.handle_barge_in()
                await ws_manager.broadcast(
                    {
                        "type": "barge_in_active",
                        **interrupted_info,
                    }
                )
                await ws_manager.broadcast({"type": "state_change", "state": "listening"})

            elif msg_type == "select_voice":
                voice = message.get("voice")
                if voice:
                    tts_manager.set_voice(voice)
                    await ws_manager.broadcast({"type": "voice_selected", "voice": voice})

            elif msg_type == "set_speech_rate":
                rate = float(message.get("rate", 1.0))
                tts_manager.set_rate(rate)
                await ws_manager.broadcast(
                    {"type": "speech_rate_changed", "rate": tts_manager.speech_rate}
                )

            elif msg_type == "set_tts_muted":
                muted = bool(message.get("muted", False))
                tts_manager.set_muted(muted)
                await ws_manager.broadcast({"type": "tts_mute_state", "is_muted": muted})

            elif msg_type == "toggle_wake_word":
                enabled = bool(message.get("enabled", False))
                if enabled:
                    wake_word_detector.enable()
                else:
                    wake_word_detector.disable()
                await ws_manager.broadcast(
                    {
                        "type": "wake_word_state",
                        "enabled": wake_word_detector.enabled,
                        "sensitivity": wake_word_detector.sensitivity,
                    }
                )

            elif msg_type == "fast_ack":
                ack_text = voice_coordinator.format_acknowledgment()
                speech_session = tts_manager.new_session()
                wav_bytes, _ = await tts_manager.synthesize_sentence(
                    ack_text, session_id=speech_session
                )
                if wav_bytes:
                    await ws_manager.broadcast(
                        {
                            "type": "fast_ack_audio",
                            "session_id": speech_session,
                            "audio_base64": base64.b64encode(wav_bytes).decode("ascii"),
                        }
                    )

            elif msg_type == "operator_command":
                prompt = str(message.get("prompt", "")).strip()
                task = asyncio.create_task(
                    run_operator_command_and_report(websocket, prompt, str(message.get("task_id") or uuid.uuid4()))
                )
                track_command_task(websocket, task)

            elif msg_type == "operator_follow_up":
                from backend.operator.engine import operator_engine

                run_id = str(message.get("run_id", "")).strip()
                follow_up_result = await operator_engine.handle_user_done_and_request_delete(run_id)
                await ws_manager.send_json(
                    websocket,
                    {"type": "operator_follow_up_result", "result": follow_up_result},
                )

            elif msg_type == "robotics_stream_start":
                rate_hz = int(message.get("rate_hz", 20))
                auto_step = bool(message.get("auto_step", True))
                if websocket in active_robotics_tasks:
                    active_robotics_tasks[websocket].cancel()
                task = asyncio.create_task(
                    stream_robotics_telemetry(websocket, rate_hz=rate_hz, auto_step=auto_step)
                )
                active_robotics_tasks[websocket] = task
                await ws_manager.send_json(
                    websocket,
                    {
                        "type": "robotics_stream_status",
                        "status": "active",
                        "rate_hz": rate_hz,
                        "auto_step": auto_step,
                    },
                )

            elif msg_type == "robotics_stream_stop":
                if websocket in active_robotics_tasks:
                    active_robotics_tasks[websocket].cancel()
                    active_robotics_tasks.pop(websocket, None)
                await ws_manager.send_json(
                    websocket,
                    {"type": "robotics_stream_status", "status": "stopped"},
                )

            else:
                logger.debug("Unhandled WebSocket message type: %s", msg_type)

    except WebSocketDisconnect:
        await stop_command_tasks(websocket)
        if websocket in active_streaming_tasks:
            active_streaming_tasks[websocket].cancel()
            active_streaming_tasks.pop(websocket, None)
        if websocket in active_robotics_tasks:
            active_robotics_tasks[websocket].cancel()
            active_robotics_tasks.pop(websocket, None)
        await ws_manager.disconnect(websocket)
    except Exception as exc:
        logger.error("WebSocket unhandled exception: %s", exc)
        if websocket in active_streaming_tasks:
            active_streaming_tasks[websocket].cancel()
            active_streaming_tasks.pop(websocket, None)
        if websocket in active_robotics_tasks:
            active_robotics_tasks[websocket].cancel()
            active_robotics_tasks.pop(websocket, None)
        await ws_manager.disconnect(websocket)
