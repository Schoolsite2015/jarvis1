"""Authenticated desktop-only visibility into the optional private TLS gateway."""

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StrictBool

from backend.api.companion import authorize
from backend.companion_gateway import configure_startup, network_status, startup_configuration
from backend.storage.audit import audit_manager

router = APIRouter(prefix="/companion", tags=["companion"])


@router.get("/network")
async def network() -> dict[str, Any]:
    return await asyncio.to_thread(network_status)


class GatewayStartupRequest(BaseModel):
    enabled: StrictBool
    approval_id: str | None = None


@router.post("/network/startup")
async def startup(req: GatewayStartupRequest) -> dict[str, Any]:
    try:
        current = await asyncio.to_thread(startup_configuration)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(409, "Existing Wi-Fi identity unavailable; configure it first") from error
    action = "Enable" if req.enabled else "Disable"
    preview = (
        f"{action} starting the existing encrypted companion gateway with JARVIS. "
        f"Address: https://{current['host']}:{current['port']}. "
        f"Certificate SHA-256: {current['fingerprint']}. "
        "Applies on the next JARVIS launch. Chat/status/enrollment only; existing pairing stays valid. "
        "No Windows sign-in startup, firewall change, phone permissions or public listener. "
        "The current gateway is not stopped by this preference change."
    )
    args = {"enabled": req.enabled, **current}
    pending = authorize("configure_companion_gateway_startup", args, req.approval_id, preview)
    if pending:
        return pending
    try:
        verified = await asyncio.to_thread(configure_startup, req.enabled, current)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        raise HTTPException(409, "Wi-Fi settings changed or could not be saved; review again") from error
    await audit_manager.log_audit(
        "T2", "configure_companion_gateway_startup", "approved",
        details=f"start_with_jarvis={verified['start_with_jarvis']}; next launch", caller="desktop",
    )
    return {"requires_confirmation": False, **verified, "takes_effect": "next_desktop_launch"}
