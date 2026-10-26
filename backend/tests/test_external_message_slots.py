"""Pure parsing/mocked-model safety checks; no messages or apps are dispatched."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from backend.brain.ollama import ollama_provider
from backend.brain.router import model_router
from backend.operator.models import OperatorAction
from backend.operator.slots import extract_slots_hybrid


@pytest.fixture
def model(monkeypatch):
    chat = AsyncMock(return_value=SimpleNamespace(content=json.dumps({
        "action": "whatsapp_send", "contact": "Invented recipient", "message": "Invented content"})))
    monkeypatch.setattr(ollama_provider, "is_reachable", AsyncMock(return_value=True))
    monkeypatch.setattr(ollama_provider, "chat", chat)
    return chat


async def test_missing_message_cannot_be_filled_by_a_model(model):
    slots = await extract_slots_hybrid("Send WhatsApp message to Rahul")
    assert slots.action == OperatorAction.WHATSAPP_SEND
    assert slots.contact == "Rahul"
    assert not slots.message
    assert slots.missing_slots == ["message"]
    model.assert_not_called()


async def test_explicit_message_is_not_rewritten_by_a_model(model):
    slots = await extract_slots_hybrid("Send Rahul a message saying I will arrive at 5.")
    assert slots.contact == "Rahul" and slots.message == "I will arrive at 5."
    model.assert_not_called()


@pytest.mark.parametrize("command", ["Open WhatsApp", "hey, open whatsapp", "WhatsApp kholo", "Launch WhatsApp please"])
async def test_launch_only_never_becomes_send_or_requires_recipient(command, model):
    slots = await extract_slots_hybrid(command)
    assert slots.action == OperatorAction.OPEN_APP
    assert slots.app == "WhatsApp" and not slots.missing_slots
    model.assert_not_called()


async def test_general_request_cannot_be_escalated_to_model_invented_external_send(model):
    slots = await extract_slots_hybrid("Organize my afternoon")
    assert slots.action == OperatorAction.GENERAL_COMMAND
    assert slots.message is None and slots.contact is None


async def test_slot_fallback_uses_the_selected_tool_model(model, monkeypatch):
    monkeypatch.setattr(model_router, "get_model_for_role", lambda role: "selected-tool-model:1")
    model.return_value = SimpleNamespace(content='{"action":"general_command"}')
    await extract_slots_hybrid("Organize my afternoon")
    assert model.call_args.kwargs["model"] == "selected-tool-model:1"


async def test_policy_blocked_model_cannot_interpret_actions(model):
    slots = await extract_slots_hybrid("Organize my afternoon", model="dolphin3:8b")
    assert slots.action == OperatorAction.GENERAL_COMMAND
    model.assert_not_called()


async def test_recipient_clarification_cannot_skip_missing_message(monkeypatch, model):
    from backend.operator.engine import OperatorEngine

    approval = Mock(side_effect=AssertionError("Incomplete message must not reach approval"))
    monkeypatch.setattr("backend.operator.engine.confirmation_broker.request_confirmation", approval)
    engine = OperatorEngine()
    first = await engine.handle_user_command("Send a WhatsApp message")
    assert first["status"] == "clarification_needed"
    assert first["missing_slots"] == ["contact"]
    second = await engine.resolve_clarification("Rahul")
    assert second["status"] == "clarification_needed"
    assert second["missing_slots"] == ["message"]
    approval.assert_not_called()
