"""Comprehensive tests for Desktop Operator Engine, TrustGrants, and Follow-Up Delete Lifecycle."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.operator.engine import OperatorEngine
from backend.operator.models import ExtractedSlots, OperatorAction
from backend.storage.database import db
from backend.storage.operator import (
    ArtifactRegistry,
    TrustGrantManager,
)


@pytest.fixture(autouse=True)
def init_storage():
    with db.get_connection():
        pass
    yield


@pytest.mark.asyncio
async def test_engine_clarification_on_missing_slots():
    engine = OperatorEngine()
    # Missing WhatsApp message
    res = await engine.handle_user_command("Send WhatsApp message to Rahul")
    assert res["status"] == "clarification_needed"
    assert "message" in res["missing_slots"]
    assert "What message" in res["question"]


@pytest.mark.asyncio
async def test_engine_create_file_with_trust_grant(tmp_path: Path):
    engine = OperatorEngine()
    # Grant trust for temp directory
    grant_mgr = TrustGrantManager()
    await grant_mgr.create_grant(
        scope_type="folder", scope_target=str(tmp_path), duration_hours=1.0
    )

    # Execute create_file
    slots = ExtractedSlots(
        action=OperatorAction.CREATE_FILE,
        file_name="auto_generated.txt",
        folder=str(tmp_path),
        content="Automated JARVIS execution under Turbo+ grant",
    )
    from backend.operator.recipe_loader import get_recipe

    rec = get_recipe("create_file")
    assert rec is not None

    res = await engine.start_workflow(rec, slots)
    assert res["status"] == "completed"
    assert len(res["results"]) == 2

    # Verify file exists on disk
    created_file = tmp_path / "auto_generated.txt"
    assert created_file.exists()
    assert "Automated JARVIS execution" in created_file.read_text(encoding="utf-8")

    # Verify recorded in artifact registry
    registry = ArtifactRegistry()
    art = await registry.find_by_canonical_path(str(created_file))
    assert art is not None
    assert art.recipe_name == "create_file"


@pytest.mark.asyncio
async def test_engine_follow_up_and_recycle_delete(tmp_path: Path):
    """End-to-end test of the 'check later, then ask before deleting' scenario."""
    engine = OperatorEngine()
    # Grant trust for creation
    grant_mgr = TrustGrantManager()
    await grant_mgr.create_grant(
        scope_type="folder", scope_target=str(tmp_path), duration_hours=1.0
    )

    # 1. Start reminder_follow_up_delete workflow
    from backend.operator.recipe_loader import get_recipe

    rec = get_recipe("reminder_follow_up_delete")
    assert rec is not None

    slots = ExtractedSlots(
        action=OperatorAction.REMINDER_FOLLOW_UP_DELETE,
        file_name="temp_review.txt",
        folder=str(tmp_path),
        content="Review this draft carefully before deleting.",
        time_expr="10 minutes",
    )

    res = await engine.start_workflow(rec, slots)
    assert res["status"] == "waiting_user"
    run_id = res["run_id"]
    art_id = res["artifact_id"]
    assert art_id is not None

    target_file = tmp_path / "temp_review.txt"
    assert target_file.exists()

    # 2. User says 'done checking' / 'ho gaya' -> prompts T4 approval
    prompt_res = await engine.handle_user_done_and_request_delete(run_id)
    assert prompt_res["status"] == "waiting_approval"
    assert prompt_res["tier"] == "T4"
    assert "Delete file 'temp_review.txt'" in prompt_res["prompt"]
    assert prompt_res["artifact_id"] == art_id

    # 3. Upon approval -> move file to Recycle Bin with safety snapshot
    from backend.security.confirmation import confirmation_broker

    confirmation_broker.resolve_decision(prompt_res["approval_id"], "approve")
    del_res = await engine.execute_approved_recycle_delete(art_id, prompt_res["approval_id"])
    assert del_res["deleted"] is True
    assert del_res["verified_gone"] is True

    # 4. Verify original file is gone
    assert not target_file.exists()

    # 5. Verify artifact registry status updated
    registry = ArtifactRegistry()
    art = await registry.get_by_id(art_id)
    assert art is not None
    assert art.status == "deleted"
    assert art.snapshot_path is not None


@pytest.mark.asyncio
async def test_whatsapp_requires_t3_and_verifies_hash():
    """Verify WhatsApp sends are strictly T3 and require exact approved hash match."""
    from backend.operator.adapters.whatsapp import WhatsAppAdapter, WhatsAppAdapterError
    from backend.storage.database import db
    from backend.storage.operator import contact_manager

    # Clear rate limit logs for deterministic unit test
    await db.execute_query("DELETE FROM whatsapp_usage_log;")

    # Add test contact
    await contact_manager.add_contact(
        name="Vicky Sharma",
        phone_e164="+919876543211",
        aliases=["vicky"],
    )

    adapter = WhatsAppAdapter()
    prep = await adapter.prepare_send("vicky", "Hey Vicky, test payload")
    assert prep["can_send"] is True
    assert prep["phone_e164"] == "+919876543211"
    valid_hash = prep["message_hash"]

    # 1. Reject execution if hash does not match (tampered text)
    with pytest.raises(WhatsAppAdapterError, match="hash does not match"):
        await adapter.execute_send("+919876543211", "Different text", "fake_hash_123")

    # Validate the approved hash without inspecting or sending through the real desktop.
    uia = MagicMock()
    uia.findwindows.find_elements.side_effect = RuntimeError("UIA unavailable in isolated unit test")
    with patch.dict("sys.modules", {"pywinauto": uia, "pywinauto.keyboard": MagicMock()}):
        sent = await adapter.execute_send(
            "+919876543211", "Hey Vicky, test payload", valid_hash, recipient_name="Vicky Sharma"
        )
    assert sent["status"] in ("sent and verified", "sent, not verified", "not sent")
    assert sent["message_hash"] == valid_hash
    assert "manual send needed" in sent["verification_note"] or sent["status"] == "sent and verified"


def test_security_blocklist_refusals():
    """Verify that targeting password managers or sensitive system dialogs is refused."""
    from backend.operator.adapters.secure_blocklist import (
        SecurityBlocklistError,
        assert_safe_target,
        is_control_password_field,
        is_window_blocked,
    )

    # 1. Blocked window titles
    assert is_window_blocked("Bitwarden - My Vault") is True
    assert is_window_blocked("KeePass Password Safe") is True
    assert is_window_blocked("User Account Control") is True
    assert is_window_blocked("Windows Security") is True
    assert is_window_blocked("Notepad - Document 1") is False

    # 2. Blocked processes
    assert is_window_blocked("random title", process_name="bitwarden.exe") is True
    assert is_window_blocked("random title", process_name="keepass.exe") is True
    assert is_window_blocked("random title", process_name="notepad.exe") is False

    # 3. Blocked password fields
    assert (
        is_control_password_field(
            {"control_type": "Edit", "name": "Password", "auto_id": "txtPass"}
        )
        is True
    )
    assert (
        is_control_password_field(
            {"control_type": "Edit", "name": "Document Content", "auto_id": "txtBody"}
        )
        is False
    )

    # 4. Exception assertion
    with pytest.raises(SecurityBlocklistError):
        assert_safe_target("KeePass Password Safe")


@pytest.mark.asyncio
async def test_window_close_unsaved_changes_requires_t4_confirmation():
    """Verify closing a window with unsaved changes requires explicit T4 human confirmation."""
    from unittest.mock import MagicMock

    from backend.operator.adapters.window_manager import WindowManagerAdapter
    from backend.operator.recipe_loader import get_recipe
    from backend.security.confirmation import confirmation_broker

    wm = WindowManagerAdapter()

    # 1. Test has_unsaved_changes detection
    dirty_win = MagicMock()
    dirty_win.window_text.return_value = "*Untitled - Notepad"
    dirty_win.children.return_value = []
    assert wm.has_unsaved_changes(dirty_win) is True

    clean_win = MagicMock()
    clean_win.window_text.return_value = "Untitled - Notepad"
    clean_win.children.return_value = []
    assert wm.has_unsaved_changes(clean_win) is False

    dirty_dialog_win = MagicMock()
    dirty_dialog_win.window_text.return_value = "Notepad"
    child_prompt = MagicMock()
    child_prompt.window_text.return_value = "Do you want to save changes to Untitled?"
    dirty_dialog_win.children.return_value = [child_prompt]
    assert wm.has_unsaved_changes(dirty_dialog_win) is True

    # 2. Test engine elevation to T4 when closing window with unsaved changes
    engine = OperatorEngine()
    engine.window_mgr = MagicMock(spec=WindowManagerAdapter)
    engine.window_mgr._backend = "uia"
    engine.window_mgr.find_window_by_app_or_title.return_value = dirty_win
    engine.window_mgr.has_unsaved_changes.return_value = True

    recipe = get_recipe("window_control")
    assert recipe is not None

    slots = ExtractedSlots(
        action=OperatorAction.WINDOW_CONTROL,
        window_action="close",
        app="Notepad",
        raw_prompt="close Notepad",
    )

    res = await engine.start_workflow(recipe, slots)
    assert res["status"] == "waiting_approval"
    assert res["tier"] == "T4", "Closing a dirty window must be promoted to T4"
    assert "unsaved changes" in res["preview"].lower()
    assert "T4 (Destructive Local Action" in res["preview"]
    assert "approval_id" in res

    # 3. Verify execution without approval raises safety refusal
    run_state = MagicMock()
    run_state.status = "waiting_approval"
    with pytest.raises(
        RuntimeError, match="Closing window '.*' with unsaved changes requires explicit T4"
    ):
        await engine._run_step_tool(
            "operator_window_action",
            {"window_action": "close", "app": "Notepad"},
            run_state,
        )

    # 4. Approving ticket allows execution
    app_id = res["approval_id"]
    confirmation_broker.decide(app_id, approved=True, decided_by="test_user")
    run_state.status = "approved"
    engine.window_mgr.execute_window_action.return_value = {
        "success": True,
        "action": "close",
        "window": "*Untitled - Notepad",
    }
    step_res = await engine._run_step_tool(
        "operator_window_action",
        {"window_action": "close", "app": "Notepad"},
        run_state,
    )
    assert step_res["success"] is True
    assert step_res["action"] == "close"


@pytest.mark.asyncio
async def test_operator_clarification_resolution_multi_turn():
    """Verify missing slots trigger clarification and user follow-up answer resumes workflow."""
    engine = OperatorEngine()
    slots = ExtractedSlots(
        action=OperatorAction.NOTEPAD_WRITE_SAVE,
        content="Meeting Notes from today",
        folder="Desktop",
        missing_slots=["file_name"],
        clarification_question="What should I name the file in Notepad?",
        raw_prompt="write Meeting Notes from today and save on desktop",
    )
    engine.pending_clarification = {
        "slots": slots,
        "missing_slots": ["file_name"],
        "raw_prompt": slots.raw_prompt,
    }
    assert engine.has_pending_clarification() is True

    # User replies 'hello.txt'
    res = await engine.resolve_clarification("hello.txt")
    assert engine.has_pending_clarification() is False
    assert res["status"] == "waiting_approval"
    assert res["recipe"] == "notepad_write_save"
    assert "hello.txt" in res["preview"]
    assert "approval_id" in res


@pytest.mark.asyncio
async def test_operator_raw_phone_number_resolution():
    """Verify raw digits phone number resolves as valid WhatsApp recipient."""
    engine = OperatorEngine()
    slots = {"contact": "9151326513"}
    run_state = MagicMock()
    res = await engine._run_step_tool("operator_resolve_contact", slots, run_state)
    assert res["exists"] is True
    assert res["phone"] == "+9151326513"
    assert slots["resolved_phone"] == "+9151326513"


@pytest.mark.asyncio
async def test_operator_launch_app_allowlist_resolution(monkeypatch: pytest.MonkeyPatch):
    """Verify application launch validates executable against real path and does not throw FileNotFoundError."""
    from unittest.mock import MagicMock

    mock_popen = MagicMock()
    monkeypatch.setattr("subprocess.Popen", mock_popen)
    monkeypatch.setattr("backend.tools.application_launcher.running_app_processes", lambda *args: [4321])
    monkeypatch.setattr("backend.tools.application_launcher.observe_application", AsyncMock(side_effect=[([], []), ([4321], [123])]))

    engine = OperatorEngine()
    slots = {"app": "Chrome", "url": "https://www.youtube.com"}
    run_state = MagicMock()
    res = await engine._run_step_tool("operator_launch_app", slots, run_state)
    assert res["launched"] is True
    assert "chrome" in res["executable"].lower()
    assert res["url"] == "https://www.youtube.com"
    assert mock_popen.called


@pytest.mark.asyncio
async def test_operator_launch_spotify_song(monkeypatch: pytest.MonkeyPatch):
    """Verify Spotify launch triggers URI search for designated song."""
    from unittest.mock import MagicMock

    mock_startfile = MagicMock()
    monkeypatch.setattr("os.startfile", mock_startfile)
    monkeypatch.setattr("backend.tools.application_launcher.running_app_processes", lambda *args: [4321])

    engine = OperatorEngine()
    slots = {"app": "Spotify", "message": "husn"}
    run_state = MagicMock()
    step_res = await engine._run_step_tool(
        "operator_launch_app",
        slots,
        run_state,
    )
    assert step_res["launched"] is True
    assert step_res["app"] == "Spotify"
    assert step_res["uri"] == "spotify:search:husn"
    mock_startfile.assert_called_once_with("spotify:search:husn")


@pytest.mark.asyncio
async def test_whatsapp_multitoken_contact_pre_resolves_and_rejects_missing_allowlist():
    """Verify 'open whatsapp and text <multi-word contact>- <msg>' resolves contact & validates allowlist before T3 card."""
    from backend.storage.operator import contact_manager

    engine = OperatorEngine()
    await contact_manager.add_contact(
        name="Papa Badmosh",
        phone_e164="+919999000111",
        aliases=["papa badmosh"],
    )

    ok_res = await engine.handle_user_command("open whatsapp and text papa badmosh- kya ho rha?")
    assert ok_res["status"] == "waiting_approval"
    assert ok_res["tier"] == "T3"
    assert ok_res["recipe"] == "whatsapp_send"
    assert "Papa Badmosh" in ok_res["preview"]
    assert "+919999000111" in ok_res["preview"]
    assert "kya ho rha?" in ok_res["preview"]

    miss_res = await engine.handle_user_command("open whatsapp and text unknown friend- hello there")
    assert miss_res["status"] == "failed"
    assert miss_res["recipe"] == "whatsapp_send"
    assert "unknown friend" in miss_res["error"]
    assert "not found in contacts allowlist" in miss_res["error"]
    assert "approval_id" not in miss_res
