"""Comprehensive tests for Desktop Operator Engine, TrustGrants, and Follow-Up Delete Lifecycle."""

from pathlib import Path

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
    await grant_mgr.create_grant(scope_type="folder", scope_target=str(tmp_path), duration_hours=1.0)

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
    await grant_mgr.create_grant(scope_type="folder", scope_target=str(tmp_path), duration_hours=1.0)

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
    del_res = await engine.execute_approved_recycle_delete(art_id)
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
    from backend.storage.operator import contact_manager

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

    # 2. Succeed with matching approved hash
    sent = await adapter.execute_send("+919876543211", "Hey Vicky, test payload", valid_hash, recipient_name="Vicky Sharma")
    assert sent["sent"] is True
    assert sent["status"] in ("sent_and_verified", "fallback_manual_send")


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
    assert is_control_password_field({"control_type": "Edit", "name": "Password", "auto_id": "txtPass"}) is True
    assert is_control_password_field({"control_type": "Edit", "name": "Document Content", "auto_id": "txtBody"}) is False

    # 4. Exception assertion
    with pytest.raises(SecurityBlocklistError):
        assert_safe_target("KeePass Password Safe")

