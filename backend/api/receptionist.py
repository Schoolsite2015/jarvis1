"""Authenticated owner controls and single-use scoped PCM caller sessions."""

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from backend.companion import companion_service
from backend.core.config import get_settings
from backend.receptionist.brief import CallBrief, parse_call_brief_text
from backend.receptionist.engine import call_lab
from backend.receptionist.secrets import receptionist_secrets
from backend.receptionist.speech import LocalSynthesis
from backend.receptionist.storage import (
    DEFAULT_API_VERSION,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_VOICE_NAME,
    reception_store,
)
from backend.security.auth import get_host_allowlist_pattern, get_origin_allowlist_pattern
from backend.security.confirmation import compute_args_hash, confirmation_broker
from backend.security.permissions import AutonomyLevel, PermissionTier
from backend.storage.audit import audit_manager
from backend.tools.executor import tool_executor

router = APIRouter(tags=["receptionist"])

SUGGESTED_GEMINI_LIVE_MODELS = [
    "gemini-3.8-live",
    "gemini-3.1-flash-live-preview",
    "gemini-2.5-flash-native-audio-preview-12-2025",
]


async def _provider_settings_payload() -> dict[str, Any]:
    cfg = await reception_store.get_provider_config()
    key_status = receptionist_secrets.status("gemini_live")
    return {
        **cfg,
        "api_key_configured": bool(key_status["configured"]),
        "api_key_hint": key_status["masked_hint"],
        "secret_storage": key_status["storage"],
        "suggested_models": SUGGESTED_GEMINI_LIVE_MODELS,
        "available_providers": [
            {
                "id": "gemini_live",
                "label": "Gemini Live API (Cloud native audio — Hindi/English/Hinglish)",
                "is_cloud": True,
            },
            {
                "id": "local_offline",
                "label": "Offline fallback (Local CPU: Whisper + Ollama)",
                "is_cloud": False,
            },
        ],
    }


async def snapshot() -> dict[str, Any]:
    provider_cfg = await _provider_settings_payload()
    brief = await reception_store.get_brief()
    active_provider = provider_cfg["provider"]
    key_ready = provider_cfg["api_key_configured"]
    return {
        "availability": await reception_store.availability(),
        "brief": brief.model_dump(),
        "provider_config": provider_cfg,
        "summaries": await reception_store.summaries(),
        "active_calls": [
            session.snapshot() for session in call_lab.sessions.values() if not session.ended
        ],
        "providers": {
            "active_provider": active_provider,
            "active_model": provider_cfg["model"],
            "transport": "controlled local WebSocket PCM voice only",
            "public_incoming": "unavailable: no approved telephony provider (Twilio/Exotel later)",
            "cloud_voice": (
                f"Gemini Live API ({provider_cfg['model']}) ready"
                if key_ready
                else "Gemini Live API selected; enter API key in Settings -> Voice & Speech"
            ),
            "offline_fallback": "Local CPU fallback (Whisper base + Ollama + Windows SAPI/Piper)",
            "recognition": "Gemini Live native audio + local Whisper base fallback",
            "english_voice": "Gemini Live native audio / Windows SAPI fallback",
            "hindi_voice": (
                "Gemini Live native Hindi/Hinglish + Piper offline fallback"
                if LocalSynthesis.hindi_available()
                else "Gemini Live native Hindi/Hinglish (Piper offline voice unavailable)"
            ),
            "sim_audio": "unavailable to this ordinary third-party app",
            "transfer": "unavailable",
            "remote_when_pc_off": "unavailable",
        },
    }


@router.get("/receptionist/status")
async def status() -> dict[str, Any]:
    return await snapshot()


