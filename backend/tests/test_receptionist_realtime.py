"""Tests for realtime Gemini Live receptionist provider, Call Brief, DPAPI secrets, safety, barge-in, and fallbacks."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import struct
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi import WebSocket
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.assistant.local_commands import run_local_command
from backend.core.config import get_settings
from backend.receptionist.brief import (
    CallBrief,
    build_receptionist_system_instruction,
    parse_call_brief_text,
)
from backend.receptionist.engine import FALLBACK_MESSAGE_EN, CallSession, call_lab
from backend.receptionist.gemini_live import GeminiLiveSession, build_gemini_setup_payload
from backend.receptionist.providers import (
    RealtimeAudioDelta,
    RealtimeConnected,
    RealtimeError,
    RealtimeEvent,
    RealtimeInterrupted,
    RealtimeSessionConfig,
    RealtimeToolCall,
    RealtimeTranscriptDelta,
    RealtimeTurnComplete,
)
from backend.receptionist.safety import (
    RECEPTIONIST_ALLOWED_TOOLS,
    RECEPTIONIST_TOOL_DECLARATIONS,
    ReceptionistToolbox,
    TranscriptLogger,
    guard_sensitive_output,
    mask_numbers,
)
from backend.receptionist.secrets import ReceptionistSecretStore, receptionist_secrets, scrub_secret
from backend.receptionist.storage import reception_store
from backend.security.auth import rate_limiter
from backend.security.confirmation import confirmation_broker
from backend.storage.audit import audit_manager
from backend.storage.database import DatabaseManager


class StubSynthesis:
    def __init__(self, pcm: bytes = b"\x01\x00" * 3200) -> None:
        self.pcm = pcm
        self.calls: list[tuple[str, str]] = []

    async def synthesize(self, text: str, language: str) -> bytes:
        self.calls.append((text, language))
        return self.pcm


class StubRecognition:
    async def transcribe(self, pcm: bytes) -> dict[str, Any]:
        return {"text": "Please tell them Rohan called.", "language": "en"}


class FakeRealtimeSession:
    """Deterministic fake realtime session simulating Gemini Live 16k-in / 24k-out."""

    provider_id = "gemini_live"
    model = "gemini-3.8-live"
    is_cloud = True
    output_sample_rate = 24000

    def __init__(self, *, fail_on_start: str | None = None, hang_after_start: bool = False) -> None:
        self.fail_on_start = fail_on_start
        self.hang_after_start = hang_after_start
        self.queue: asyncio.Queue[RealtimeEvent | None] = asyncio.Queue()
        self.audio_chunks: list[bytes] = []
        self.audio_ended = 0
        self.sent_texts: list[str] = []
        self.tool_responses: list[dict[str, Any]] = []
        self.closed = False

    async def start(self) -> None:
        if self.fail_on_start:
            raise RuntimeError(self.fail_on_start)
        await self.queue.put(RealtimeConnected(provider="gemini_live", model=self.model, sample_rate=24000))
        if not self.hang_after_start:
            await self.queue.put(
                RealtimeTranscriptDelta(
                    role="assistant",
                    text="Hello! I'm JARVIS, their AI receptionist. Audio is processed by a cloud service. How can I help?",
                    final=True,
                    language="en",
                )
            )
            # 24 kHz PCM16 audio chunk (100 ms = 4800 bytes)
            await self.queue.put(RealtimeAudioDelta(pcm=b"\x02\x00" * 2400, sample_rate=24000))
            await self.queue.put(RealtimeTurnComplete())

    async def send_audio(self, pcm_16k: bytes) -> None:
        self.audio_chunks.append(pcm_16k)

    async def send_audio_end(self) -> None:
        self.audio_ended += 1

    async def send_text(self, text: str, *, end_of_turn: bool = True) -> None:
        self.sent_texts.append(text)

    async def send_tool_results(self, responses: list[dict[str, Any]]) -> None:
        self.tool_responses.extend(responses)

    async def events(self):
        while True:
            item = await self.queue.get()
            if item is None:
                break
            yield item

    async def close(self) -> None:
        self.closed = True
        self.queue.put_nowait(None)


@pytest.fixture
def isolated_rt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        reception_store, "db", DatabaseManager(tmp_path / "calls.sqlite3", auto_migrate=False)
    )
    monkeypatch.setattr(audit_manager, "db", DatabaseManager(tmp_path / "audit.sqlite3"))
    monkeypatch.setattr(get_settings().paths, "data_dir", tmp_path / "data")
    monkeypatch.setattr(get_settings().paths, "secrets_dir", tmp_path / "secrets")
    monkeypatch.setattr(receptionist_secrets, "_path", tmp_path / "secrets" / "keys.dpapi")
    monkeypatch.setattr(get_settings().security, "kill_switch_active", False)
    monkeypatch.setattr(call_lab, "sessions", {})
    monkeypatch.setattr(call_lab, "tickets", {})
    monkeypatch.setattr(call_lab, "recognition", StubRecognition())
    monkeypatch.setattr(call_lab, "synthesis", StubSynthesis())
    rate_limiter._failures.clear()
    return tmp_path


@pytest.fixture
def auth_client(isolated_rt: Path):
    client = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    client.headers["Authorization"] = "Bearer " + get_settings().security.session_token
    return client


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/receptionist/settings"),
        ("POST", "/receptionist/settings"),
        ("GET", "/receptionist/brief"),
        ("POST", "/receptionist/brief"),
        ("POST", "/receptionist/brief/parse"),
    ],
)
def test_new_receptionist_routes_auth_and_matrix(auth_client: TestClient, method: str, path: str):
    unauth = TestClient(auth_client.app, base_url="http://127.0.0.1:8000")
    assert unauth.request(method, path, json={}).status_code == 401
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(
        encoding="utf-8"
    )
    assert f"`{method}` | `{path}`" in matrix


def test_dpapi_secret_storage_and_no_plaintext_readback(auth_client: TestClient, tmp_path: Path):
    store = ReceptionistSecretStore(tmp_path / "secrets" / "test.dpapi")
    synthetic_token = "synthetic-provider-key-for-dpapi-test-1234"
    status = store.set_api_key(synthetic_token)
    assert status["configured"] is True
    assert status["masked_hint"] == "••••1234"
    raw_blob = (tmp_path / "secrets" / "test.dpapi").read_bytes()
    assert synthetic_token.encode() not in raw_blob
    assert store.get_api_key() == synthetic_token

    res = auth_client.post(
        "/receptionist/settings",
        json={
            "provider": "gemini_live",
            "model": "gemini-3.1-flash-live-preview",
            "voice_name": "Kore",
            "api_version": "v1beta",
            "api_key": synthetic_token,
        },
    )
    assert res.status_code == 200
    assert res.headers.get("cache-control") == "no-store"
    body = res.json()
    assert body["api_key_configured"] is True
    assert body["api_key_hint"] == "••••1234"
    assert synthetic_token not in json.dumps(body)

    get_res = auth_client.get("/receptionist/settings")
    assert get_res.status_code == 200
    assert synthetic_token not in get_res.text
    assert get_res.json()["model"] == "gemini-3.1-flash-live-preview"

    # Scrubbing prevents key leakage in exceptions
    scrubbed = scrub_secret(
        f"wss://host?key={synthetic_token} failed with AIzaSyAbCdEfGhIjKlMnOpQrStUvWxYz",
        synthetic_token,
    )
    assert synthetic_token not in scrubbed
    assert "AIza" not in scrubbed

    cleared = auth_client.post(
        "/receptionist/settings",
        json={"provider": "local_offline", "model": "gemini-3.8-live", "clear_api_key": True},
    )
    assert cleared.status_code == 200
    assert cleared.json()["api_key_configured"] is False
    assert cleared.json()["provider"] == "local_offline"


async def test_call_brief_voice_and_text_applies_immediately_without_approval(auth_client: TestClient):
    pending_before = len(confirmation_broker.list_pending())
    res = auth_client.post(
        "/receptionist/brief/parse",
        json={
            "text": "I'm busy in a meeting until 5 PM. Tell callers I'll respond after 5, collect name, reason and callback number, urgent if family emergency, never share home address.",
            "source": "voice",
            "save": True,
        },
    )
    assert res.status_code == 200
    brief = res.json()
    assert brief["availability_status"] == "meeting"
    assert "5 PM" in brief["until_when"]
    assert "name" in brief["collect_fields"]
    assert "callback_number" in brief["collect_fields"]
    assert "family" in brief["urgent_rule"].lower()
    assert "address" in brief["never_share"].lower()
    assert brief["source"] == "voice"
    assert len(confirmation_broker.list_pending()) == pending_before

    # Direct local command sets brief immediately without broker blocking
    local_res = await run_local_command(
        "JARVIS, set call brief: I'm studying until 8 PM, tell callers to leave a message.",
        "turn-brief-1",
    )
    assert local_res is not None
    reply, tool_meta = local_res
    assert "immediately" in reply.lower()
    assert tool_meta["success"] is True
    assert (await reception_store.get_brief()).availability_status == "studying"


async def test_safety_tool_isolation_policy_and_number_masking(isolated_rt: Path):
    assert {d["name"] for d in RECEPTIONIST_TOOL_DECLARATIONS} == {
        "take_message",
        "check_availability",
        "request_callback",
    }
    assert {"take_message", "check_availability", "request_callback"} == RECEPTIONIST_ALLOWED_TOOLS

    brief = parse_call_brief_text("Busy until 6 PM, tell callers I'm in class.")
    toolbox = ReceptionistToolbox(brief.model_dump(), {"state": "busy", "public_state": "unavailable"})

    avail_res = await toolbox.execute("check_availability", {})
    assert avail_res["ok"] is True and avail_res["availability_status"] == "busy"

    blocked_res = await toolbox.execute("vault_reveal", {"label": "Aadhaar"})
    assert blocked_res["ok"] is False

    msg_res = await toolbox.execute(
        "take_message",
        {
            "caller_name": "Rohan",
            "reason": "Project demo",
            "message": "Moved demo to 4 PM",
            "urgency": "normal",
            "callback_number": "9876543210",
            "language": "hinglish",
        },
    )
    assert msg_res["ok"] is True

    # Number masking in local transcript log (ASCII + Devanagari)
    masked = mask_numbers("Call me on +91 98765-43210 or OTP 482910 or १२३४")
    assert not re.search(r"[\d\u0966-\u096f]", masked)

    logger = TranscriptLogger("call-mask-test", root=isolated_rt / "logs")
    logger.log_turn(
        role="user",
        text="My Aadhaar is 1234 5678 9012 and phone is 9876543210.",
        language="en",
    )
    logged = logger.file_path.read_text(encoding="utf-8")
    assert "9876543210" not in logged
    assert "1234" not in logged

    # Output guard catches leaked Aadhaar/OTP
    safe_out, flagged = guard_sensitive_output("His Aadhaar number is 1234 5678 9012.", "en")
    assert flagged is True
    assert "1234" not in safe_out

    instruction = build_receptionist_system_instruction(
        brief, {"state": "busy", "public_state": "unavailable"}, "en", cloud_audio=True
    )
    assert "cloud service" in instruction.lower()
    assert "aadhaar" in instruction.lower()
    assert "apaar" in instruction.lower()


def test_gemini_setup_payload_and_model_configurability():
    cfg = RealtimeSessionConfig(
        model="gemini-3.1-flash-live-preview",
        language="hinglish",
        system_instruction="Test system prompt",
        tools=RECEPTIONIST_TOOL_DECLARATIONS,
        voice_name="Kore",
    )
    payload = build_gemini_setup_payload(cfg)
    setup = payload["setup"]
    assert setup["model"] == "models/gemini-3.1-flash-live-preview"
    assert setup["generationConfig"]["responseModalities"] == ["AUDIO"]
    assert "thinkingConfig" not in setup["generationConfig"]
    tool_names = [fn["name"] for fn in setup["tools"][0]["functionDeclarations"]]
    assert tool_names == ["check_availability", "take_message", "request_callback"]


async def test_gemini_live_protocol_decode_and_tool_roundtrip():
    sent_frames: list[dict[str, Any]] = []

    class FakeWS:
        def __init__(self) -> None:
            self.incoming: asyncio.Queue[str] = asyncio.Queue()

        async def send(self, payload: str) -> None:
            data = json.loads(payload)
            sent_frames.append(data)
            if "setup" in data:
                await self.incoming.put(json.dumps({"setupComplete": {}}))

        async def recv(self) -> str:
            return await self.incoming.get()

        def __aiter__(self):
            return self

        async def __anext__(self) -> str:
            msg = await self.incoming.get()
            if msg == "__CLOSE__":
                raise StopAsyncIteration
            return msg

        async def close(self) -> None:
            await self.incoming.put("__CLOSE__")

    fake_ws = FakeWS()

    async def fake_connect(url: str, **kwargs: Any) -> FakeWS:
        assert kwargs["additional_headers"]["x-goog-api-key"] == "synthetic-key-xyz"
        assert "key=" not in url
        return fake_ws

    cfg = RealtimeSessionConfig(
        model="gemini-3.8-live",
        language="en",
        system_instruction="Be concise.",
        tools=RECEPTIONIST_TOOL_DECLARATIONS,
        opening_prompt="Greet caller now.",
    )
    session = GeminiLiveSession(cfg, api_key="synthetic-key-xyz", ws_connect=fake_connect)
    await session.start()
    assert sent_frames[0]["setup"]["model"] == "models/gemini-3.8-live"
    assert sent_frames[1]["clientContent"]["turnComplete"] is True

    await session.send_audio(b"\x01\x00" * 320)
    assert sent_frames[2]["realtimeInput"]["audio"]["mimeType"] == "audio/pcm;rate=16000"

    pcm_24k = b"\x05\x00" * 480
    await fake_ws.incoming.put(
        json.dumps(
            {
                "serverContent": {
                    "modelTurn": {
                        "parts": [
                            {
                                "inlineData": {
                                    "data": base64.b64encode(pcm_24k).decode(),
                                    "mimeType": "audio/pcm;rate=24000",
                                }
                            }
                        ]
                    },
                    "outputTranscription": {"text": "Hello! I'm JARVIS."},
                    "turnComplete": True,
                }
            }
        )
    )

    received: list[RealtimeEvent] = []
    async for evt in session.events():
        received.append(evt)
        if isinstance(evt, RealtimeTurnComplete):
            break
    await session.close()

    assert any(isinstance(e, RealtimeAudioDelta) and e.sample_rate == 24000 and e.pcm == pcm_24k for e in received)
    assert any(isinstance(e, RealtimeTranscriptDelta) and "JARVIS" in e.text for e in received)


async def test_realtime_call_streaming_barge_in_tools_and_summary(isolated_rt: Path):
    class Socket:
        def __init__(self) -> None:
            self.events: list[dict[str, Any]] = []
            self.binary: list[bytes] = []

        async def send_json(self, event: dict[str, Any]) -> None:
            self.events.append(event)

        async def send_bytes(self, data: bytes) -> None:
            self.binary.append(data)

        async def close(self, code: int = 1000) -> None:
            pass

    rt = FakeRealtimeSession()
    brief = CallBrief(
        availability_status="busy",
        until_when="5:00 PM",
        what_to_say="I am in a client meeting until 5 PM.",
        collect_fields=["name", "reason", "callback_number"],
        urgent_rule="Urgent if client escalation",
        never_share="Aadhaar, OTP",
    )
    toolbox = ReceptionistToolbox(brief.model_dump(), {"state": "busy", "public_state": "unavailable"})
    session = CallSession(
        "hinglish",
        "gemini-3.8-live",
        StubRecognition(),
        StubSynthesis(),
        provider_id="gemini_live",
        realtime_session=rt,
        brief=brief,
        toolbox=toolbox,
        response_timeout_sec=2.0,
    )
    socket = Socket()
    await session.connect(cast(WebSocket, socket))
    for _ in range(40):
        if socket.binary and session.state == "listening":
            break
        await asyncio.sleep(0.01)

    assert any(e.get("type") == "connected" and e.get("cloud_audio_processing") is True for e in socket.events)
    assert any(e.get("type") == "audio_start" and e.get("sample_rate") == 24000 for e in socket.events)
    assert any(e.get("type") == "latency" and e.get("first_audio_ms", 0) >= 0 for e in socket.events)

    # Simulate assistant speaking and caller interrupting mid-sentence
    await rt.queue.put(RealtimeAudioDelta(pcm=b"\x03\x00" * 24000, sample_rate=24000))
    for _ in range(30):
        if session.state == "speaking":
            break
        await asyncio.sleep(0.01)
    for _ in range(3):
        await session.feed(struct.pack("<320h", *([4000] * 320)))
    assert any(e.get("type") == "clear_audio" for e in socket.events)

    # Simulate server interrupted + tool call + user transcript
    await rt.queue.put(RealtimeInterrupted())
    await rt.queue.put(
        RealtimeTranscriptDelta(
            role="user",
            text="Main Rohan bol raha hoon, client escalation hai urgent, callback 9876543210.",
            final=True,
            language="hinglish",
        )
    )
    await rt.queue.put(
        RealtimeToolCall(
            calls=[
                {
                    "id": "tc-1",
                    "name": "take_message",
                    "args": {
                        "caller_name": "Rohan",
                        "reason": "Client escalation",
                        "message": "Call back regarding client escalation",
                        "urgency": "urgent",
                        "callback_number": "9876543210",
                        "language": "hinglish",
                    },
                }
            ]
        )
    )
    for _ in range(40):
        if rt.tool_responses:
            break
        await asyncio.sleep(0.01)
    assert rt.tool_responses[0]["response"]["ok"] is True

    await session.end("caller_finished")
    summaries = await reception_store.summaries()
    assert len(summaries) == 1
    s = summaries[0]["summary"]
    assert s["caller"] == "Rohan"
    assert s["language"] == "hinglish"
    assert s["reason_text"] == "Client escalation"
    assert s["urgency_level"] == "urgent"
    assert "promptly" in s["suggested_action"].lower()


async def test_cloud_unreachable_and_timeout_speak_fallback_and_never_stuck_thinking(isolated_rt: Path):
    class Socket:
        def __init__(self) -> None:
            self.events: list[dict[str, Any]] = []
            self.binary: list[bytes] = []

        async def send_json(self, event: dict[str, Any]) -> None:
            self.events.append(event)

        async def send_bytes(self, data: bytes) -> None:
            self.binary.append(data)

        async def close(self, code: int = 1000) -> None:
            pass

    # 1. Connect failure -> spoken fallback + real error + state returns to listening
    synth1 = StubSynthesis()
    rt_fail = FakeRealtimeSession(fail_on_start="DNS resolution failed: unreachable endpoint")
    s1 = CallSession(
        "en",
        "gemini-3.8-live",
        StubRecognition(),
        synth1,
        provider_id="gemini_live",
        realtime_session=rt_fail,
    )
    sock1 = Socket()
    await s1.connect(cast(WebSocket, sock1))
    for _ in range(40):
        if synth1.calls and s1.state == "listening":
            break
        await asyncio.sleep(0.01)
    assert synth1.calls and synth1.calls[0][0] == FALLBACK_MESSAGE_EN
    assert any(e.get("type") == "error" and "DNS resolution failed" in e.get("message", "") for e in sock1.events)
    assert s1.state == "listening"
    await s1.end("test_end")

    # 2. Slow/hung cloud turn -> timeout triggers spoken fallback and exits thinking
    synth2 = StubSynthesis()
    rt_hang = FakeRealtimeSession(hang_after_start=True)
    s2 = CallSession(
        "en",
        "gemini-3.8-live",
        StubRecognition(),
        synth2,
        provider_id="gemini_live",
        realtime_session=rt_hang,
        response_timeout_sec=0.15,
    )
    sock2 = Socket()
    await s2.connect(cast(WebSocket, sock2))
    await asyncio.sleep(0.05)
    await s2.set_state("thinking")
    for _ in range(40):
        if synth2.calls and s2.state == "listening":
            break
        await asyncio.sleep(0.05)
    assert synth2.calls and synth2.calls[0][0] == FALLBACK_MESSAGE_EN
    assert any(e.get("type") == "error" and "did not respond" in e.get("message", "") for e in sock2.events)
    assert s2.state != "thinking"
    await s2.end("test_end")

    # 3. Runtime stream error event -> immediate fallback
    synth3 = StubSynthesis()
    rt_err = FakeRealtimeSession()
    s3 = CallSession(
        "en",
        "gemini-3.8-live",
        StubRecognition(),
        synth3,
        provider_id="gemini_live",
        realtime_session=rt_err,
    )
    sock3 = Socket()
    await s3.connect(cast(WebSocket, sock3))
    await asyncio.sleep(0.05)
    await rt_err.queue.put(RealtimeError(code="503", message="Gemini Live 503 service unavailable"))
    for _ in range(40):
        if synth3.calls and s3.state == "listening":
            break
        await asyncio.sleep(0.02)
    assert synth3.calls and synth3.calls[0][0] == FALLBACK_MESSAGE_EN
    assert any(e.get("type") == "error" and "503" in e.get("message", "") for e in sock3.events)
    assert s3.state == "listening"
    await s3.end("test_end")
