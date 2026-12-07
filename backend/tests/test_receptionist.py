"""Real SQLite/broker/auth checks and explicitly mocked speech/model state tests."""

import asyncio
import math
import struct
import time
from pathlib import Path
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest
from fastapi import WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.api.app import create_app
from backend.brain.ollama import OllamaChatResponse, ollama_provider
from backend.companion import companion_service
from backend.core.config import get_settings
from backend.receptionist.engine import (
    CallLab,
    CallSession,
    call_lab,
    grounded_summary,
    guard_reply,
)
from backend.receptionist.storage import reception_store
from backend.security.auth import rate_limiter
from backend.storage.audit import audit_manager
from backend.storage.database import DatabaseManager
from backend.tools.builtin.receptionist import availability_command


class MockRecognition:
    async def transcribe(self, pcm):
        return {
            "text": "My name is Rahul. Please call me back about tomorrow's meeting.",
            "language": "en",
        }


class MockSynthesis:
    async def synthesize(self, text, language):
        return b"\0" * 1280


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(
        reception_store, "db", DatabaseManager(tmp_path / "calls.sqlite3", auto_migrate=False)
    )
    monkeypatch.setattr(
        companion_service, "db", DatabaseManager(tmp_path / "devices.sqlite3", auto_migrate=False)
    )
    monkeypatch.setattr(audit_manager, "db", DatabaseManager(tmp_path / "audit.sqlite3"))
    monkeypatch.setattr(get_settings().security, "kill_switch_active", False)
    monkeypatch.setattr(get_settings().security, "autonomy_level", "Balanced")
    monkeypatch.setattr(call_lab, "sessions", {})
    monkeypatch.setattr(call_lab, "tickets", {})
    monkeypatch.setattr(call_lab, "recognition", MockRecognition())
    monkeypatch.setattr(call_lab, "synthesis", MockSynthesis())
    monkeypatch.setattr(
        ollama_provider, "list_models", AsyncMock(return_value=[{"name": "qwen2.5:3b"}])
    )
    monkeypatch.setattr(
        ollama_provider,
        "chat",
        AsyncMock(
            return_value=OllamaChatResponse(
                content="What message would you like me to pass on?", model="qwen2.5:3b"
            )
        ),
    )
    rate_limiter._failures.clear()


@pytest.fixture
def client(isolated):
    result = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    result.headers["Authorization"] = "Bearer " + get_settings().security.session_token
    return result


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/receptionist/status"),
        ("POST", "/receptionist/availability"),
        ("POST", "/receptionist/lab"),
        ("POST", "/receptionist/stop"),
        ("POST", "/receptionist/devices/grant"),
        ("GET", "/companion/device/receptionist"),
        ("POST", "/companion/device/receptionist/availability"),
    ],
)
def test_endpoint_auth_and_matrix(client, method, path):
    unauth = TestClient(client.app, base_url="http://127.0.0.1:8000")
    assert unauth.request(method, path, json={}).status_code == 401
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(
        encoding="utf-8"
    )
    assert method + " " + path in matrix


def test_availability_never_changes_without_exact_approval(client):
    body = {"state": "busy", "until_at": time.time() + 7200, "note": "Private meeting detail"}
    pending = client.post("/receptionist/availability", json=body).json()
    assert pending["requires_confirmation"]
    assert client.get("/receptionist/status").json()["availability"]["state"] == "unknown"
    client.post("/approvals/" + pending["approval_id"] + "/decision", json={"decision": "approve"})
    result = client.post(
        "/receptionist/availability", json={**body, "approval_id": pending["approval_id"]}
    ).json()
    assert result["success"], result
    assert result["output"]["public_state"] == "unavailable"
    changed = client.post(
        "/receptionist/availability",
        json={**body, "state": "available", "approval_id": pending["approval_id"]},
    ).json()
    assert not changed["success"] or changed["requires_confirmation"]
    assert client.get("/receptionist/status").json()["availability"]["state"] == "busy"


