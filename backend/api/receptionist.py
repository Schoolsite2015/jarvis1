"""Authenticated owner controls and single-use scoped PCM caller sessions."""

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from backend.companion import companion_service
from backend.core.config import get_settings
from backend.receptionist.engine import call_lab
from backend.receptionist.speech import LocalSynthesis
from backend.receptionist.storage import reception_store
from backend.security.auth import get_host_allowlist_pattern, get_origin_allowlist_pattern
from backend.security.confirmation import compute_args_hash, confirmation_broker
from backend.security.permissions import AutonomyLevel, PermissionTier
from backend.storage.audit import audit_manager
from backend.tools.executor import tool_executor

router = APIRouter(tags=["receptionist"])


async def snapshot() -> dict[str, Any]:
    return {
        "availability": await reception_store.availability(),
        "summaries": await reception_store.summaries(),
        "active_calls": [
            session.snapshot() for session in call_lab.sessions.values() if not session.ended
        ],
        "providers": {
            "transport": "controlled local WebSocket PCM voice only",
            "public_incoming": "unavailable: no approved telephony provider",
            "cloud_voice": "unavailable: no approved credentials/cost configuration",
            "recognition": "local multilingual Whisper base on CPU",
            "english_voice": "Windows SAPI",
            "hindi_voice": "Piper personal noncommercial test voice"
            if LocalSynthesis.hindi_available()
            else "unavailable",
            "sim_audio": "unavailable to this ordinary third-party app",
            "transfer": "unavailable",
            "remote_when_pc_off": "unavailable",
        },
    }


@router.get("/receptionist/status")
async def status() -> dict[str, Any]:
    return await snapshot()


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
    language: str = Field(default="en", pattern="^(en|hi)$")


@router.post("/receptionist/lab")
async def start_lab(req: StartRequest) -> dict[str, Any]:
    try:
        result = await call_lab.create(req.language, req.consent)
    except (ValueError, RuntimeError) as error:
        raise HTTPException(409, str(error)) from error
    await audit_manager.log_audit(
        "T0", "controlled_voice_call", "started", details=result["id"], caller="call_center_owner"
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
    # No live caller transcript is delivered to mobile; consented summaries only.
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
            message = await asyncio.wait_for(ws.receive(), timeout=35)
            if message["type"] == "websocket.disconnect":
                break
            if message.get("bytes") is not None:
                await session.feed(message["bytes"])
            elif message.get("text") == "end":
                break
            else:
                await ws.close(code=1008)
                break
    except (WebSocketDisconnect, TimeoutError, ValueError, RuntimeError):
        pass
    finally:
        await session.end("caller_disconnected")
