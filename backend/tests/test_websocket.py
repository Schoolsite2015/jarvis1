"""Integration tests for JARVIS Core WebSocket channel."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.api.app import app
from backend.core.config import get_settings


@pytest.fixture
def client():
    return TestClient(app)


def test_websocket_unauthorized_rejected(client: TestClient):
    """Verify that an unauthorized connection (missing or wrong token) is rejected with 1008."""
    with (
        pytest.raises(WebSocketDisconnect) as exc_info,
        client.websocket_connect("/ws", headers={"Authorization": "Bearer invalid-token"}),
    ):
        pass
    assert exc_info.value.code == 1008


def test_websocket_query_string_token_rejected(client: TestClient):
    """Verify that tokens passed in URL query strings are rejected per spec §A1 with 1008."""
    token = get_settings().security.session_token
    # Connecting with query string token but no Bearer header or first-message auth must fail
    with pytest.raises(WebSocketDisconnect) as exc_info, client.websocket_connect(
        f"/ws?token={token}"
    ) as ws:
        # Send an unauthenticated ping without first-message auth
        ws.send_json({"type": "ping"})
        ws.receive_json()
    assert exc_info.value.code == 1008


def test_websocket_authenticated_ack(client: TestClient):
    """Verify that an authorized connection receives connection_ack."""
    token = get_settings().security.session_token
    with client.websocket_connect(
        "/ws", headers={"Authorization": f"Bearer {token}"}
    ) as ws:
        ack = ws.receive_json()
        assert ack["type"] == "connection_ack"
        assert ack["status"] == "authenticated"
        assert ack["app"] == "jarvis-core"
        assert "system_metrics" in ack


def test_websocket_subprotocol_auth(client: TestClient):
    """Verify that connecting with Sec-WebSocket-Protocol ['jarvis-token', token] succeeds."""
    token = get_settings().security.session_token
    with client.websocket_connect(
        "/ws", subprotocols=["jarvis-token", token]
    ) as ws:
        ack = ws.receive_json()
        assert ack["type"] == "connection_ack"
        assert ack["status"] == "authenticated"


def test_websocket_ping_pong(client: TestClient):
    """Verify ping-pong heartbeat over WebSocket."""
    token = get_settings().security.session_token
    with client.websocket_connect(
        "/ws", headers={"Authorization": f"Bearer {token}"}
    ) as ws:
        ws.receive_json()  # Consume connection_ack
        ws.send_json({"type": "ping"})
        pong = ws.receive_json()
        assert pong["type"] == "pong"
        assert "timestamp" in pong


def test_websocket_kill_switch_toggle(client: TestClient):
    """Verify emergency kill switch toggle over WebSocket."""
    token = get_settings().security.session_token
    with client.websocket_connect(
        "/ws", headers={"Authorization": f"Bearer {token}"}
    ) as ws:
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

    async def mock_stream(*args, **kwargs):
        yield "All systems "
        yield "operational."

    with (
        patch("backend.api.websocket.ollama_provider.is_reachable", return_value=True),
        patch("backend.api.websocket.ollama_provider.list_models", return_value=[{"name": "test-model"}]),
        patch("backend.api.websocket.ollama_provider.chat_stream", side_effect=mock_stream),
        client.websocket_connect("/ws", headers={"Authorization": f"Bearer {token}"}) as ws,
    ):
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