async def test_availability_expiry_and_invalid_numbers(isolated):
    assert (await reception_store.availability())["state"] == "unknown"
    await reception_store.set_availability("busy", time.time() + 100, "private reason")
    await reception_store.db.execute_query("UPDATE availability SET until_at=0")
    assert (await reception_store.availability())["public_state"] == "unknown"
    for expiry in (math.inf, math.nan, time.time() - 1, time.time() + 90000):
        with pytest.raises(ValueError):
            await reception_store.set_availability("busy", expiry, "")


def test_explicit_owner_commands_and_no_fake_os_dnd():
    busy = availability_command("JARVIS, I'm busy for two hours.")
    available = availability_command("I'm available now")
    sleeping = availability_command("Don't disturb me until 6 PM")
    assert busy and busy["state"] == "busy"
    assert available and available["until_at"] is None
    assert sleeping and sleeping["state"] == "sleeping"
    assert availability_command("someone said I am busy") is None
    assert availability_command("I am busy for 500 hours") is None


def test_grounded_summary_preserves_message_and_does_not_invent_identity():
    summary = grounded_summary(
        [
            {
                "role": "user",
                "text": "I am calling about tomorrow's meeting. It is not urgent. Please call me back.",
            },
            {"role": "assistant", "text": "I have promised a callback"},
            {"role": "user", "text": "Goodbye."},
        ],
        "finished",
    )
    assert summary["caller_name"] is None
    assert summary["number"] is None and summary["inferences"] == []
    assert summary["urgency"]["value"] == "caller_says_not_urgent"
    assert "tomorrow" in summary["message"]["quote"]
    assert summary["callback"]["value"] is True
    assert summary["status"] == "message_taken_no_callback_promised"
    hindi = grounded_summary(
        [{"role": "user", "text": "मेरा नाम राहुल है। मुझे फोन मत करना, वापस फोन नहीं चाहिए।"}],
        "finished",
    )
    assert hindi["caller_name"]["value"] == "राहुल"
    assert hindi["callback"]["value"] is False


async def test_start_race_consent_ticket_replay_and_stop(isolated):
    lab = CallLab()
    with pytest.raises(ValueError):
        await lab.create("en", False)
    results = await asyncio.gather(
        lab.create("en", True), lab.create("en", True), return_exceptions=True
    )
    assert sum(isinstance(item, dict) for item in results) == 1
    data = next(item for item in results if isinstance(item, dict))
    assert lab.claim(data["id"], "wrong") is None
    assert lab.claim(data["id"], data["ticket"])
    assert lab.claim(data["id"], data["ticket"]) is None
    await lab.stop_all()
    assert not lab.tickets
    assert all(session.ended for session in lab.sessions.values())


def test_audio_requires_single_use_ticket_and_strict_origin(client):
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(
            "/receptionist/audio/unknown", subprotocols=["jarvis-call", "invalid"]
        ),
    ):
        pass
    data = client.post("/receptionist/lab", json={"language": "en", "consent": True}).json()
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(
            "/receptionist/audio/" + data["id"],
            subprotocols=["jarvis-call", data["ticket"]],
            headers={"Origin": "https://attacker.invalid"},
        ),
    ):
        pass
    with client.websocket_connect(
        "/receptionist/audio/" + data["id"], subprotocols=["jarvis-call", data["ticket"]]
    ) as socket:
        assert socket.receive_json()["type"] == "connected"
        socket.send_text("end")
        while True:
            message = socket.receive()
            if message["type"] == "websocket.close":
                break
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(
            "/receptionist/audio/" + data["id"], subprotocols=["jarvis-call", data["ticket"]]
        ),
    ):
        pass


async def test_streamed_audio_barge_in_and_end_cleanup(isolated):
    class Socket:
        def __init__(self) -> None:
            self.events: list[dict[str, Any]] = []
            self.binary: list[bytes] = []

        async def send_json(self, event):
            self.events.append(event)

        async def send_bytes(self, data):
            self.binary.append(data)

        async def close(self, code):
            pass

    class LongSynthesis:
        async def synthesize(self, text, language):
            return b"\0" * 32000

    session = CallSession("en", "qwen2.5:3b", MockRecognition(), LongSynthesis())
    socket = Socket()
    await session.connect(cast(WebSocket, socket))
    for _ in range(30):
        if socket.binary:
            break
        await asyncio.sleep(0.01)
    for _ in range(3):
        await session.feed(struct.pack("<320h", *([5000] * 320)))
    assert any(event["type"] == "clear_audio" for event in socket.events)
    await session.end("test_stop")
    count = len(socket.binary)
    await asyncio.sleep(0.05)
    assert len(socket.binary) == count
    assert session.turns == [] and not session.buffer
    assert session.worker and session.worker.done() and session.timer and session.timer.done()
    assert await reception_store.summaries()


