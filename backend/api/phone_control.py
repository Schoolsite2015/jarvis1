"""Owner-reviewed grants and paired-device-only app-control leases."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.api.companion import authorize
from backend.api.websocket import ws_manager
from backend.core.config import get_settings
from backend.phone_control import BASE_ACTIONS, PhoneActionName, normalized_actions, phone_control
from backend.security.permissions import AutonomyLevel
from backend.storage.audit import audit_manager
from backend.tools.executor import tool_executor

router = APIRouter(prefix="/companion", tags=["phone_control"])


class GrantRequest(BaseModel):
    device_id: str = Field(min_length=1, max_length=64)
    enabled: bool
    approval_id: str | None = None
    actions: list[PhoneActionName] = Field(default_factory=lambda: list(BASE_ACTIONS), min_length=1, max_length=4)


@router.get("/control")
async def status() -> list[dict[str, Any]]:
    return await phone_control.status()


@router.post("/control/grant")
async def grant(req: GrantRequest) -> dict[str, Any]:
    device = next((d for d in await phone_control.status() if d["device_id"] == req.device_id), None)
    if not device:
        raise HTTPException(404, "Paired phone not found")
    actions = normalized_actions(req.actions if req.enabled else device["actions"] or list(BASE_ACTIONS))
    args = {"device_id": req.device_id, "enabled": req.enabled, "revision": device["revision"], "actions": actions}
    names = {"list_apps": "app discovery", "launch_app": "app opening", "navigate_home": "Home", "navigate_back": "Back navigation"}
    scope = ", ".join(names[action] for action in actions)
    preview = f"{'Enable' if req.enabled else 'Disable'} {scope} for {device['name']} ({req.device_id}). Requires user-enabled Accessibility and a visible 15-minute phone session. Back requires the navigation update and checks window identity; same-window changes may remain unverified. No screen text, typing, messages, calls, files or settings changes."
    pending = authorize("grant_phone_app_control", args, req.approval_id, preview)
    if pending:
        return pending
    try:
        await phone_control.set_grant(req.device_id, req.enabled, device["revision"], actions)
    except PermissionError as error:
        raise HTTPException(409, str(error)) from error
    await audit_manager.log_audit("T2", "grant_phone_app_control", "approved", details=f"{req.device_id}; actions={','.join(actions)}", caller="desktop")
    return {"requires_confirmation": False, "enabled": req.enabled}


class CommandRequest(BaseModel):
    device_id: str = Field(min_length=1, max_length=64)
    task_id: str = Field(default_factory=lambda: str(uuid.uuid4()), min_length=1, max_length=160)
    action: PhoneActionName
    query: str = Field(default="", max_length=100)
    approval_id: str | None = None


async def execute_phone_action(req: CommandRequest) -> dict[str, Any]:
    try:
        args = await phone_control.arguments(req.device_id, req.action, req.query, req.task_id)
    except PermissionError as error:
        return {"device": "android", "task_id": req.task_id, "status": "permission_required", "message": str(error)}
    result = await tool_executor.execute_tool("phone_app_action", args,
        autonomy_level=AutonomyLevel(get_settings().security.autonomy_level),
        approval_id=req.approval_id, turn_id=req.task_id, caller="owner_phone_control")
    if result.requires_confirmation:
        return {"device": "android", "task_id": req.task_id, "status": "waiting_approval",
                "approval_id": result.approval_id, "preview": result.preview, "message": "Review the phone action approval card."}
    return result.output if result.success else {"device": "android", "task_id": req.task_id, "status": "failed", "message": result.error}


@router.post("/control/command")
async def command(req: CommandRequest) -> dict[str, Any]:
    return await execute_phone_action(req)


class StopRequest(BaseModel):
    device_id: str | None = Field(default=None, max_length=64)


@router.post("/control/stop")
async def stop(req: StopRequest) -> dict[str, str]:
    await phone_control.cancel(req.device_id)
    return {"status": "stopped"}


class AppItem(BaseModel):
    label: str = Field(max_length=80)
    package: str = Field(max_length=255)


class Receipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str = Field(min_length=1, max_length=160)
    lease: str = Field(min_length=1, max_length=64)
    status: Literal["completed", "failed", "ambiguous", "unsupported", "uncertain"]
    verified: bool
    detail: str = Field(max_length=240)
    apps: list[AppItem] = Field(default_factory=list, max_length=25)


class Poll(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: str = Field(min_length=1, max_length=64)
    start: bool = False
    ready: bool
    receipt: Receipt | None = None
    supported_actions: list[PhoneActionName] = Field(default_factory=lambda: list(BASE_ACTIONS), min_length=1, max_length=4)


@router.post("/device/control/poll")
async def poll(request: Request, req: Poll) -> dict[str, Any]:
    try:
        result = await phone_control.poll(request.state.companion["id"], req.session_id, req.start, req.ready,
                                          req.receipt.model_dump() if req.receipt else None, req.supported_actions)
    except PermissionError as error:
        raise HTTPException(409, str(error)) from error
    completed = result.pop("completed", None)
    if completed:
        await ws_manager.broadcast({"type": "operator_command_result", "result": completed})
        await audit_manager.log_audit("T1", "phone_app_action_receipt", completed["status"],
            details=completed["task_id"], caller=request.state.companion["id"])
    return result
