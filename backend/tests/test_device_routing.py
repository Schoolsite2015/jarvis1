"""Device isolation and real dispatch boundaries (OS/ASR effects mocked here)."""

import base64
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.api import websocket as ws
from backend.core.config import get_settings
from backend.operator.device_routing import DeviceRouter, device_router
from backend.operator.engine import OperatorEngine
from backend.voice.stt import stt_engine


@pytest.mark.parametrize(("text", "device", "prompt", "action"), [
    ("Hey JARVIS, open Chrome on my PC.", "pc", "open Chrome", "launch_app"),
    ("Open YouTube on my phone", "android", "Open YouTube", "launch_app"),
    ("JARVIS, phone pe Instagram kholo", "android", "Instagram kholo", "launch_app"),
    ("जार्विस, मेरे फोन पर यूट्यूब खोलो", "android", "यूट्यूब खोलो", "launch_app"),
    ("Scroll down on my phone.", "android", "Scroll down", "scroll"),
    ("Go back on my phone", "android", "Go back", "navigate_back"),
    ("Open Settings on my phone", "android", "Open Settings", "launch_app"),
    ('Type "open Chrome on my phone"', "pc", 'Type "open Chrome on my phone"', "legacy_pc"),
])
def test_device_intents(text, device, prompt, action):
    plan = DeviceRouter().plan(text)
    assert (plan.device, plan.prompt, plan.action) == (device, prompt, action)


def test_context_expiry_and_connection_isolation(monkeypatch):
    now = 100.0
    monkeypatch.setattr("backend.operator.device_routing.time.monotonic", lambda: now)
    router = DeviceRouter()
    router.plan("open YouTube on my phone", "a")
    assert router.plan("scroll down", "a").device == "android"
    assert router.plan("scroll down", "b").device == "pc"
    assert router.plan("What time is it?", "a").device == "pc"
    now += 301
    assert router.plan("scroll down", "a").device == "pc"


@pytest.mark.parametrize("text", [
    "open Chrome on my PC and on my phone",
    "send the message open Chrome on my phone",
])
def test_uncertain_device_requires_clarification(text):
    assert DeviceRouter().plan(text).question


@pytest.mark.parametrize("text", ["Stop everything.", "JARVIS, stop", "जार्विस सब रोक दो"])
def test_owner_stop_is_explicit(text):
    assert DeviceRouter().plan(text).action == "stop"
    assert DeviceRouter().plan('Type "stop everything"').action != "stop"


@pytest.mark.asyncio
async def test_engine_never_executes_phone_request_on_pc(monkeypatch):
    engine = OperatorEngine()
    execute = AsyncMock(side_effect=AssertionError("wrong device"))
    monkeypatch.setattr(engine, "_handle_user_command", execute)
    task_id = uuid.uuid4().hex
    context = uuid.uuid4().hex
    first = await engine.handle_user_command("Open YouTube on my phone", task_id, device_context=context)
    replay = await engine.handle_user_command("Open YouTube on my phone", task_id, device_context=context)
    followup = await engine.handle_user_command("scroll down", device_context=context)
    assert first["device"] == "android" and first["status"] == "permission_required"
    assert replay["duplicate"] and followup["device"] == "android"
    execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_engine_pc_route_executes_once(monkeypatch):
    engine = OperatorEngine()
    execute = AsyncMock(return_value={"status": "completed", "verified": True})
    monkeypatch.setattr(engine, "_handle_user_command", execute)
    task_id = uuid.uuid4().hex
    context = uuid.uuid4().hex
    first = await engine.handle_user_command("open Chrome on my PC", task_id, device_context=context)
    replay = await engine.handle_user_command("open Chrome on my PC", task_id, device_context=context)
    assert first["device"] == "pc" and replay["duplicate"]
    execute.assert_awaited_once_with("open Chrome")


@pytest.mark.asyncio
async def test_unsupported_ui_navigation_cannot_fall_through_to_chat(monkeypatch):
    engine = OperatorEngine()
    execute = AsyncMock(side_effect=AssertionError("unsupported command executed"))
    monkeypatch.setattr(engine, "_handle_user_command", execute)
    result = await engine.handle_user_command("scroll down on my PC")
    assert result["status"] == "unsupported" and "not implemented" in result["message"]
    execute.assert_not_awaited()


@pytest.fixture
def dispatch_io(monkeypatch):
    monkeypatch.setattr(get_settings().security, "kill_switch_active", False)
    send, broadcast = AsyncMock(), AsyncMock()
    monkeypatch.setattr(ws.ws_manager, "send_json", send)
    monkeypatch.setattr(ws.ws_manager, "broadcast", broadcast)
    monkeypatch.setattr(ws, "synthesize_and_broadcast_sentence", AsyncMock())
    return MagicMock(), send, broadcast


@pytest.mark.asyncio
async def test_voice_transcript_has_same_task_id_and_no_wrong_device_action(monkeypatch, dispatch_io):
    socket, send, _ = dispatch_io
    execute = AsyncMock(side_effect=AssertionError("phone request reached PC executor"))
    monkeypatch.setattr("backend.operator.engine.operator_engine._handle_user_command", execute)
    monkeypatch.setattr(stt_engine, "transcribe_bytes", AsyncMock(return_value={"text": "Open YouTube on my phone"}))
    await ws.process_voice_audio(socket, base64.b64encode(b"test audio").decode(), "en")
    messages = [call.args[1] for call in send.await_args_list]
    transcript = next(m for m in messages if m["type"] == "voice_transcript")
    result = next(m["result"] for m in messages if m["type"] == "operator_command_result")
    assert result["task_id"] == transcript["task_id"] and transcript["task_id"]
    assert result["device"] == "android" and result["status"] == "permission_required"
    execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_voice_stop_cancels_tools_and_speech(monkeypatch, dispatch_io):
    socket, _, broadcast = dispatch_io
    stop = AsyncMock()
    tools = AsyncMock()
    monkeypatch.setattr("backend.operator.engine.operator_engine.stop_all", stop)
    monkeypatch.setattr(ws, "stop_command_tasks", tools)
    await ws._dispatch_user_turn(socket, "JARVIS, stop everything", uuid.uuid4().hex)
    assert get_settings().security.kill_switch_active
    stop.assert_awaited_once()
    tools.assert_awaited_once()
    assert any(call.args[0].get("type") == "kill_switch_state" for call in broadcast.await_args_list)


@pytest.mark.asyncio
async def test_ws_replay_reports_duplicate_without_reentering_router(monkeypatch, dispatch_io):
    socket, send, _ = dispatch_io
    dispatch = AsyncMock()
    monkeypatch.setattr(ws, "_dispatch_user_turn", dispatch)
    task_id = uuid.uuid4().hex
    await ws.dispatch_user_turn(socket, "open Chrome on my PC", task_id)
    await ws.dispatch_user_turn(socket, "open Chrome on my PC", task_id)
    dispatch.assert_awaited_once()
    assert send.await_args.args[1]["result"]["duplicate"]


def test_context_cache_is_bounded():
    router = DeviceRouter()
    for index in range(200):
        router.plan("open YouTube on my phone", str(index))
    assert len(router.contexts) == 128


@pytest.fixture(autouse=True)
def reset_router():
    device_router.contexts.clear()
    yield
    device_router.contexts.clear()
