"""Desktop-approved pairing and least-privilege Android chat API."""

import asyncio
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.brain.ollama import OllamaProviderError, ollama_provider
from backend.brain.router import ModelRole, model_router
from backend.companion import companion_service
from backend.core.config import get_settings
from backend.security.confirmation import confirmation_broker
from backend.security.permissions import PermissionTier
from backend.storage.audit import audit_manager

router = APIRouter(prefix="/companion", tags=["companion"])


class PairingRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"^[\w .()-]+$")
    approval_id: str | None = None


class RevokeRequest(BaseModel):
    device_id: str = Field(min_length=1, max_length=64)
    approval_id: str | None = None


def authorize(tool: str, args: dict[str, Any], approval: str | None, preview: str) -> dict[str, Any] | None:
    if get_settings().security.kill_switch_active:
        raise HTTPException(423, "Emergency stop is active")
    if not approval:
        pending = confirmation_broker.create_request(tool, args, PermissionTier.T2, preview)
        return {"requires_confirmation": True, "approval_id": pending.id, "preview": preview}
    try:
        confirmation_broker.consume_approval(approval, tool, args)
    except PermissionError as error:
        raise HTTPException(403, str(error)) from error
    return None


@router.get("/devices")
async def devices() -> list[dict[str, Any]]:
    return await companion_service.devices()


@router.post("/pairings")
async def pairing(req: PairingRequest) -> dict[str, Any]:
    args = {"name": req.name, "scope": "chat_only", "transport": "paired_local"}
    result = authorize("pair_companion", args, req.approval_id,
                       f"Pair {req.name} for text chat and connection status over the encrypted Wi-Fi gateway or authorized USB tunnel. No phone or computer automation permission. Code expires in 120 seconds.")
    if result:
        return result
    code = companion_service.issue_code(req.name)
    await audit_manager.log_audit("T2", "pair_companion", "approved", caller="desktop")
    return {"requires_confirmation": False, "code": code, "expires_in": 120, "scope": "chat_only"}


@router.post("/revoke")
async def revoke(req: RevokeRequest) -> dict[str, Any]:
    matches = [device for device in await companion_service.devices() if device["id"] == req.device_id]
    if not matches:
        raise HTTPException(404, "Device not found")
    args = {"device_id": req.device_id}
    result = authorize("revoke_companion", args, req.approval_id, f"Revoke {matches[0]['name']} ({req.device_id}) and cancel its active chat.")
    if result:
        return result
    await companion_service.revoke(req.device_id)
    await audit_manager.log_audit("T2", "revoke_companion", "approved", details=req.device_id, caller="desktop")
    return {"requires_confirmation": False, "revoked": req.device_id}


@router.post("/device/enroll")
async def enroll(request: Request) -> dict[str, str]:
    if get_settings().security.kill_switch_active:
        raise HTTPException(423, "Emergency stop is active")
    try:
        result = await companion_service.enroll(request.headers.get("authorization", "")[7:])
    except PermissionError as error:
        raise HTTPException(401, str(error)) from error
    await audit_manager.log_audit("T2", "companion_enrolled", "approved", details=result["device_id"], caller="companion")
    return result


@router.get("/device/status")
async def device_status(request: Request) -> dict[str, Any]:
    model = model_router.get_model_for_role(ModelRole.FAST_CHAT)
    try:
        installed = await ollama_provider.list_models()
        available = model in {item["name"] for item in installed}
        online = True
    except OllamaProviderError:
        available, online = False, False
    return {"name": request.state.companion["name"], "scope": "chat_only", "transport": "adb_loopback",
            "model": model, "brain_online": online, "model_available": available,
            "halted": get_settings().security.kill_switch_active}


class ChatRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.post("/device/chat")
async def chat(request: Request, req: ChatRequest) -> dict[str, str]:
    if get_settings().security.kill_switch_active:
        raise HTTPException(423, "Emergency stop is active")
    identifier = str(request.state.companion["id"])
    if companion_service.active:
        raise HTTPException(429, "Another companion request is running; try again shortly")
    task = asyncio.current_task()
    assert task is not None
    companion_service.active[task] = identifier
    try:
        model = model_router.get_model_for_role(ModelRole.FAST_CHAT)
        if req.text.strip().lower().rstrip("?.!") in {"what time is it", "time", "what is the time"}:
            text = datetime.now().astimezone().strftime("It is %A, %B %d, %Y %I:%M:%S %p (%Z).")
            source = "system_clock"
        else:
            result = await ollama_provider.chat(model=model, max_tokens=384, messages=[
                {"role": "system", "content": "You are JARVIS, a local AI text chat assistant. This companion is CHAT ONLY. You have no tools and cannot perform actions, make calls, send messages, create reminders, or inspect files. Never claim to have executed anything. Explain unavailable actions honestly. Reply concisely."},
                {"role": "user", "content": req.text}])
            text, source = result.content, "local_model"
        if get_settings().security.kill_switch_active:
            raise HTTPException(423, "Emergency stop is active")
        await audit_manager.log_audit("T0", "companion_chat", "completed", details=f"source={source}; characters={len(req.text)}", caller=identifier)
        return {"text": text, "source": source, "model": model}
    except asyncio.CancelledError as error:
        raise HTTPException(409, "Companion request cancelled") from error
    except OllamaProviderError as error:
        raise HTTPException(503, "Local AI unavailable. Check Ollama on the desktop.") from error
    finally:
        companion_service.active.pop(task, None)
