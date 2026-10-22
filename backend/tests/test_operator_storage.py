"""Tests for Desktop Operator storage managers: Artifacts, Contacts, TrustGrants, WhatsAppTracker."""

import os
from pathlib import Path

import pytest

from backend.storage.database import DatabaseManager
from backend.storage.operator import (
    ArtifactRegistry,
    ContactManager,
    TrustGrantManager,
    WhatsAppTracker,
)


@pytest.fixture
def temp_db(tmp_path: Path) -> DatabaseManager:
    """Fixture providing an isolated SQLite database instance."""
    db_file = tmp_path / "jarvis_operator_test.db"
    return DatabaseManager(db_file)


@pytest.mark.asyncio
async def test_artifact_registry_lifecycle(temp_db: DatabaseManager, tmp_path: Path):
    registry = ArtifactRegistry(db_manager=temp_db)
    test_file = tmp_path / "test_artifact.txt"
    test_file.write_text("Hello JARVIS Operator", encoding="utf-8")

    art = await registry.record_artifact(
        path=str(test_file),
        sha256_hash="dummy_hash_12345",
        size_bytes=len("Hello JARVIS Operator"),
        workflow_id="wf-test-1",
        recipe_name="notepad_write_save",
        meta={"source": "test"},
    )

    assert art.id.startswith("art-")
    assert art.status == "active"
    assert art.size_bytes == 21

    # Fetch by ID
    fetched = await registry.get_by_id(art.id)
    assert fetched is not None
    assert fetched.canonical_path == os.path.realpath(str(test_file))

    # Fetch by canonical path
    by_path = await registry.find_by_canonical_path(str(test_file))
    assert by_path is not None
    assert by_path.id == art.id

    # Resolve recent
    recent = await registry.resolve_recent(limit=5)
    assert any(a.id == art.id for a in recent)

    # Update status to pending_delete
    updated = await registry.update_status(art.id, "pending_delete")
    assert updated is True
    check = await registry.get_by_id(art.id)
    assert check is not None
    assert check.status == "pending_delete"


@pytest.mark.asyncio
async def test_contact_manager_resolution(temp_db: DatabaseManager):
    mgr = ContactManager(db_manager=temp_db)
    # Add contact with aliases
    contact = await mgr.add_contact(
        name="Rahul Verma",
        phone_e164="+919876543210",
        aliases=["rahul", "bhai", "champ"],
        notes="Best friend from college",
    )
    assert contact.name == "Rahul Verma"

    # 1. Resolve by exact name
    r1 = await mgr.resolve_contact("Rahul Verma")
    assert r1 is not None and r1.id == contact.id

    # 2. Resolve by alias (Hinglish/nickname)
    r2 = await mgr.resolve_contact("bhai")
    assert r2 is not None and r2.id == contact.id

    # 3. Resolve by partial name
    r3 = await mgr.resolve_contact("rahul")
    assert r3 is not None and r3.id == contact.id

    # 4. Resolve by phone number
    r4 = await mgr.resolve_contact("+919876543210")
    assert r4 is not None and r4.id == contact.id

    # 5. Non-existent returns None
    assert await mgr.resolve_contact("unknown_person") is None

    # Delete contact
    await mgr.delete_contact(contact.id)
    assert await mgr.get_contact(contact.id) is None


@pytest.mark.asyncio
async def test_trust_grant_scoping_and_expiry(temp_db: DatabaseManager, tmp_path: Path):
    mgr = TrustGrantManager(db_manager=temp_db)
    test_folder = tmp_path / "SafeDesktop"
    test_folder.mkdir()

    grant = await mgr.create_grant(
        scope_type="folder",
        scope_target=str(test_folder),
        duration_hours=1.0,
        max_tier="T2",
    )
    assert grant.id.startswith("grant-")
    assert grant.is_revoked is False

    # Target inside granted folder
    child_file = test_folder / "notes.txt"
    assert await mgr.is_trusted("folder", str(child_file), required_tier="T1") is True
    assert await mgr.is_trusted("folder", str(child_file), required_tier="T2") is True

    # Invariant: T3 and T4 can NEVER be trusted
    assert await mgr.is_trusted("folder", str(child_file), required_tier="T3") is False
    assert await mgr.is_trusted("folder", str(child_file), required_tier="T4") is False

    # Target outside folder is not trusted
    outside = tmp_path / "other" / "file.txt"
    assert await mgr.is_trusted("folder", str(outside), required_tier="T2") is False

    # Revoke grant
    await mgr.revoke_grant(grant.id)
    assert await mgr.is_trusted("folder", str(child_file), required_tier="T2") is False


@pytest.mark.asyncio
async def test_whatsapp_tracker_rate_limiting(temp_db: DatabaseManager):
    tracker = WhatsAppTracker(db_manager=temp_db)
    info = await tracker.get_rate_limit_info(hourly_limit=2, daily_limit=5)
    assert info.hourly_limit == 2

    # Record message
    await tracker.record_send("Rahul", "+919876543210", "hash_msg_1")
    info2 = await tracker.get_rate_limit_info(hourly_limit=2, daily_limit=5)
    assert info2.hourly_count >= 1