@router.get("/receptionist/settings")
async def get_receptionist_settings(response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    return await _provider_settings_payload()


class ProviderSettingsRequest(BaseModel):
    provider: str = Field(default="gemini_live", pattern="^(gemini_live|local_offline)$")
    model: str = Field(default=DEFAULT_GEMINI_MODEL, min_length=1, max_length=128)
    voice_name: str = Field(default=DEFAULT_VOICE_NAME, max_length=64)
    api_version: str = Field(default=DEFAULT_API_VERSION, max_length=24)
    api_key: str | None = Field(default=None, max_length=512)
    clear_api_key: bool = False


@router.post("/receptionist/settings")
async def update_receptionist_settings(
    req: ProviderSettingsRequest, response: Response
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    try:
        if req.clear_api_key:
            receptionist_secrets.clear_api_key("gemini_live")
        elif req.api_key is not None and req.api_key.strip():
            receptionist_secrets.set_api_key(req.api_key, "gemini_live")
        await reception_store.set_provider_config(
            provider=req.provider,
            model=req.model,
            voice_name=req.voice_name,
            api_version=req.api_version,
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error

    await audit_manager.log_audit(
        "T1",
        "receptionist_provider_settings",
        "updated",
        details=f"provider={req.provider} model={req.model} key_updated={bool(req.api_key and req.api_key.strip())} key_cleared={req.clear_api_key}",
        caller="settings_owner",
    )
    return await _provider_settings_payload()


@router.get("/receptionist/brief")
async def get_call_brief() -> dict[str, Any]:
    brief = await reception_store.get_brief()
    return brief.model_dump()


class CallBriefRequest(BaseModel):
    availability_status: str = Field(default="busy", max_length=24)
    until_when: str = Field(default="", max_length=120)
    until_at: float | None = None
    what_to_say: str = Field(default="", max_length=400)
    collect_fields: list[str] = Field(
        default_factory=lambda: ["name", "reason", "callback_number"]
    )
    urgent_rule: str = Field(default="", max_length=300)
    never_share: str = Field(default="", max_length=400)
    source: str = Field(default="text", pattern="^(text|voice)$")


@router.post("/receptionist/brief")
async def set_call_brief(req: CallBriefRequest) -> dict[str, Any]:
    brief = CallBrief(
        availability_status=req.availability_status,
        until_when=req.until_when,
        until_at=req.until_at,
        what_to_say=req.what_to_say,
        collect_fields=req.collect_fields,
        urgent_rule=req.urgent_rule,
        never_share=req.never_share,
        source="voice" if req.source == "voice" else "text",
    )
    saved = await reception_store.set_brief(brief)
    await audit_manager.log_audit(
        "T1",
        "receptionist_call_brief",
        "updated",
        details=f"status={saved.availability_status} source={saved.source}",
        caller="call_center_owner",
    )
    return saved.model_dump()


class ParseCallBriefRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1200)
    source: str = Field(default="text", pattern="^(text|voice)$")
    save: bool = True


@router.post("/receptionist/brief/parse")
async def parse_call_brief(req: ParseCallBriefRequest) -> dict[str, Any]:
    try:
        parsed = parse_call_brief_text(
            req.text, source="voice" if req.source == "voice" else "text"
        )
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    if req.save:
        parsed = await reception_store.set_brief(parsed)
        await audit_manager.log_audit(
            "T1",
            "receptionist_call_brief",
            "updated",
            details=f"status={parsed.availability_status} source={parsed.source}",
            caller="call_center_owner",
        )
    return parsed.model_dump()


class AvailabilityRequest(BaseModel):
    state: str = Field(min_length=1, max_length=20)
    until_at: float | None = None
    note: str = Field(default="", max_length=160)
    approval_id: str | None = None
    confirmed: bool = False


async def availability_action(req: AvailabilityRequest, caller: str) -> dict[str, Any]:
    arguments = {"state": req.state, "until_at": req.until_at, "note": req.note}
    if caller.startswith("device:") and req.approval_id:
        approval = confirmation_broker.get_approval(req.approval_id)
        if (
            not approval
            or approval.tool_name != "set_receptionist_availability"
            or approval.trace_id != caller
            or approval.args_hash != compute_args_hash(arguments)
        ):
            raise HTTPException(403, "Availability approval does not belong to this device/action")
        if not req.confirmed:
            raise HTTPException(403, "Explicit phone confirmation is required")
        try:
            confirmation_broker.resolve_decision(
                approval.id, "approve", "Confirmed in scoped phone UI"
            )
        except ValueError as error:
            raise HTTPException(403, str(error)) from error
    try:
        result = await tool_executor.execute_tool(
            "set_receptionist_availability",
            arguments,
            approval_id=req.approval_id,
            autonomy_level=AutonomyLevel(get_settings().security.autonomy_level),
            is_kill_switch_active=get_settings().security.kill_switch_active,
            turn_id=caller,
            caller=caller,
        )
        return result.model_dump(mode="json")
    except (ValueError, PermissionError) as error:
        raise HTTPException(400, str(error)) from error


@router.post("/receptionist/availability")
async def availability(req: AvailabilityRequest) -> dict[str, Any]:
    return await availability_action(req, "call_center_owner")


class StartRequest(BaseModel):
    consent: bool
    language: str = Field(default="en", pattern="^(en|hi|hinglish|auto)$")
    provider: str | None = Field(default=None, pattern="^(gemini_live|local_offline)$")
    model: str | None = Field(default=None, max_length=128)


@router.post("/receptionist/lab")
async def start_lab(req: StartRequest) -> dict[str, Any]:
    try:
        result = await call_lab.create(
            req.language,
            req.consent,
            provider=req.provider,
            model=req.model,
        )
    except (ValueError, RuntimeError) as error:
        raise HTTPException(409, str(error)) from error
    await audit_manager.log_audit(
        "T0",
        "controlled_voice_call",
        "started",
        details=f"{result['id']} provider={result.get('provider')} model={result.get('model')}",
        caller="call_center_owner",
    )
    return result


@router.post("/receptionist/stop")
async def stop() -> dict[str, str]:
    await call_lab.stop_all()
    return {"status": "stopped", "scope": "controlled_local_sessions"}


class GrantRequest(BaseModel):
    device_id: str = Field(min_length=1, max_length=64)
    approval_id: str | None = None


@router.post("/receptionist/devices/grant")
async def grant_device(req: GrantRequest) -> dict[str, Any]:
    devices = [
        device
        for device in await companion_service.devices()
        if device["id"] == req.device_id and not device["revoked_at"]
    ]
    if not devices:
        raise HTTPException(404, "Active paired device not found")
    if get_settings().security.kill_switch_active:
        raise HTTPException(423, "Emergency stop is active")
    arguments = {"device_id": req.device_id, "scope": "receptionist"}
    preview = f"Allow {devices[0]['name']} ({req.device_id}) to read call summaries and review/confirm availability changes. This grants no calling, call answering, desktop automation or approval-management access."
    if not req.approval_id:
        approval = confirmation_broker.create_request(
            "grant_receptionist_view", arguments, PermissionTier.T2, preview
        )
        return {"requires_confirmation": True, "approval_id": approval.id, "preview": preview}
    try:
        confirmation_broker.consume_approval(req.approval_id, "grant_receptionist_view", arguments)
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    await companion_service.grant_receptionist(req.device_id)
    await audit_manager.log_audit(
        "T2", "grant_receptionist_view", "approved", details=req.device_id, caller="owner"
    )
    return {"requires_confirmation": False, "granted": req.device_id}


def require_phone_scope(request: Request) -> str:
    device = request.state.companion
    if "receptionist" not in device.get("scopes", "").split(","):
        raise HTTPException(
            403, "This phone needs a separate desktop-confirmed Call Assistant grant"
        )
    return "device:" + str(device["id"])


@router.get("/companion/device/receptionist")
async def phone_status(request: Request) -> dict[str, Any]:
    require_phone_scope(request)
    result = await snapshot()
    # No live caller transcript or provider settings secret metadata delivered to mobile; consented summaries only.
    result["active_calls"] = [
        {key: value for key, value in call.items() if key != "transcript"}
        for call in result["active_calls"]
    ]
    return result


@router.post("/companion/device/receptionist/availability")
async def phone_availability(request: Request, req: AvailabilityRequest) -> dict[str, Any]:
    return await availability_action(req, require_phone_scope(request))


@router.websocket("/receptionist/audio/{identifier}")
async def audio(ws: WebSocket, identifier: str) -> None:
    host, origin = ws.headers.get("host", ""), ws.headers.get("origin")
    protocols = [item.strip() for item in ws.headers.get("sec-websocket-protocol", "").split(",")]
    if (
        not get_host_allowlist_pattern().fullmatch(host)
        or (origin and not get_origin_allowlist_pattern().fullmatch(origin))
        or len(protocols) != 2
        or protocols[0] != "jarvis-call"
        or ws.query_params
    ):
        await ws.close(code=1008)
        return
    if get_settings().security.kill_switch_active:
        await ws.close(code=1008)
        return
    session = call_lab.claim(identifier, protocols[1])
    if not session:
        await ws.close(code=1008)
        return
    await ws.accept(subprotocol="jarvis-call")
    try:
        await session.connect(ws)
        while not session.ended:
            message = await asyncio.wait_for(ws.receive(), timeout=45)
            if message["type"] == "websocket.disconnect":
                break
            if message.get("bytes") is not None:
                await session.feed(message["bytes"])
            elif message.get("text") == "end":
                break
            elif isinstance(message.get("text"), str):
                try:
                    control = json.loads(message["text"])
                except json.JSONDecodeError:
                    await ws.close(code=1008)
                    break
                if not isinstance(control, dict) or control.get("type") not in {
                    "playback_ended",
                    "text_turn",
                    "end",
                }:
                    await ws.close(code=1008)
                    break
                if control.get("type") == "end":
                    break
                await session.handle_control_message(control)
            else:
                await ws.close(code=1008)
                break
    except (WebSocketDisconnect, TimeoutError, ValueError, RuntimeError):
        pass
    finally:
        await session.end("caller_disconnected")