async def test_caller_model_sees_only_public_availability(isolated, monkeypatch):
    await reception_store.set_availability("meeting", None, "SECRET PRIVATE LOCATION")
    session = CallSession("en", "qwen2.5:3b", MockRecognition(), MockSynthesis())
    monkeypatch.setattr(session, "say", AsyncMock())
    await session.respond(b"not actual audio; recognition is explicitly mocked")
    system = cast(AsyncMock, ollama_provider.chat).call_args.kwargs["messages"][0]["content"]
    assert "unavailable" in system and "NO TOOLS" in system
    assert "SECRET PRIVATE LOCATION" not in system
    await session.end("test_finished")


async def test_end_closes_audio_before_waiting_on_storage(isolated, monkeypatch):
    closed = asyncio.Event()
    release = asyncio.Event()

    class Socket:
        async def send_json(self, event):
            pass

        async def close(self, code):
            closed.set()

    async def blocked_save(*args):
        await release.wait()

    monkeypatch.setattr(reception_store, "save_summary", blocked_save)
    session = CallSession("en", "qwen2.5:3b", MockRecognition(), MockSynthesis())
    session.ws = cast(WebSocket, Socket())
    task = asyncio.create_task(session.end("emergency_stop"))
    await asyncio.wait_for(closed.wait(), 0.5)
    assert not task.done()
    release.set()
    await task


async def test_phone_scope_and_exact_self_confirmation(client):
    device = await companion_service.enroll(companion_service.issue_code("Controlled phone"))
    headers = {"Authorization": "Bearer " + device["token"]}
    assert client.get("/companion/device/receptionist", headers=headers).status_code == 403
    pending = client.post(
        "/receptionist/devices/grant", json={"device_id": device["device_id"]}
    ).json()
    assert pending["requires_confirmation"]
    assert (
        client.post(
            "/approvals/" + pending["approval_id"] + "/decision",
            headers=headers,
            json={"decision": "approve"},
        ).status_code
        == 401
    )
    client.post("/approvals/" + pending["approval_id"] + "/decision", json={"decision": "approve"})
    granted = client.post(
        "/receptionist/devices/grant",
        json={"device_id": device["device_id"], "approval_id": pending["approval_id"]},
    )
    assert granted.status_code == 200
    assert client.get("/companion/device/receptionist", headers=headers).status_code == 200
    body = {"state": "studying", "until_at": None, "note": ""}
    preview = client.post(
        "/companion/device/receptionist/availability", headers=headers, json=body
    ).json()
    assert preview["requires_confirmation"]
    assert (
        client.post(
            "/companion/device/receptionist/availability",
            headers=headers,
            json={**body, "approval_id": preview["approval_id"]},
        ).status_code
        == 403
    )
    changed = client.post(
        "/companion/device/receptionist/availability",
        headers=headers,
        json={**body, "approval_id": preview["approval_id"], "confirmed": True},
    ).json()
    assert changed["success"], changed


@pytest.mark.parametrize(
    "reply",
    [
        "I'll call you back to confirm the details.",
        "Your meeting is scheduled for tomorrow.",
        "They will call tomorrow.",
        "I have transferred your call.",
        "She is available now.",
    ],
)
def test_actual_unsupported_promise_regressions(reply):
    safe, guarded = guard_reply(reply, "en", "unavailable")
    assert (
        guarded
        and safe == "I can take your message, but I cannot promise a callback or a transfer."
    )


def test_message_question_is_not_replaced():
    text = "What message would you like to leave?"
    assert guard_reply(text, "en", "unknown") == (text, False)
