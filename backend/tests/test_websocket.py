"""Integration tests for JARVIS Core WebSocket channel."""

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.api.app import app
from backend.core.config import get_settings


@pytest.fixture
def client():
    return TestClient(app)


def test_websocket_unauthorized_rejected(client: TestClient):
    """Verify that an unauthorized connection (missing or wrong token) is rejected."""
    with (
        pytest.raises(WebSocketDisconnect) as exc_info,
        client.websocket_connect("/ws?token=invalid-token"),
    ):
        pass
    assert exc_info.value.code in (1008, 4003)


def test_websocket_authenticated_ack(client: TestClient):
    """Verify that an authorized connection receives connection_ack."""
    token = get_settings().security.session_token
    with client.websocket_connect(f"/ws?token={token}") as ws:
        ack = ws.receive_json()
        assert ack["type"] == "connection_ack"
        assert ack["status"] == "authenticated"
        assert ack["app"] == "jarvis-core"
        assert "system_metrics" in ack


def test_websocket_ping_pong(client: TestClient):
    """Verify ping-pong heartbeat over WebSocket."""
    token = get_settings().security.session_token
    with client.websocket_connect(f"/ws?token={token}") as ws:
        ws.receive_json()  # Consume connection_ack
        ws.send_json({"type": "ping"})
        pong = ws.receive_json()
        assert pong["type"] == "pong"
        assert "timestamp" in pong


def test_websocket_kill_switch_toggle(client: TestClient):
    """Verify emergency kill switch toggle over WebSocket."""
    token = get_settings().security.session_token
    with client.websocket_connect(f"/ws?token={token}") as ws:
        ws.receive_json()  # Consume connection_ack

        # Activate kill switch
        ws.send_json({"type": "kill_switch", "active": True})
        state_msg = ws.receive_json()
        assert state_msg["type"] == "kill_switch_state"
        assert state_msg["active"] is True

        orb_msg = ws.receive_json()
        assert orb_msg["type"] == "state_change"
        assert orb_msg["state"] == "error"

        # Deactivate kill switch
        ws.send_json({"type": "kill_switch", "active": False})
        state_msg_off = ws.receive_json()
        assert state_msg_off["type"] == "kill_switch_state"
        assert state_msg_off["active"] is False

        orb_msg_off = ws.receive_json()
        assert orb_msg_off["type"] == "state_change"
        assert orb_msg_off["state"] == "idle"


def test_websocket_state_transition_and_chat(client: TestClient):
    """Verify state change and user message streaming."""
    token = get_settings().security.session_token
    with client.websocket_connect(f"/ws?token={token}") as ws:
        ws.receive_json()  # Consume connection_ack

        # Test setting state explicitly
        ws.send_json({"type": "set_state", "state": "listening"})
        state_msg = ws.receive_json()
        assert state_msg["type"] == "state_change"
        assert state_msg["state"] == "listening"

        # Test sending a user message
        ws.send_json({"type": "user_message", "text": "status check"})

        user_echo = ws.receive_json()
        assert user_echo["type"] == "chat_message"
        assert user_echo["sender"] == "user"
        assert user_echo["text"] == "status check"

        thinking_state = ws.receive_json()
        assert thinking_state["type"] == "state_change"
        assert thinking_state["state"] == "thinking"

        speaking_state = ws.receive_json()
        assert speaking_state["type"] == "state_change"
        assert speaking_state["state"] == "speaking"

        # Consume streaming chunks
        first_chunk = ws.receive_json()
        assert first_chunk["type"] == "chat_stream"
        assert "chunk" in first_chunk

        # Drain until stream done
        while True:
            msg = ws.receive_json()
            if msg["type"] == "chat_stream" and msg.get("done") is True:
                break

        # Collect subsequent messages until state_change (idle) and audit_entry arrive
        remaining = []
        for _ in range(10):
            m = ws.receive_json()
            remaining.append(m)
            msg_types = {item["type"] for item in remaining}
            if "state_change" in msg_types and "audit_entry" in msg_types:
                break

        msg_types = {m["type"] for m in remaining}
        assert "state_change" in msg_types
        assert "audit_entry" in msg_types
        idle_msg = next(
            m for m in remaining if m["type"] == "state_change" and m.get("state") == "idle"
        )
        assert idle_msg["state"] == "idle"
        audit_msg = next(m for m in remaining if m["type"] == "audit_entry")
        assert audit_msg["tier"] == "T0"
