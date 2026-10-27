"""Authenticated desktop-only visibility into the optional private TLS gateway."""

import asyncio
from typing import Any

from fastapi import APIRouter

from backend.companion_gateway import network_status

router = APIRouter(prefix="/companion", tags=["companion"])


@router.get("/network")
async def network() -> dict[str, Any]:
    return await asyncio.to_thread(network_status)
