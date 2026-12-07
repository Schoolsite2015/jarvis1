"""FastAPI application for JARVIS Core."""

import asyncio
import json
import os
import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any, Literal, cast

import httpx
import psutil
from fastapi import FastAPI, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.api.websocket import router as ws_router
from backend.api.websocket import ws_manager
from backend.core.config import get_settings
from backend.core.logging import get_logger, setup_logging
from backend.operator.engine import operator_engine
from backend.operator.models import (
    OperatorCommandRequest,
    OperatorContactCreate,
    OperatorFollowUpDoneRequest,
    TrustGrantCreate,
)
from backend.security.auth import AuthSecurityMiddleware
from backend.security.confirmation import confirmation_broker
from backend.security.hotkey import global_hotkey_manager
from backend.security.permissions import PermissionTier
from backend.storage.audit import audit_manager
from backend.storage.database import db
from backend.storage.memories import memory_manager
from backend.storage.migration_data import migrator
from backend.storage.migrations import MigrationRunner
from backend.storage.operator import (
    artifact_registry,
    contact_manager,
    trust_grant_manager,
    whatsapp_tracker,
    workflow_run_store,
)
from backend.storage.tasks import task_manager

logger = get_logger("api")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Lifecycle startup and shutdown context."""
    settings = get_settings()
    setup_logging(settings.server.log_level)
    from backend.vault.service import vault

    await asyncio.to_thread(vault.status)  # Restore durable private-display claims before accepting clients.
    logger.info("Initializing JARVIS Core v0.1.0...")
    logger.info("Host: %s, Port: %d", settings.server.host, settings.server.port)
    logger.info("Autonomy Level: %s", settings.security.autonomy_level)

    # Refuse to boot if JARVIS_TEST_MODE is set outside pytest execution
    if os.environ.get("JARVIS_TEST_MODE") == "1":
        in_pytest = "pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ
        if not in_pytest:
            raise RuntimeError(
                "Security refusal: JARVIS_TEST_MODE=1 is strictly prohibited outside pytest execution."
            )

    # Detect OneDrive and warn if running inside synced folder
    migrator.check_onedrive_status()

    # Initialize SQLite database and run schema migrations
    runner = MigrationRunner(db)
    applied = await runner.run_migrations()
    if applied:
        logger.info("Applied database migrations: %s", applied)
    else:
        logger.info("Database schema up to date.")

    # Explicit model choices must be restored before the first API/WebSocket client.
    from backend.brain.router import model_router

    await model_router.restore_saved_roles()

    # Start OS-level global hotkey listener
    global_hotkey_manager.start()
    loop = asyncio.get_running_loop()

    async def halt_connected_sessions_async() -> None:
        from backend.api.websocket import stop_command_tasks
        from backend.voice.tts import tts_manager

        await operator_engine.stop_all()
        await stop_command_tasks()
        tts_manager.cancel_speech()
        asyncio.create_task(ws_manager.broadcast({"type": "kill_switch_state", "active": True,
                                                 "updated_by": "global_hotkey"}))

    def on_global_stop() -> None:
        loop.call_soon_threadsafe(lambda: asyncio.create_task(halt_connected_sessions_async()))

    global_hotkey_manager.on_emergency_stop_callbacks.append(on_global_stop)

    # Start autonomous scheduler engine
    from backend.scheduler.engine import scheduler_engine

    await scheduler_engine.start()

    yield
    logger.info("Shutting down JARVIS Core...")
    from backend.forms.live import live_forms
    from backend.robotics.bridge import robotics_bridge

    if live_forms.job:
        await live_forms.close_job(live_forms.job)
    vault.revoke()
    robotics_bridge.shutdown()
    await scheduler_engine.stop()
    global_hotkey_manager.stop()
    global_hotkey_manager.on_emergency_stop_callbacks.remove(on_global_stop)
    await ws_manager.broadcast(
        {
            "type": "server_shutdown",
            "message": "JARVIS Core is shutting down gracefully.",
        }
    )


def create_app() -> FastAPI:
    """Application factory for FastAPI service."""
    settings = get_settings()

    app = FastAPI(
        title="JARVIS Core API",
        version="0.1.0",
        description="Local-first AI Operating Assistant Core Backend",
        lifespan=lifespan,
    )

    # Restrict CORS strictly to loopback / local dev origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            f"http://127.0.0.1:{settings.server.frontend_port}",
            f"http://localhost:{settings.server.frontend_port}",
        ],
        allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )
    # Enforce Host allowlist, Origin validation, Content-Type, and Bearer Auth on all non-health routes
    app.add_middleware(AuthSecurityMiddleware)

    app.include_router(ws_router)
    from backend.api.personal import router as personal_router

    app.include_router(personal_router)
    from backend.api.forms import router as forms_router

    app.include_router(forms_router)
    from backend.api.vault import router as vault_router
    from backend.api.vault_live import router as vault_live_router

    app.include_router(vault_router)
    app.include_router(vault_live_router, prefix="/vault")
    from backend.api.companion import router as companion_router

    app.include_router(companion_router)
    from backend.api.phone_control import router as phone_control_router

    app.include_router(phone_control_router)
    from backend.api.companion_network import router as companion_network_router

    app.include_router(companion_network_router)
    from backend.api.receptionist import router as receptionist_router

    app.include_router(receptionist_router)
    from backend.robotics.router import router as robotics_router

    app.include_router(robotics_router)

    # Health & System Status Probes
    @app.get("/health")
    async def health_check() -> dict[str, str]:
        """Minimal unauthenticated liveness check for JARVIS Core."""
        return {"status": "ok"}

    # Approvals Management Endpoints for HUD
    class ApprovalDecisionRequest(BaseModel):
        decision: Literal["approve", "deny"]
        reason: str = ""

    @app.get("/approvals/pending")
    async def list_pending_approvals() -> list[dict[str, Any]]:
        """List currently pending action approvals for HUD."""
        return [a.model_dump() for a in confirmation_broker.list_pending()]

    @app.post("/approvals/{approval_id}/decision")
    async def decide_approval(approval_id: str, req: ApprovalDecisionRequest) -> dict[str, Any]:
        """Resolve pending action approval from authenticated HUD."""
        try:
            res = confirmation_broker.resolve_decision(approval_id, req.decision, req.reason)
            return res.model_dump()
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err

    @app.get("/status")
    async def system_status() -> dict[str, Any]:
        """Readiness and subsystem status probe."""
        cfg = get_settings()

        # Check Ollama connectivity
        ollama_reachable = False
        try:
            async with httpx.AsyncClient(timeout=1.0) as client:
                res = await client.get(f"{cfg.brain.ollama_url}/api/version")
                ollama_reachable = res.status_code == 200
        except Exception:
            ollama_reachable = False

        memory_info = psutil.virtual_memory()

        return {
            "status": "ready",
            "environment": cfg.jarvis_env,
            "subsystems": {
                "server": {"status": "online", "host": cfg.server.host, "port": cfg.server.port},
                "brain": {
                    "provider": cfg.brain.provider,
                    "url": cfg.brain.ollama_url,
                    "reachable": ollama_reachable,
                    "default_model": cfg.brain.default_model,
                },
                "security": {
                    "autonomy_level": cfg.security.autonomy_level,
                    "kill_switch_active": cfg.security.kill_switch_active,
                },
                "system": {
                    "cpu_percent": psutil.cpu_percent(),
                    "ram_used_gb": round(memory_info.used / (1024**3), 2),
                    "ram_total_gb": round(memory_info.total / (1024**3), 2),
                },
            },
        }

    # Brain & Benchmark Endpoints
    @app.get("/brain/models")
    async def list_brain_models() -> dict[str, Any]:
        """Query installed models from local Ollama instance."""
        from backend.brain.ollama import OllamaProvider

        provider = OllamaProvider()
        reachable = await provider.is_reachable()
        models: list[dict[str, Any]] = []
        if reachable:
            try:
                models = await provider.list_models()
            except Exception as e:
                logger.warning("Error listing models: %s", e)
        return {"reachable": reachable, "models": models}

    class BenchmarkRequest(BaseModel):
        model_name: str

    @app.post("/brain/benchmark")
    async def run_model_benchmark(req: BenchmarkRequest) -> dict[str, Any]:
        """Run latency, TTFT, and throughput benchmark on a candidate model."""
        from backend.brain.benchmark import HardwareBenchmark

        benchmark = HardwareBenchmark()
        result = await benchmark.run_benchmark(req.model_name)
        return result.to_dict()

    @app.get("/brain/benchmark/latest")
    async def get_latest_benchmark() -> list[dict[str, Any]]:
        """Retrieve latest saved benchmark results from disk."""
        from backend.brain.benchmark import latest_benchmark_path

        latest_path = latest_benchmark_path()
        if latest_path.exists():
            try:
                with open(latest_path, encoding="utf-8") as f:
                    return cast(list[dict[str, Any]], json.load(f))
            except Exception as e:
                logger.warning("Error reading latest benchmark: %s", e)
        return []

    class RouterConfigRequest(BaseModel):
        fast_chat: str | None = None
        reasoning: str | None = None
        tool_calling: str | None = None
        embeddings: str | None = None
        vision: str | None = None

    @app.get("/brain/router/config")
    async def get_router_config() -> dict[str, Any]:
        """Retrieve active model router role mappings."""
        from backend.brain.router import model_router

        return {
            "fast_chat": model_router.config.fast_chat,
            "reasoning": model_router.config.reasoning,
            "tool_calling": model_router.config.tool_calling,
            "embeddings": model_router.config.embeddings,
            "vision": model_router.config.vision,
        }

    @app.post("/brain/router/config")
    async def update_router_config(req: RouterConfigRequest) -> dict[str, Any]:
        """Update model router role mappings with safety validation."""
        from backend.brain.router import ModelRole, model_router

        updates = {role: value for role in ModelRole if (value := getattr(req, role.value)) is not None}
        try:
            result = await model_router.save_role_models(updates)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        except Exception as e:
            logger.error("Model preference save failed: %s", e)
            raise HTTPException(status_code=503, detail="Model preference could not be saved; current selection kept") from e
        if ModelRole.FAST_CHAT in updates:
            await ws_manager.broadcast({"type": "model_selected", "model": result["config"]["fast_chat"], "persisted": True})
        return result

    # Phase 10.1: Weather Location Settings Endpoints
    class WeatherSettingsRequest(BaseModel):
        location_name: str = Field(min_length=1, max_length=100)
        latitude: float = Field(ge=-90.0, le=90.0)
        longitude: float = Field(ge=-180.0, le=180.0)

    @app.get("/settings/weather")
    async def get_weather_settings() -> dict[str, Any]:
        """Fetch current configured weather location coordinates and name."""
        from backend.storage.settings_store import settings_store

        name = (
            await settings_store.get("weather_location_name", "Varanasi, India")
            or "Varanasi, India"
        )
        lat_str = await settings_store.get("weather_latitude", "25.3176") or "25.3176"
        lon_str = await settings_store.get("weather_longitude", "82.9739") or "82.9739"
        return {
            "location_name": name,
            "latitude": float(lat_str),
            "longitude": float(lon_str),
            "outbound_notice": "[Outbound External Request: Open-Meteo Public API] (this request left your machine)",
        }

    @app.post("/settings/weather")
    async def update_weather_settings(req: WeatherSettingsRequest) -> dict[str, Any]:
        """Update configured weather location coordinates and city name."""
        from backend.storage.settings_store import settings_store

        await settings_store.set("weather_location_name", req.location_name)
        await settings_store.set("weather_latitude", str(req.latitude))
        await settings_store.set("weather_longitude", str(req.longitude))
        return {
            "status": "success",
            "location_name": req.location_name,
            "latitude": req.latitude,
            "longitude": req.longitude,
            "outbound_notice": "[Outbound External Request: Open-Meteo Public API] (this request left your machine)",
        }

    # Phase 3: Task & Routine Persistence Endpoints
    class CreateTaskRequest(BaseModel):
        title: str = Field(min_length=1, max_length=200)
        description: str = Field(default="", max_length=1000)
        priority: str = Field(default="medium", pattern="^(low|medium|high)$")
        tier: str = Field(default="T1")
        due_at: str | None = None
        reminder_at: str | None = None

    class UpdateTaskRequest(BaseModel):
        title: str | None = None
        description: str | None = None
        status: str | None = Field(default=None, pattern="^(pending|completed|cancelled)$")
        priority: str | None = Field(default=None, pattern="^(low|medium|high)$")
        due_at: str | None = None
        reminder_at: str | None = None

    @app.get("/tasks")
    async def list_tasks(status: str | None = None) -> list[dict[str, Any]]:
        """Retrieve stored tasks."""
        return await task_manager.list_tasks(status=status)

    @app.post("/tasks")
    async def create_task(req: CreateTaskRequest) -> dict[str, Any]:
        """Create a new task in SQLite."""
        task = await task_manager.create_task(
            title=req.title,
            description=req.description,
            priority=req.priority,
            tier=req.tier,
            due_at=req.due_at,
            reminder_at=req.reminder_at,
        )
        await ws_manager.broadcast({"type": "task_created", "task": task})
        return task

    @app.patch("/tasks/{task_id}")
    async def update_task(task_id: str, req: UpdateTaskRequest) -> dict[str, Any]:
        """Update fields of an existing task."""
        updated = await task_manager.update_task(
            task_id=task_id,
            title=req.title,
            description=req.description,
            status=req.status,
            priority=req.priority,
            due_at=req.due_at,
            reminder_at=req.reminder_at,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Task not found")
        await ws_manager.broadcast({"type": "task_updated", "task": updated})
        return updated

    @app.post("/tasks/{task_id}/toggle")
    async def toggle_task_status(task_id: str) -> dict[str, Any]:
        """Toggle a task between pending and completed."""
        toggled = await task_manager.toggle_task_status(task_id)
        if not toggled:
            raise HTTPException(status_code=404, detail="Task not found")
        await ws_manager.broadcast({"type": "task_updated", "task": toggled})
        return toggled

    @app.delete("/tasks/{task_id}")
    async def delete_task(task_id: str) -> dict[str, bool]:
        """Delete a task."""
        deleted = await task_manager.delete_task(task_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Task not found")
        await ws_manager.broadcast({"type": "task_deleted", "task_id": task_id})
        return {"success": True}

    # Phase 3: Memory Store Endpoints
    class CreateMemoryRequest(BaseModel):
        content: str = Field(min_length=3, max_length=1000)
        category: str = Field(default="general", max_length=50)
        expires_at: str | None = None
        approval_id: str | None = None

    async def legacy_memory_action(tool_name: str, arguments: dict[str, Any], approval_id: str | None) -> dict[str, Any]:
        from backend.api.personal import run_personal_action

        result = await run_personal_action(tool_name, arguments, approval_id)
        if result.get("requires_confirmation"):
            await ws_manager.broadcast({"type": "approval_requested", "approval": {
                "id": result["approval_id"], "tool_name": result["tool_name"],
                "tier": result["tier"], "preview": result.get("preview", {}),
            }})
        return result

    @app.get("/memories")
    async def list_memories(category: str | None = None) -> list[dict[str, Any]]:
        """Retrieve stored memories."""
        return await memory_manager.list_memories(category=category)

    @app.post("/memories")
    async def create_memory(req: CreateMemoryRequest) -> dict[str, Any]:
        """Create a user-approved memory with sensitive data check."""
        return await legacy_memory_action("remember_memory", {
            "content": req.content, "category": req.category, "expires_at": req.expires_at,
        }, req.approval_id)

    @app.delete("/memories/{memory_id}")
    async def delete_memory(memory_id: str, approval_id: str | None = None) -> dict[str, Any]:
        """Request reversible T4 archive through the same broker as Personal Center."""
        return await legacy_memory_action("archive_memory", {"memory_id": memory_id}, approval_id)

    class SearchMemoryRequest(BaseModel):
        query: str = Field(min_length=1, max_length=500)
        limit: int = Field(default=5, ge=1, le=20)

    @app.post("/memories/search")
    async def search_memories_endpoint(req: SearchMemoryRequest) -> list[dict[str, Any]]:
        """Search approved, active, non-expired memories using bounded local FTS5."""
        return await memory_manager.search_memories_hybrid(req.query, limit=req.limit)

    # Phase 3: Conversational History & Encrypted Export Endpoints
    class CreateConversationRequest(BaseModel):
        title: str = Field(default="New Session", max_length=100)

    class ExportEncryptedRequest(BaseModel):
        passphrase: str = Field(min_length=8, max_length=128)

    @app.get("/conversations")
    async def list_conversations_endpoint(limit: int = 20) -> list[dict[str, Any]]:
        """List active and historical conversations."""
        from backend.storage.conversations import conversation_manager

        return await conversation_manager.list_conversations(limit=limit)

    @app.post("/conversations")
    async def create_conversation_endpoint(req: CreateConversationRequest) -> dict[str, Any]:
        """Create a new conversational thread."""
        from backend.storage.conversations import conversation_manager

        return await conversation_manager.create_conversation(title=req.title)

    @app.get("/conversations/{conversation_id}/messages")
    async def get_conversation_messages_endpoint(
        conversation_id: str, limit: int = 100
    ) -> list[dict[str, Any]]:
        """Retrieve recent message history for a conversation."""
        from backend.storage.conversations import conversation_manager

        return await conversation_manager.get_messages(conversation_id, limit=limit)

    @app.get("/conversations/search")
    async def search_conversations_endpoint(q: str, limit: int = 20) -> list[dict[str, Any]]:
        """Search through conversation logs for matching terms."""
        from backend.storage.conversations import conversation_manager

        return await conversation_manager.search_conversations(query=q, limit=limit)

    @app.post("/conversations/{conversation_id}/title")
    async def generate_conversation_title_endpoint(conversation_id: str) -> dict[str, str]:
        """Derive and set a conversation title from user intent."""
        from backend.storage.conversations import conversation_manager

        title = await conversation_manager.generate_title(conversation_id)
        return {"id": conversation_id, "title": title}

    @app.post("/conversations/{conversation_id}/summarize")
    async def summarize_conversation_endpoint(conversation_id: str) -> dict[str, str]:
        """Produce a summarized overview of past conversation exchanges."""
        from backend.storage.conversations import conversation_manager

        summary = await conversation_manager.summarize_conversation(conversation_id)
        return {"id": conversation_id, "summary": summary}

    @app.post("/conversations/{conversation_id}/export-encrypted")
    async def export_conversation_encrypted_endpoint(
        conversation_id: str, req: ExportEncryptedRequest
    ) -> dict[str, Any]:
        """Export an encrypted conversation payload protected by passphrase."""
        from backend.storage.conversations import conversation_manager

        return await conversation_manager.export_conversation_encrypted(
            conversation_id, req.passphrase
        )

    class ForgetAllRequest(BaseModel):
        scope: Literal["memories_only", "everything"] = "memories_only"
        delete_backups: bool = True
        approval_id: str | None = None

    @app.post("/memories/forget-all")
    async def forget_all_memories(req: ForgetAllRequest | None = None) -> dict[str, Any]:
        """Emergency wipe of system data requiring T4 broker confirmation."""
        request_data = req or ForgetAllRequest()
        args = {"scope": request_data.scope, "delete_backups": request_data.delete_backups}

        if not request_data.approval_id:
            approval = confirmation_broker.create_request(
                tool_name="forget_all_memories",
                arguments=args,
                tier=PermissionTier.T4,
                human_readable_preview=f"Permanently wipe system data (scope: {request_data.scope}, purge backups: {request_data.delete_backups}). Encrypted private vault is preserved; vault deletion is not implemented.",
            )
            await audit_manager.log_audit(
                tier="T4",
                action="forget_everything",
                status="pending_confirmation",
                details=f"Approval requested [{approval.id}] for forget_all_memories",
                caller="api_endpoint",
            )
            return {
                "success": False,
                "requires_approval": True,
                "approval_id": approval.id,
                "preview": approval.human_readable_preview,
            }

        try:
            confirmation_broker.consume_approval(
                request_data.approval_id, "forget_all_memories", args
            )
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e)) from e

        res = await memory_manager.wipe_system_data(
            scope=request_data.scope,
            delete_backups=request_data.delete_backups,
        )
        await audit_manager.log_audit(
            tier="T4",
            action="forget_everything",
            status="completed",
            details=f"Permanently wiped data with scope '{request_data.scope}': {res.get('deleted_counts')}",
            caller="api_endpoint",
        )
        return {"success": True, "result": res}

    # Phase 3: Audit Trail & Database Backup
    @app.get("/audit/logs")
    async def get_audit_logs(limit: int = 100) -> list[dict[str, Any]]:
        """Retrieve persistent audit log entries."""
        return await audit_manager.get_audit_logs(limit=limit)

    @app.post("/system/backup")
    async def create_system_backup() -> dict[str, str]:
        """Create an online SQLite snapshot backup."""
        backup_path = await db.create_backup()
        return {"backup_path": str(backup_path)}

    # Phase 4: Local Voice Stack Endpoints
    @app.get("/voice/devices")
    async def get_audio_devices() -> dict[str, Any]:
        """Query host audio input and output endpoints."""
        from backend.voice.devices import audio_device_manager

        return audio_device_manager.list_devices()

    @app.get("/voice/voices")
    async def list_tts_voices() -> list[dict[str, Any]]:
        """List available local TTS voices."""
        from backend.voice.tts import tts_manager

        return tts_manager.list_voices()

    class SynthesizeRequest(BaseModel):
        text: str = Field(min_length=1, max_length=5000)
        voice: str | None = None
        rate: float = Field(default=1.0, ge=0.5, le=2.0)

    @app.post("/voice/tts/synthesize")
    async def synthesize_speech(req: SynthesizeRequest) -> Response:
        """Synthesize text into WAV audio using local TTS engine."""
        from backend.voice.tts import tts_manager

        wav_bytes = await tts_manager.active_engine.synthesize(
            text=req.text,
            voice=req.voice or tts_manager.active_voice,
            rate=req.rate,
        )
        if not wav_bytes:
            raise HTTPException(status_code=500, detail="Synthesis failed")
        return Response(content=wav_bytes, media_type="audio/wav")

    @app.post("/voice/stt/transcribe")
    async def transcribe_audio_file(
        file: UploadFile,
        language: str | None = None,
    ) -> dict[str, Any]:
        """Transcribe uploaded audio file using local faster-whisper on CPU."""
        from backend.voice.stt import stt_engine

        content = await file.read()
        return await stt_engine.transcribe_bytes(content, language=language)

    class STTConfigRequest(BaseModel):
        language: Literal["en", "hi", "auto"] | None = None
        model_size: Literal["base", "small", "tiny.en"] | None = None

    @app.get("/voice/stt/config")
    async def get_stt_config() -> dict[str, Any]:
        """Get current STT engine model size and language setting."""
        from backend.voice.stt import stt_engine

        return {
            "model_size": stt_engine.model_size,
            "default_language": stt_engine.default_language,
            "available_languages": ["en", "hi", "auto"],
            "available_models": ["base", "small", "tiny.en"],
        }

    @app.post("/voice/stt/config")
    async def update_stt_config(req: STTConfigRequest) -> dict[str, Any]:
        """Update STT engine language and/or model size."""
        from backend.voice.stt import stt_engine

        if req.language is not None:
            stt_engine.set_language(req.language)
        if req.model_size is not None:
            stt_engine.set_model_size(req.model_size)
        return {
            "status": "updated",
            "model_size": stt_engine.model_size,
            "default_language": stt_engine.default_language,
        }

    @app.get("/voice/wake-word/status")
    async def get_wake_word_status() -> dict[str, Any]:
        """Query opt-in wake word detection status."""
        from backend.voice.wake_word import wake_word_detector

        return {
            "enabled": wake_word_detector.enabled,
            "sensitivity": wake_word_detector.sensitivity,
            "is_listening": wake_word_detector.is_listening,
        }

    class WakeWordToggleRequest(BaseModel):
        enabled: bool
        sensitivity: float | None = None

    @app.post("/voice/wake-word/toggle")
    async def toggle_wake_word(req: WakeWordToggleRequest) -> dict[str, Any]:
        """Enable or disable wake word detection."""
        from backend.voice.wake_word import wake_word_detector

        if req.enabled:
            wake_word_detector.enable()
        else:
            wake_word_detector.disable()
        if req.sensitivity is not None:
            wake_word_detector.set_sensitivity(req.sensitivity)
        return {
            "enabled": wake_word_detector.enabled,
            "sensitivity": wake_word_detector.sensitivity,
            "is_listening": wake_word_detector.is_listening,
        }

    @app.post("/voice/wake-word/benchmark")
    async def benchmark_wake_word() -> dict[str, Any]:
        """Run idle CPU/RAM benchmark for wake word processing."""
        from backend.voice.wake_word import wake_word_detector

        return await wake_word_detector.benchmark_idle_cpu(test_duration_sec=2.0)

    # Phase 5: Tool Framework & Safe Execution Endpoints
    class ExecuteToolRequest(BaseModel):
        tool_name: str
        arguments: dict[str, Any] = Field(default_factory=dict)
        dry_run: bool = False
        confirmed: bool = False
        approval_id: str | None = None
        turn_id: str | None = None

    @app.get("/tools/list")
    async def list_tools() -> list[dict[str, Any]]:
        """List registered tool schemas for LLM function calling."""
        from backend.tools.registry import tool_registry

        return tool_registry.get_tools_schema()

    @app.get("/tools/capabilities")
    async def get_tool_capabilities() -> list[dict[str, Any]]:
        """Return capabilities table answering 'What can you do?'."""
        from backend.tools.registry import tool_registry

        return tool_registry.get_capabilities()

    @app.post("/tools/execute")
    async def execute_tool_endpoint(req: ExecuteToolRequest) -> dict[str, Any]:
        """Execute a tool with schema validation and permission enforcement."""
        from backend.security.permissions import AutonomyLevel
        from backend.storage.settings_store import settings_store
        from backend.tools.executor import tool_executor

        stored_autonomy = await settings_store.get("autonomy_level", "Balanced")
        try:
            autonomy_enum = AutonomyLevel(stored_autonomy or "Balanced")
        except Exception:
            autonomy_enum = AutonomyLevel.BALANCED

        stored_kill = await settings_store.get("kill_switch_active", "false")
        kill_active = stored_kill == "true"

        result = await tool_executor.execute_tool(
            tool_name=req.tool_name,
            arguments=req.arguments,
            autonomy_level=autonomy_enum,
            is_kill_switch_active=kill_active or get_settings().security.kill_switch_active,
            dry_run=req.dry_run,
            confirmed=req.confirmed,
            approval_id=req.approval_id,
            turn_id=req.turn_id,
            caller="api_endpoint",
        )
        if result.requires_confirmation and result.approval_id:
            await ws_manager.broadcast(
                {
                    "type": "approval_requested",
                    "approval": {
                        "id": result.approval_id,
                        "tool_name": result.tool_name,
                        "tier": result.tier.value,
                        "preview": result.preview,
                        "human_readable_preview": result.output,
                    },
                }
            )
        return result.model_dump()

    # Phase 6: Files, Knowledge Base, and Snapshot REST Endpoints
    # Phase 5 & 9.5: Security Allowlist Management Endpoints
    class AddAllowlistAppRequest(BaseModel):
        name: str
        executables: list[str]

    class AddAllowlistFolderRequest(BaseModel):
        folder_path: str

    class AddAllowlistDomainRequest(BaseModel):
        domain: str

    @app.get("/allowlist")
    async def get_allowlist_endpoint() -> dict[str, Any]:
        """Retrieve full approved application, folder, and domain allowlists."""
        from backend.tools.allowlist import allowlist_manager

        return allowlist_manager.get_allowlist()

    @app.post("/allowlist/app")
    async def add_allowlist_app_endpoint(req: AddAllowlistAppRequest) -> dict[str, Any]:
        """Add executable application to security allowlist with audit logging."""
        from backend.tools.allowlist import allowlist_manager

        try:
            allowlist_manager.add_app(req.name, req.executables)
            await audit_manager.log_audit(
                tier=PermissionTier.T2.value,
                action="allowlist_add_app",
                status="completed",
                details=f"Added application '{req.name}' with binaries {req.executables}",
                caller="api_endpoint",
            )
            return {"status": "added", "name": req.name}
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @app.delete("/allowlist/app/{name}")
    async def remove_allowlist_app_endpoint(name: str) -> dict[str, Any]:
        """Remove application from security allowlist with audit logging."""
        from backend.tools.allowlist import allowlist_manager

        allowlist_manager.remove_app(name)
        await audit_manager.log_audit(
            tier=PermissionTier.T2.value,
            action="allowlist_remove_app",
            status="completed",
            details=f"Removed application '{name}' from allowlist",
            caller="api_endpoint",
        )
        return {"status": "removed", "name": name}

    @app.post("/allowlist/folder")
    async def add_allowlist_folder_endpoint(req: AddAllowlistFolderRequest) -> dict[str, Any]:
        """Add canonical folder root to security allowlist."""
        from backend.tools.allowlist import allowlist_manager

        try:
            resolved = allowlist_manager.add_folder(req.folder_path)
            await audit_manager.log_audit(
                tier=PermissionTier.T2.value,
                action="allowlist_add_folder",
                status="completed",
                details=f"Added folder '{resolved}' to allowlist",
                caller="api_endpoint",
            )
            return {"status": "added", "folder": str(resolved)}
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @app.delete("/allowlist/folder")
    async def remove_allowlist_folder_endpoint(req: AddAllowlistFolderRequest) -> dict[str, Any]:
        """Remove folder root from security allowlist."""
        from backend.tools.allowlist import allowlist_manager

        allowlist_manager.remove_folder(req.folder_path)
        await audit_manager.log_audit(
            tier=PermissionTier.T2.value,
            action="allowlist_remove_folder",
            status="completed",
            details=f"Removed folder '{req.folder_path}' from allowlist",
            caller="api_endpoint",
        )
        return {"status": "removed", "folder": req.folder_path}

    @app.post("/allowlist/domain")
    async def add_allowlist_domain_endpoint(req: AddAllowlistDomainRequest) -> dict[str, Any]:
        """Add domain to web research allowlist."""
        from backend.tools.allowlist import allowlist_manager

        try:
            allowlist_manager.add_domain(req.domain)
            await audit_manager.log_audit(
                tier=PermissionTier.T2.value,
                action="allowlist_add_domain",
                status="completed",
                details=f"Added domain '{req.domain}' to allowlist",
                caller="api_endpoint",
            )
            return {"status": "added", "domain": req.domain}
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @app.delete("/allowlist/domain")
    async def remove_allowlist_domain_endpoint(req: AddAllowlistDomainRequest) -> dict[str, Any]:
        """Remove domain from web research allowlist."""
        from backend.tools.allowlist import allowlist_manager

        allowlist_manager.remove_domain(req.domain)
        await audit_manager.log_audit(
            tier=PermissionTier.T2.value,
            action="allowlist_remove_domain",
            status="completed",
            details=f"Removed domain '{req.domain}' from allowlist",
            caller="api_endpoint",
        )
        return {"status": "removed", "domain": req.domain}

    class IndexFolderRequest(BaseModel):
        folder_path: str

    class KnowledgeSearchRequest(BaseModel):
        query: str
        limit: int = Field(default=5, ge=1, le=20)

    class RestoreSnapshotRequest(BaseModel):
        snapshot_id: str
        approval_id: str | None = None

    @app.post("/knowledge/index")
    async def index_knowledge_folder(req: IndexFolderRequest) -> dict[str, Any]:
        """Index an allowlisted folder into SQLite FTS5 for knowledge search."""
        from backend.knowledge.indexer import knowledge_indexer

        try:
            return await knowledge_indexer.index_folder(req.folder_path)
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @app.get("/knowledge/status")
    async def get_knowledge_status() -> dict[str, Any]:
        """Get knowledge indexer telemetry and chunk counts."""
        from backend.knowledge.indexer import knowledge_indexer

        return await knowledge_indexer.get_status()

    @app.post("/knowledge/pause")
    async def pause_knowledge_indexing() -> dict[str, str]:
        """Pause ongoing knowledge indexing."""
        from backend.knowledge.indexer import knowledge_indexer

        knowledge_indexer.pause()
        return {"status": "paused"}

    @app.post("/knowledge/resume")
    async def resume_knowledge_indexing() -> dict[str, str]:
        """Resume paused knowledge indexing."""
        from backend.knowledge.indexer import knowledge_indexer

        knowledge_indexer.resume()
        return {"status": "resumed"}

    @app.post("/knowledge/search")
    async def search_knowledge_endpoint(
        req: KnowledgeSearchRequest,
    ) -> list[dict[str, Any]]:
        """Semantic/FTS5 search across indexed local documents."""
        from backend.knowledge.indexer import SearchKnowledgeTool

        tool = SearchKnowledgeTool()
        return await tool.execute(query=req.query, limit=req.limit)

    @app.get("/snapshots/list")
    async def list_snapshots_endpoint(limit: int = 50) -> list[dict[str, Any]]:
        """List historical pre-operation file snapshots."""
        from backend.tools.snapshots import snapshot_manager

        return await snapshot_manager.list_snapshots(limit=limit)

    @app.post("/snapshots/restore")
    async def restore_snapshot_endpoint(req: RestoreSnapshotRequest) -> dict[str, Any]:
        """Restore a pre-operation file snapshot back to its original location."""
        from backend.tools.executor import tool_executor

        result = await tool_executor.execute_tool(
            "restore_file_snapshot", {"snapshot_id": req.snapshot_id},
            approval_id=req.approval_id, caller="snapshot_restore_api",
        )
        if result.requires_confirmation:
            await ws_manager.broadcast({"type": "approval_requested", "approval": {
                "id": result.approval_id, "tool_name": result.tool_name,
                "tier": result.tier.value, "preview": result.preview,
            }})
        return result.model_dump(mode="json")

    # Phase 7: Web Research, Citations, and Monitors Endpoints
    class WebSearchRequest(BaseModel):
        query: str
        max_results: int = Field(default=5, ge=1, le=10)

    class FetchPageRequest(BaseModel):
        url: str
        max_chars: int = Field(default=5000, ge=100, le=20000)

    class SummarizePageRequest(BaseModel):
        url: str

    class DeepResearchRequest(BaseModel):
        topic: str
        max_pages: int = Field(default=3, ge=1, le=6)
        save_to_folder: str | None = None

    class YouTubeRequest(BaseModel):
        video_url: str

    class AddMonitorRequest(BaseModel):
        url: str
        title: str = ""
        interval_minutes: int = Field(default=60, ge=5)

    class CheckMonitorRequest(BaseModel):
        monitor_id: str | None = None

    @app.post("/research/search")
    async def web_search_endpoint(req: WebSearchRequest) -> dict[str, Any]:
        """Search the public web with numbered citations."""
        from backend.research.pipeline import research_pipeline

        return await research_pipeline.quick_answer(req.query, max_results=req.max_results)

    @app.post("/research/fetch")
    async def fetch_web_page_endpoint(req: FetchPageRequest) -> dict[str, Any]:
        """Safely fetch and extract clean text from a public web page."""
        from backend.research.fetcher import web_fetcher

        try:
            return await web_fetcher.fetch_page(req.url, max_chars=req.max_chars)
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @app.post("/research/summarize")
    async def summarize_page_endpoint(req: SummarizePageRequest) -> dict[str, Any]:
        """Extract and summarize public web page."""
        from backend.research.pipeline import research_pipeline

        return await research_pipeline.summarize_page(req.url)

    @app.post("/research/deep")
    async def deep_research_endpoint(req: DeepResearchRequest) -> dict[str, Any]:
        """Execute multi-step iterative web research and generate a report."""
        from backend.research.pipeline import research_pipeline

        try:
            return await research_pipeline.deep_research(
                topic=req.topic,
                max_pages=req.max_pages,
                save_to_folder=req.save_to_folder,
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @app.post("/research/youtube")
    async def youtube_transcript_endpoint(req: YouTubeRequest) -> dict[str, Any]:
        """Summarize public YouTube video transcripts."""
        from backend.research.pipeline import research_pipeline

        return await research_pipeline.summarize_youtube_transcript(req.video_url)

    @app.get("/monitors/list")
    async def list_monitors_endpoint() -> list[dict[str, Any]]:
        """List active 'watch this page for changes' monitors."""
        from backend.research.monitors import page_monitor_manager

        return await page_monitor_manager.list_monitors()

    @app.post("/monitors/create")
    async def create_monitor_endpoint(req: AddMonitorRequest) -> dict[str, Any]:
        """Create a new page change monitor."""
        from backend.research.monitors import page_monitor_manager

        try:
            return await page_monitor_manager.add_monitor(
                url=req.url,
                title=req.title,
                interval_minutes=req.interval_minutes,
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e)) from e

    @app.post("/monitors/check")
    async def check_monitors_endpoint(req: CheckMonitorRequest) -> dict[str, Any]:
        """Check a specific monitor or all monitors for page changes."""
        from backend.research.monitors import page_monitor_manager

        if req.monitor_id:
            return await page_monitor_manager.check_monitor(req.monitor_id)
        results = await page_monitor_manager.check_all_monitors()
        return {"checked_count": len(results), "results": results}

    # Phase 8: Agent Planner and Multi-Step Execution REST Endpoints
    class AgentPlanRequest(BaseModel):
        goal: str = Field(..., min_length=2)
        agent_type: str = "auto"
        max_steps: int = Field(default=10, ge=1, le=20)

    class AgentExecuteRequest(BaseModel):
        goal: str | None = None
        plan: dict[str, Any] | None = None
        agent_type: str = "auto"
        max_runtime_seconds: int = Field(default=120, ge=10, le=600)

    class RetryStepRequest(BaseModel):
        step_index: int = Field(..., ge=1)

    @app.post("/agent/plan")
    async def create_agent_plan_endpoint(req: AgentPlanRequest) -> dict[str, Any]:
        """Decompose a natural language goal into a validated, small, verifiable step sequence."""
        from backend.agent.planner import goal_planner

        plan = await goal_planner.plan(
            goal=req.goal,
            agent_type=req.agent_type,
            max_steps=req.max_steps,
        )
        return plan.to_dict()

    @app.post("/agent/execute")
    async def execute_agent_plan_endpoint(req: AgentExecuteRequest) -> dict[str, Any]:
        """Execute a plan or generate and execute a plan from a goal."""
        from backend.agent.loop import loop_controller
        from backend.agent.planner import Plan, goal_planner

        if req.plan:
            plan = Plan.from_dict(req.plan)
        elif req.goal:
            plan = await goal_planner.plan(goal=req.goal, agent_type=req.agent_type)
        else:
            raise HTTPException(status_code=400, detail="Must provide either 'goal' or 'plan'.")

        execution = await loop_controller.create_execution(plan)
        executed = await loop_controller.run_execution(
            execution_id=execution.id,
            max_runtime_seconds=req.max_runtime_seconds,
        )
        return executed.to_dict()

    @app.get("/agent/executions")
    async def list_agent_executions_endpoint(limit: int = 20) -> list[dict[str, Any]]:
        """List active and past agent executions."""
        from backend.agent.loop import loop_controller

        return await loop_controller.list_executions(limit=limit)

    @app.get("/agent/executions/{execution_id}")
    async def get_agent_execution_endpoint(execution_id: str) -> dict[str, Any]:
        """Retrieve execution details, state, and step verification logs."""
        from backend.agent.loop import loop_controller

        execution = await loop_controller.get_execution(execution_id)
        if not execution:
            raise HTTPException(status_code=404, detail=f"Execution '{execution_id}' not found.")
        return execution.to_dict()

    @app.post("/agent/executions/{execution_id}/pause")
    async def pause_agent_execution_endpoint(execution_id: str) -> dict[str, Any]:
        """Pause an in-flight execution after its current step completes."""
        from backend.agent.loop import loop_controller

        success = await loop_controller.pause_execution(execution_id)
        if not success:
            raise HTTPException(status_code=404, detail="Execution not found.")
        return {"status": "paused", "execution_id": execution_id}

    @app.post("/agent/executions/{execution_id}/resume")
    async def resume_agent_execution_endpoint(execution_id: str) -> dict[str, Any]:
        """Resume a paused agent execution to completion."""
        from backend.agent.loop import loop_controller

        res = await loop_controller.resume_execution(execution_id)
        return res.to_dict()

    @app.post("/agent/executions/{execution_id}/cancel")
    async def cancel_agent_execution_endpoint(execution_id: str) -> dict[str, Any]:
        """Cancel an execution and halt further step execution."""
        from backend.agent.loop import loop_controller

        success = await loop_controller.cancel_execution(execution_id)
        if not success:
            raise HTTPException(status_code=404, detail="Execution not found.")
        return {"status": "cancelled", "execution_id": execution_id}

    @app.post("/agent/executions/{execution_id}/retry")
    async def retry_agent_step_endpoint(execution_id: str, req: RetryStepRequest) -> dict[str, Any]:
        """Retry a failed step and continue execution."""
        from backend.agent.loop import loop_controller

        try:
            step = await loop_controller.retry_step(execution_id, req.step_index)
            return step.to_dict()
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err

    @app.get("/agent/subagents")
    async def list_agent_subagents_endpoint() -> list[dict[str, Any]]:
        """List specialist sub-agents, their roles, and allowed tool boundaries."""
        from backend.agent.subagents import list_subagents

        return [a.to_dict() for a in list_subagents()]

    @app.post("/agent/scenarios/run")
    async def run_eval_scenarios_endpoint() -> dict[str, Any]:
        """Execute the automated agent evaluation harness and score reliability."""
        import tempfile
        from pathlib import Path

        from backend.agent.eval_harness import eval_harness

        with tempfile.TemporaryDirectory() as tmp_dir:
            return await eval_harness.run_all_scenarios(Path(tmp_dir))

    # Phase 9: Computer-Use Endpoints
    class ComputerUseScreenshotRequest(BaseModel):
        window_title: str | None = None

    class ComputerUseNavigateRequest(BaseModel):
        url: str
        approval_id: str | None = None

    class ComputerUseActionRequest(BaseModel):
        intent: str
        target: str | None = None
        action_type: str = "click"
        parameters: dict[str, Any] = Field(default_factory=dict)
        approval_id: str | None = None

    @app.get("/computer-use/status")
    async def get_computer_use_status() -> dict[str, Any]:
        """Return status of computer control overlay and drivers."""
        from backend.computer_use.direct_input import direct_input_controller
        from backend.computer_use.overlay import overlay_manager

        return {
            "overlay": overlay_manager.get_status(),
            "direct_input": direct_input_controller.get_status(),
        }

    @app.post("/computer-use/screenshot")
    async def capture_screen_endpoint(req: ComputerUseScreenshotRequest) -> dict[str, Any]:
        """Capture full screen or specific window screenshot."""
        from backend.computer_use.screen import screen_capturer

        if req.window_title:
            path, info = screen_capturer.capture_window(req.window_title)
            return {
                "success": path is not None,
                "path": str(path) if path else None,
                "window": info,
            }
        path, w, h = screen_capturer.capture_full_screen()
        return {
            "success": path is not None,
            "path": str(path) if path else None,
            "width": w,
            "height": h,
        }

    @app.get("/computer-use/windows")
    def list_desktop_windows() -> list[dict[str, Any]]:
        """List window metadata on FastAPI's worker pool, away from chat's event loop."""
        from backend.computer_use.uia import uia_controller

        return uia_controller.list_windows()

    @app.post("/computer-use/browser/navigate")
    async def browser_navigate_endpoint(req: ComputerUseNavigateRequest) -> dict[str, Any]:
        """Navigate isolated Playwright browser to an allowlisted URL with T2 gating."""
        from backend.computer_use.browser import browser_controller

        args = {"url": req.url}
        if not req.approval_id:
            approval = confirmation_broker.create_request(
                tool_name="browser_navigate",
                arguments=args,
                tier=PermissionTier.T2,
                human_readable_preview=f"Navigate browser to URL: {req.url}",
            )
            return {
                "success": False,
                "requires_approval": True,
                "approval_id": approval.id,
                "preview": approval.human_readable_preview,
            }

        try:
            confirmation_broker.consume_approval(req.approval_id, "browser_navigate", args)
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e)) from e

        return await browser_controller.navigate(req.url)

    @app.post("/computer-use/execute")
    async def execute_computer_action_endpoint(req: ComputerUseActionRequest) -> dict[str, Any]:
        """Execute action through strategy router with before/after audit screenshots and T2 gating."""
        from backend.computer_use.strategy import computer_use_strategy
        from backend.security.banner import banner_controller

        args = {
            "intent": req.intent,
            "target": req.target,
            "action_type": req.action_type,
            "parameters": req.parameters,
        }
        if not req.approval_id:
            approval = confirmation_broker.create_request(
                tool_name=f"computer_use_{req.action_type}",
                arguments=args,
                tier=PermissionTier.T2,
                human_readable_preview=f"Perform {req.action_type} on '{req.target}' ({req.intent})",
            )
            return {
                "success": False,
                "requires_approval": True,
                "approval_id": approval.id,
                "preview": approval.human_readable_preview,
            }

        try:
            confirmation_broker.consume_approval(
                req.approval_id, f"computer_use_{req.action_type}", args
            )
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e)) from e

        banner_controller.show()
        try:
            return await computer_use_strategy.execute_action(
                intent=req.intent,
                target=req.target,
                action_type=req.action_type,
                parameters=req.parameters,
            )
        finally:
            banner_controller.hide()

    @app.post("/computer-use/emergency-stop")
    async def computer_use_emergency_stop() -> dict[str, Any]:
        """Trigger immediate emergency stop of all computer-use automations."""
        from backend.api.websocket import stop_command_tasks
        from backend.computer_use.overlay import overlay_manager

        await overlay_manager.emergency_stop("Triggered via REST API")
        await operator_engine.stop_all()
        await stop_command_tasks()
        return {"success": True, "status": "emergency_stop_engaged"}

    @app.post("/computer-use/scenarios/run")
    async def run_computer_use_scenarios() -> dict[str, Any]:
        """Run computer-use benchmark evaluation harness."""
        from backend.computer_use.eval_harness import computer_use_eval_harness

        return await computer_use_eval_harness.run_all_scenarios()

    # =========================================================================
    # Phase 10: Autonomous Scheduler, Briefing, Student Life & Proactive Routes
    # =========================================================================

    from backend.briefing.engine import briefing_engine
    from backend.scheduler.engine import scheduler_engine
    from backend.scheduler.models import CreateJobRequest, SnoozeRequest
    from backend.scheduler.proactive import proactive_engine
    from backend.student.manager import student_manager

    # 1. Scheduler Jobs & Reminders
    @app.get("/scheduler/jobs")
    async def list_scheduler_jobs(
        job_type: str | None = None,
        state: str | None = None,
    ) -> list[dict[str, Any]]:
        """List scheduled jobs and recurring routines."""
        jobs = await scheduler_engine.list_jobs(job_type=job_type, state=state)
        return [j.model_dump() for j in jobs]

    @app.post("/scheduler/jobs")
    async def create_scheduler_job(req: CreateJobRequest) -> dict[str, Any]:
        """Create a new persistent scheduled reminder, timer, routine, or briefing."""
        job = await scheduler_engine.create_job(
            name=req.name,
            job_type=req.job_type,
            schedule_type=req.schedule_type,
            schedule_expr=req.schedule_expr,
            timezone=req.timezone,
            message=req.message,
            tool_name=req.tool_name,
            arguments=req.arguments,
            channels=req.channels,
            missed_policy=req.missed_policy,
            linked_workflow_id=req.linked_workflow_id,
            linked_artifact_id=req.linked_artifact_id,
            requires_follow_up=req.requires_follow_up,
        )
        return job.model_dump()

    @app.get("/scheduler/jobs/{job_id}")
    async def get_scheduler_job(job_id: str) -> dict[str, Any]:
        """Get details and recent execution logs for a scheduled job."""
        job = await scheduler_engine.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Scheduled job not found")
        logs = await scheduler_engine.get_execution_logs(job_id)
        return {
            "job": job.model_dump(),
            "logs": [lg.model_dump() for lg in logs],
        }

    @app.delete("/scheduler/jobs/{job_id}")
    async def delete_scheduler_job(job_id: str) -> dict[str, Any]:
        """Delete a scheduled job."""
        success = await scheduler_engine.delete_job(job_id)
        if not success:
            raise HTTPException(status_code=404, detail="Scheduled job not found")
        return {"success": True, "job_id": job_id}

    @app.post("/scheduler/jobs/{job_id}/snooze")
    async def snooze_scheduler_job(job_id: str, req: SnoozeRequest) -> dict[str, Any]:
        """Snooze a triggered reminder."""
        job = await scheduler_engine.snooze_job(job_id, duration_minutes=req.duration_minutes)
        if not job:
            raise HTTPException(status_code=404, detail="Scheduled job not found")
        return {"success": True, "job": job.model_dump()}

    @app.post("/scheduler/jobs/{job_id}/acknowledge")
    async def acknowledge_scheduler_job(job_id: str) -> dict[str, Any]:
        """Mark a follow-up reminder as acknowledged / done."""
        job = await scheduler_engine.acknowledge_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Scheduled job not found")
        return {"success": True, "job": job.model_dump()}

    @app.post("/scheduler/jobs/{job_id}/pause")
    async def pause_scheduler_job(job_id: str) -> dict[str, Any]:
        """Pause a recurring scheduled job."""
        job = await scheduler_engine.pause_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Scheduled job not found")
        return {"success": True, "job": job.model_dump()}

    @app.post("/scheduler/jobs/{job_id}/resume")
    async def resume_scheduler_job(job_id: str) -> dict[str, Any]:
        """Resume a paused scheduled job."""
        job = await scheduler_engine.resume_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Scheduled job not found")
        return {"success": True, "job": job.model_dump()}

    # 2. Briefing Engine Routes
    @app.get("/briefing/morning")
    async def get_morning_briefing() -> dict[str, Any]:
        """Retrieve latest morning briefing or generate new one."""
        briefing = await briefing_engine.get_latest_briefing("morning")
        if not briefing:
            briefing = await briefing_engine.generate_morning_briefing()
        return briefing

    @app.get("/briefing/evening")
    async def get_evening_briefing() -> dict[str, Any]:
        """Retrieve latest evening summary or generate new one."""
        briefing = await briefing_engine.get_latest_briefing("evening")
        if not briefing:
            briefing = await briefing_engine.generate_evening_summary()
        return briefing

    class BriefingGenerateRequest(BaseModel):
        briefing_type: Literal["morning", "evening"] = "morning"

    @app.post("/briefing/generate")
    async def trigger_briefing_generate(req: BriefingGenerateRequest) -> dict[str, Any]:
        """On-demand generate and log a morning briefing or evening summary."""
        if req.briefing_type == "morning":
            return await briefing_engine.generate_morning_briefing()
        return await briefing_engine.generate_evening_summary()

    # 3. Student Life & Calendar Routes
    class CreateAssignmentRequest(BaseModel):
        course: str = Field(min_length=1, max_length=100)
        title: str = Field(min_length=1, max_length=200)
        due_at: str
        description: str = ""
        item_type: Literal["assignment", "exam", "project", "quiz"] = "assignment"
        weight_pct: float = Field(default=0.0, ge=0.0, le=100.0)
        priority: Literal["low", "medium", "high"] = "medium"

    @app.get("/student/assignments")
    async def list_student_assignments(
        status: str | None = None,
        course: str | None = None,
    ) -> list[dict[str, Any]]:
        """List tracked student assignments and exams."""
        return await student_manager.list_assignments(status=status, course=course)

    @app.post("/student/assignments")
    async def create_student_assignment(req: CreateAssignmentRequest) -> dict[str, Any]:
        """Create a new tracked assignment or exam."""
        return await student_manager.create_assignment(
            course=req.course,
            title=req.title,
            due_at=req.due_at,
            description=req.description,
            item_type=req.item_type,
            weight_pct=req.weight_pct,
            priority=req.priority,
        )

    class UpdateAssignmentRequest(BaseModel):
        status: str | None = None
        grade: str | None = None
        priority: str | None = None
        due_at: str | None = None

    @app.patch("/student/assignments/{asgn_id}")
    async def update_student_assignment(
        asgn_id: str, req: UpdateAssignmentRequest
    ) -> dict[str, Any]:
        """Update status, grade, or deadline of an assignment."""
        updated = await student_manager.update_assignment(
            asgn_id,
            status=req.status,
            grade=req.grade,
            priority=req.priority,
            due_at=req.due_at,
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Assignment not found")
        return updated

    @app.delete("/student/assignments/{asgn_id}")
    async def delete_student_assignment(asgn_id: str) -> dict[str, Any]:
        """Delete an assignment."""
        deleted = await student_manager.delete_assignment(asgn_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Assignment not found")
        return {"success": True, "id": asgn_id}

    @app.get("/student/due-this-week")
    async def get_assignments_due_this_week() -> list[dict[str, Any]]:
        """List all assignments and exams due within the next 7 days."""
        return await student_manager.get_due_this_week()

    # Pomodoro & Study Focus Timer
    class StartStudyRequest(BaseModel):
        course: str = "General"
        topic: str = ""
        target_minutes: int = Field(default=25, ge=1, le=180)
        mode: Literal["pomodoro", "stopwatch", "countdown"] = "pomodoro"

    @app.post("/student/study/start")
    async def start_study_session(req: StartStudyRequest) -> dict[str, Any]:
        """Start a new Pomodoro/study focus session."""
        return await student_manager.start_study_session(
            course=req.course,
            topic=req.topic,
            target_minutes=req.target_minutes,
            mode=req.mode,
        )

    class StopStudyRequest(BaseModel):
        session_id: str
        completed: bool = True
        actual_seconds: int | None = None

    @app.post("/student/study/stop")
    async def stop_study_session(req: StopStudyRequest) -> dict[str, Any]:
        """Stop and record a study focus session."""
        res = await student_manager.stop_study_session(
            session_id=req.session_id,
            completed=req.completed,
            actual_seconds=req.actual_seconds,
        )
        if not res:
            raise HTTPException(status_code=404, detail="Study session not found")
        return res

    @app.get("/student/study/today")
    async def get_today_study_duration() -> dict[str, Any]:
        """Fetch total focus seconds logged today."""
        secs = await student_manager.get_today_study_seconds()
        return {"total_seconds": secs, "total_minutes": round(secs / 60, 1)}

    # ICS Calendar Import / Export
    @app.get("/student/calendar/export.ics")
    async def export_calendar_ics() -> Response:
        """Export academic assignments, exams, and routines as an RFC 5545 iCalendar file."""
        ics_text = await student_manager.export_schedule_ics()
        return Response(
            content=ics_text,
            media_type="text/calendar",
            headers={"Content-Disposition": "attachment; filename=jarvis_schedule.ics"},
        )

    class ImportIcsRequest(BaseModel):
        ics_content: str

    @app.post("/student/calendar/import.ics")
    async def import_calendar_ics(req: ImportIcsRequest) -> dict[str, Any]:
        """Import an RFC 5545 iCalendar string into tracked deadlines."""
        return await student_manager.import_schedule_ics(req.ics_content)

    # 4. Proactive Suggestions
    @app.get("/scheduler/proactive/suggestions")
    async def get_proactive_suggestions() -> list[dict[str, Any]]:
        """List current proactive suggestions across tasks, deadlines, and system state."""
        return await proactive_engine.generate_suggestions()

    @app.post("/scheduler/proactive/sweep")
    async def trigger_proactive_sweep() -> dict[str, Any]:
        """Trigger an immediate proactive state scan and deliver insights to the HUD."""
        notified = await proactive_engine.run_proactive_sweep_and_notify()
        return {"success": True, "notifications_delivered": notified}

    # ==========================================
    # 5. Desktop Operator Endpoints (Phase 10B)
    # ==========================================
    @app.get("/operator/contacts")
    async def list_operator_contacts() -> list[dict[str, Any]]:
        """List allowlisted contacts for WhatsApp and external communications."""
        contacts = await contact_manager.list_contacts()
        return [c.model_dump() for c in contacts]

    @app.post("/operator/contacts")
    async def add_operator_contact(req: OperatorContactCreate) -> dict[str, Any]:
        """Add or update an allowlisted contact."""
        c = await contact_manager.add_contact(
            name=req.name,
            phone_e164=req.phone_e164,
            aliases=req.aliases,
            notes=req.notes,
        )
        return c.model_dump()

    @app.delete("/operator/contacts/{contact_id}")
    async def delete_operator_contact(contact_id: str) -> dict[str, Any]:
        """Remove a contact from the allowlist."""
        deleted = await contact_manager.delete_contact(contact_id)
        return {"success": deleted}

    @app.get("/operator/grants")
    async def list_trust_grants() -> list[dict[str, Any]]:
        """List active Turbo+ time-limited scoped trust grants."""
        grants = await trust_grant_manager.list_active_grants()
        return [g.model_dump() for g in grants]

    @app.post("/operator/grants")
    async def create_trust_grant(req: TrustGrantCreate) -> dict[str, Any]:
        """Create a new Turbo+ scoped trust grant (max 8 hours)."""
        g = await trust_grant_manager.create_grant(
            scope_type=req.scope_type,
            scope_target=req.scope_target,
            duration_hours=req.duration_hours,
            max_tier=req.max_tier,
        )
        return g.model_dump()

    @app.post("/operator/grants/{grant_id}/revoke")
    async def revoke_trust_grant(grant_id: str) -> dict[str, Any]:
        """Revoke an active trust grant immediately."""
        revoked = await trust_grant_manager.revoke_grant(grant_id)
        return {"success": revoked}

    @app.get("/operator/artifacts")
    async def list_operator_artifacts(
        status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        """List files and resources created by JARVIS in the artifact registry."""
        arts = await artifact_registry.list_artifacts(status=status, limit=limit)
        return [a.model_dump() for a in arts]

    @app.get("/operator/workflows")
    async def list_operator_workflows(limit: int = 30) -> list[dict[str, Any]]:
        """List recent desktop operator workflow execution states."""
        runs = await workflow_run_store.list_runs(limit=limit)
        return [r.model_dump() for r in runs]

    @app.get("/operator/apps")
    async def list_operator_apps(query: str = "", refresh: bool = False) -> dict[str, Any]:
        """Read the application inventory. Discovery never changes launch permissions."""
        from backend.tools.application_index import application_index

        if refresh:
            await asyncio.to_thread(application_index.refresh)
        entries = await asyncio.to_thread(application_index.search, query)
        return {"applications": entries, "refreshed_at": application_index.refreshed_at,
                "errors": application_index.errors}

    @app.post("/operator/command")
    async def execute_operator_command(req: OperatorCommandRequest) -> dict[str, Any]:
        """Execute or preview a natural-language desktop operator command."""
        return await operator_engine.handle_user_command(req.prompt, req.task_id)

    @app.post("/operator/follow-up/done")
    async def signal_follow_up_done(req: OperatorFollowUpDoneRequest) -> dict[str, Any]:
        """Signal that user is done reviewing linked file; triggers T4 delete confirmation."""
        return await operator_engine.handle_user_done_and_request_delete(req.run_id)

    @app.get("/operator/whatsapp/limits")
    async def get_whatsapp_limits() -> dict[str, Any]:
        """Get current hourly and daily WhatsApp message send counters."""
        info = await whatsapp_tracker.get_rate_limit_info()
        return info.model_dump()

    return app


app = create_app()
