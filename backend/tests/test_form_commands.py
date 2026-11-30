"""Normal command dispatch tests; mocked transport/voice synthesis, no fake browser acceptance."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.api import websocket as api
from backend.forms.commands import form_command
from backend.voice.stt import stt_engine


@pytest.mark.parametrize("text", ["JARVIS, open this website https://www.selenium.dev/selenium/web/web-form.html and fill my application form.", "complete my registration https://www.selenium.dev/selenium/web/web-form.html"])
def test_normal_intent_carries_only_url_and_opaque_request(text):
    result = form_command(text, "owned-turn")
    assert result and result[1]["output"]["state"] == "ready"
    assert result[1]["output"]["url"].endswith("/web-form.html")
    assert "Form Review workspace" not in result[0]
    assert result == form_command(text, "owned-turn")


@pytest.mark.parametrize("text", ["https://example.org/form?private=1234", "my Aadhaar is 1234 5678 9123", "http://example.org/form"])
def test_waiting_url_rejects_private_or_unsafe_reply_without_model(text):
    result = form_command(text, "follow-up", awaiting_url=True)
    assert result and result[1]["output"]["state"] == "awaiting_url"
    assert "1234" not in str(result)


@pytest.mark.parametrize("text", ["stop", "Jarvis, emergency stop", "cancel all"])
def test_global_stop_remains_available_while_waiting_for_url(text):
    assert form_command(text, "stop", awaiting_url=True) is None


def test_unrelated_commands_and_url_do_not_start_unsolicited_form():
    assert form_command("open calculator", "other") is None
    assert form_command("https://example.org/form", "other") is None
    assert form_command("open calculator on my PC", "other", awaiting_url=True) is None
    assert form_command("open WhatsApp on my phone", "other", awaiting_url=True) is None
    cancelled = form_command("Cancel form filling", "cancel")
    assert cancelled and cancelled[1]["output"]["state"] == "close"


@pytest.fixture
def dispatcher(monkeypatch):
    targeted, broadcast = AsyncMock(), AsyncMock()
    monkeypatch.setattr(api.ws_manager, "send_json", targeted)
    monkeypatch.setattr(api.ws_manager, "broadcast", broadcast)
    manager = AsyncMock()
    manager.get_or_create_default_conversation.return_value = {"id": "owned-test"}
    monkeypatch.setattr(api, "conversation_manager", manager)
    monkeypatch.setattr(api, "conversation_history", [])
    monkeypatch.setattr(api, "synthesize_and_broadcast_sentence", AsyncMock())
    return SimpleNamespace(scope={}), targeted, broadcast, manager


@pytest.mark.asyncio
async def test_ordinary_dispatch_and_followup_are_requester_bound_and_private(dispatcher):
    ws, targeted, broadcast, manager = dispatcher
    await api._dispatch_user_turn(ws, "Jarvis, fill my application form", "request")
    assert ws.scope["jarvis_form_waiting_url"]
    await api._dispatch_user_turn(ws, "https://www.selenium.dev/selenium/web/web-form.html", "link")
    assert not ws.scope["jarvis_form_waiting_url"]
    delivered = [call.args[1] for call in targeted.await_args_list if call.args[1]["type"] == "tool_result"]
    assert [item["result"]["output"]["state"] for item in delivered] == ["awaiting_url", "ready"]
    assert not any(call.args[0]["type"] == "tool_result" for call in broadcast.await_args_list)
    assert all("https://" not in str(call) for call in manager.add_message.await_args_list)
    await api._dispatch_user_turn(ws, "cancel form filling", "cancel")
    assert targeted.await_args_list[-1].args[1]["result"]["output"]["state"] == "close"
    await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_voice_transcript_uses_same_dispatcher_without_browser_actions_before_approval(dispatcher, monkeypatch):
    ws, targeted, _, _ = dispatcher
    monkeypatch.setattr(stt_engine, "transcribe_bytes", AsyncMock(return_value={"text": "Jarvis, fill my application form"}))
    await api.process_voice_audio(ws, "YQ==", "en")
    assert any(call.args[1]["type"] == "voice_transcript" for call in targeted.await_args_list)
    assert any(call.args[1].get("result", {}).get("output", {}).get("state") == "awaiting_url" for call in targeted.await_args_list)
    assert ws.scope["jarvis_form_waiting_url"]
    await asyncio.sleep(0)
