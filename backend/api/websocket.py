"""WebSocket connection manager and protocol router for JARVIS Core."""

import asyncio
import json
from datetime import UTC, datetime
from typing import Any

import psutil
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from backend.core.config import get_settings
from backend.core.logging import current_trace_id, get_logger
from backend.security.permissions import AutonomyLevel

logger = get_logger("websocket")
router = APIRouter()


class ConnectionManager:
    """Manages active WebSocket client connections and broadcasts."""

    def __init__(self) -> None:
        self.active_connections: list[WebSocket] = []
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self.active_connections.append(websocket)
        logger.info("WebSocket client connected. Total clients: %d", len(self.active_connections))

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


# Global connection manager instance
ws_manager = ConnectionManager()


def get_system_metrics() -> dict[str, Any]:
    """Gather non-blocking system metrics."""
    mem = psutil.virtual_memory()
    return {
        "cpu_percent": psutil.cpu_percent(),
        "ram_used_gb": round(mem.used / (1024**3), 2),
        "ram_total_gb": round(mem.total / (1024**3), 2),
        "timestamp": datetime.now(UTC).isoformat(),
    }


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    """WebSocket telemetry, control, and streaming endpoint.

    Requires session token matching the configured session token.
    """
    settings = get_settings()
    configured_token = settings.security.session_token

    # Authenticate via query param or Authorization header
    auth_header = websocket.headers.get("authorization")
    client_token = token
    if not client_token and auth_header and auth_header.startswith("Bearer "):
        client_token = auth_header[7:].strip()

    if client_token != configured_token:
        logger.warning("Unauthorized WebSocket connection attempt rejected.")
        await websocket.close(code=4003, reason="Unauthorized: Invalid session token")
        return

    await ws_manager.connect(websocket)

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
            "system_metrics": get_system_metrics(),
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
                logger.warning("Kill switch state updated: ACTIVE=%s", active)
                await ws_manager.broadcast({
                    "type": "kill_switch_state",
                    "active": active,
                    "updated_by": "client_ui",
                    "timestamp": datetime.now(UTC).isoformat(),
                })
                # If kill switch activated, immediately switch orb state to error
                new_state = "error" if active else "idle"
                await ws_manager.broadcast({
                    "type": "state_change",
                    "state": new_state,
                })

            elif msg_type == "set_autonomy":
                new_autonomy = message.get("level")
                if new_autonomy in [e.value for e in AutonomyLevel]:
                    settings.security.autonomy_level = AutonomyLevel(new_autonomy).value
                    logger.info("Autonomy level changed to %s", new_autonomy)
                    await ws_manager.broadcast({
                        "type": "autonomy_state",
                        "level": new_autonomy,
                        "timestamp": datetime.now(UTC).isoformat(),
                    })
                else:
                    await ws_manager.send_json(
                        websocket,
                        {"type": "error", "message": f"Invalid autonomy level: {new_autonomy}"},
                    )

            elif msg_type == "set_state":
                # State testing helper for HUD (idle, listening, thinking, speaking, error)
                state = message.get("state", "idle")
                if state in ("idle", "listening", "thinking", "speaking", "error"):
                    await ws_manager.broadcast({
                        "type": "state_change",
                        "state": state,
                    })

            elif msg_type == "user_message":
                user_text = message.get("text", "").strip()
                if not user_text:
                    continue

                if settings.security.kill_switch_active:
                    await ws_manager.send_json(
                        websocket,
                        {
                            "type": "chat_message",
                            "id": f"msg-{int(datetime.now(UTC).timestamp()*1000)}",
                            "sender": "system",
                            "text": "Cannot process command: Global Kill Switch is ACTIVE.",
                            "timestamp": datetime.now(UTC).isoformat(),
                        },
                    )
                    continue

                # Echo user message into chat stream
                user_msg_id = f"user-{int(datetime.now(UTC).timestamp()*1000)}"
                await ws_manager.broadcast({
                    "type": "chat_message",
                    "id": user_msg_id,
                    "sender": "user",
                    "text": user_text,
                    "timestamp": datetime.now(UTC).isoformat(),
                })

                # Simulate HUD response pipeline: thinking -> speaking -> idle
                reply_id = f"jarvis-{int(datetime.now(UTC).timestamp()*1000)}"
                await ws_manager.broadcast({"type": "state_change", "state": "thinking"})
                await asyncio.sleep(0.4)

                await ws_manager.broadcast({"type": "state_change", "state": "speaking"})

                # Honest Phase 1 reply explaining that Brain is scheduled for Phase 2
                reply_text = (
                    f"**JARVIS Core v0.1.0 (Phase 1 Application Shell)**\n\n"
                    f"Command received: `{user_text}`\n\n"
                    f"- **Status**: Shell & HUD Online\n"
                    f"- **Autonomy Level**: `{settings.security.autonomy_level}`\n"
                    f"- **AI Brain**: Not connected yet (Ollama scheduled for **Phase 2**)\n"
                    f"- **Voice Engine**: Not connected yet (Speech scheduled for **Phase 4**)"
                )

                # Stream response tokens
                words = reply_text.split(" ")
                accumulated = ""
                for i, word in enumerate(words):
                    chunk = word + (" " if i < len(words) - 1 else "")
                    accumulated += chunk
                    await ws_manager.broadcast({
                        "type": "chat_stream",
                        "id": reply_id,
                        "chunk": chunk,
                        "done": i == len(words) - 1,
                    })
                    await asyncio.sleep(0.02)

                await ws_manager.broadcast({"type": "state_change", "state": "idle"})

                # Record T0 audit log entry
                await ws_manager.broadcast({
                    "type": "audit_entry",
                    "id": f"audit-{int(datetime.now(UTC).timestamp()*1000)}",
                    "tier": "T0",
                    "action": "chat_interaction",
                    "status": "completed",
                    "details": f"Processed user input ({len(user_text)} chars)",
                    "timestamp": datetime.now(UTC).isoformat(),
                })

            else:
                logger.debug("Unhandled WebSocket message type: %s", msg_type)

    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket)
    except Exception as exc:
        logger.error("WebSocket unhandled exception: %s", exc)
        await ws_manager.disconnect(websocket)
