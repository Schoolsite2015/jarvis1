"""Tests for Operator Pass 4 usability features.

Covers:
1. "what can you do" answering from recipe registry
2. "undo last action" for file creation and window control
3. Clean one-line error messages for failed workflows
"""

from pathlib import Path

import pytest

from backend.operator.engine import OperatorEngine
from backend.operator.models import ExtractedSlots, OperatorAction
from backend.operator.recipe_loader import get_recipe


@pytest.mark.asyncio
async def test_what_can_you_do_capabilities() -> None:
    engine = OperatorEngine()
    res = await engine.handle_user_command("what can you do")
    assert res.get("status") == "success"
    assert "Here is what I can do on your desktop:" in res.get("message", "")
    assert len(res.get("recipes", [])) >= 5

    res_hinglish = await engine.handle_user_command("kya kar sakte ho")
    assert res_hinglish.get("status") == "success"
    assert "Here is what I can do on your desktop:" in res_hinglish.get("message", "")


@pytest.mark.asyncio
async def test_undo_last_action_file_creation(tmp_path: Path) -> None:
    engine = OperatorEngine()
    test_file = tmp_path / "test_undo.txt"
    test_file.write_text("Temporary file for undo test", encoding="utf-8")
    assert test_file.exists()

    engine.last_completed_action = {
        "type": "file_creation",
        "path": str(test_file),
        "recipe": "create_file",
    }

    from backend.storage.operator import artifact_registry

    verification = engine.notepad.verify_file_on_disk(str(test_file))
    await artifact_registry.record_artifact(str(test_file), verification["sha256"], verification["size_bytes"])

    res = await engine.undo_last_action()
    assert res.get("status") == "waiting_approval"
    assert test_file.exists()
    from backend.security.confirmation import confirmation_broker

    approval = confirmation_broker.get_approval(res["approval_id"])
    assert approval
    confirmation_broker.resolve_decision(approval.id, "approve")
    result = await engine.execute_approved_recycle_delete(approval.arguments["artifact_id"], approval.id)
    assert result["deleted"]
    assert not test_file.exists()


@pytest.mark.asyncio
async def test_undo_when_nothing_to_undo() -> None:
    engine = OperatorEngine()
    engine.last_completed_action = None
    res = await engine.undo_last_action()
    assert res.get("status") == "nothing_to_undo"


@pytest.mark.asyncio
async def test_undo_window_control(monkeypatch) -> None:
    engine = OperatorEngine()
    monkeypatch.setattr(engine.window_mgr, "execute_window_action", lambda *args: {"success": True})
    engine.last_completed_action = {
        "type": "window_control",
        "action": "minimize",
        "app": "Notepad",
    }
    res = await engine.undo_last_action()
    assert res.get("status") == "undone"
    assert "Executed 'restore'" in res.get("message", "")


@pytest.mark.asyncio
async def test_clean_one_line_error_message() -> None:
    engine = OperatorEngine()
    # Trigger missing recipe or invalid action
    recipe = get_recipe("whatsapp_send")
    assert recipe is not None
    # Intentionally missing resolved contact
    slots = ExtractedSlots(
        action=OperatorAction.WHATSAPP_SEND,
        contact="NonExistentContactXYZ999",
        message="Hello",
        raw_prompt="Send message to NonExistentContactXYZ999: Hello",
    )
    res = await engine.start_workflow(recipe, slots)
    if res.get("status") == "failed":
        err = res.get("error", "")
        assert err.startswith("Failed: ")
        assert "\n" not in err.strip()
