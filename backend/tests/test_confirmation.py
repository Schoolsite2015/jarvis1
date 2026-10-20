"""Tests for Human Confirmation Broker (T2, T3, T4 gating, replay defense, TTL, trust grants)."""

import asyncio

import pytest

from backend.security.confirmation import (
    ApprovalStatus,
    ConfirmationBroker,
)
from backend.security.permissions import AutonomyLevel, PermissionTier


@pytest.fixture
def broker():
    return ConfirmationBroker(default_ttl=2.0)


@pytest.mark.asyncio
async def test_request_and_approve_flow(broker):
    """Normal flow: request approval -> submit approval -> consume approval."""
    req = broker.request_approval(
        tool_name="delete_file",
        tier=PermissionTier.T4,
        parameters={"path": "C:/test/file.txt"},
        preview="Delete file.txt",
        context={"caller": "test"},
    )
    assert req.status == ApprovalStatus.PENDING
    assert broker.has_valid_approval(req.id, "delete_file", {"path": "C:/test/file.txt"}) is False

    # Approve
    decided = broker.decide(req.id, approved=True, decided_by="user")
    assert decided is not None
    assert decided.status == ApprovalStatus.APPROVED
    assert broker.has_valid_approval(req.id, "delete_file", {"path": "C:/test/file.txt"}) is True

    # Consume approval
    consumed = broker.consume_approval(req.id, "delete_file", {"path": "C:/test/file.txt"})
    assert consumed is True

    # Replay defense: second consume must fail with PermissionError
    with pytest.raises(PermissionError, match="single-use replay attack blocked"):
        broker.consume_approval(req.id, "delete_file", {"path": "C:/test/file.txt"})
    assert broker.has_valid_approval(req.id, "delete_file", {"path": "C:/test/file.txt"}) is False


@pytest.mark.asyncio
async def test_denied_flow(broker):
    """Denying approval immediately marks status as DENIED and prevents execution."""
    req = broker.request_approval(
        tool_name="shell_exec",
        tier=PermissionTier.T4,
        parameters={"cmd": "whoami"},
        preview="Execute whoami",
    )
    decided = broker.decide(req.id, approved=False, decided_by="user")
    assert decided is not None
    assert decided.status == ApprovalStatus.DENIED
    assert broker.has_valid_approval(req.id, "shell_exec", {"cmd": "whoami"}) is False
    with pytest.raises(PermissionError, match="was DENIED"):
        broker.consume_approval(req.id, "shell_exec", {"cmd": "whoami"})


@pytest.mark.asyncio
async def test_argument_tampering_defense(broker):
    """Approval granted for one set of parameters CANNOT be used with altered parameters."""
    req = broker.request_approval(
        tool_name="file_write",
        tier=PermissionTier.T2,
        parameters={"path": "safe.txt", "content": "hello"},
        preview="Write safe.txt",
    )
    broker.decide(req.id, approved=True, decided_by="user")

    # Attempt to consume with modified arguments
    tampered_args = {"path": "safe.txt", "content": "malicious payload"}
    assert broker.has_valid_approval(req.id, "file_write", tampered_args) is False
    with pytest.raises(PermissionError, match="Argument hash mismatch"):
        broker.consume_approval(req.id, "file_write", tampered_args)

    # Original arguments still consume fine
    assert (
        broker.consume_approval(req.id, "file_write", {"path": "safe.txt", "content": "hello"})
        is True
    )


@pytest.mark.asyncio
async def test_approval_ttl_expiration(broker):
    """Approvals expire after TTL and cannot be approved or consumed."""
    short_broker = ConfirmationBroker(default_ttl=0.2)
    req = short_broker.request_approval(
        tool_name="delete_dir",
        tier=PermissionTier.T4,
        parameters={"dir": "C:/tmp"},
        preview="Delete tmp",
    )
    await asyncio.sleep(0.3)
    assert req.is_expired()
    # Deciding after expiration returns None
    assert short_broker.decide(req.id, approved=True) is None
    with pytest.raises(PermissionError, match="expired"):
        short_broker.consume_approval(req.id, "delete_dir", {"dir": "C:/tmp"})


@pytest.mark.asyncio
async def test_turbo_mode_cannot_bypass_t3_or_t4(broker):
    """Turbo autonomy level may bypass T2 for allowlisted scopes, but NEVER T3 or T4."""
    # Create trust grant for T2 file writing
    grant = broker.create_trust_grant(
        name="test_grant",
        allowed_tools=["file_write"],
        allowed_paths=["C:/sandbox"],
        max_tier=PermissionTier.T2,
        duration_seconds=60,
    )
    assert grant is not None

    # T2 with matching tool & path is permitted
    assert (
        broker.is_action_preapproved(
            "file_write", PermissionTier.T2, {"path": "C:/sandbox/test.txt"}, AutonomyLevel.TURBO
        )
        is True
    )

    # T2 with non-matching path is NOT preapproved
    assert (
        broker.is_action_preapproved(
            "file_write", PermissionTier.T2, {"path": "C:/Windows/system32"}, AutonomyLevel.TURBO
        )
        is False
    )

    # T3 (External side effects) is NEVER preapproved, even under Turbo
    assert (
        broker.is_action_preapproved(
            "send_email", PermissionTier.T3, {"recipient": "a@b.com"}, AutonomyLevel.TURBO
        )
        is False
    )

    # T4 (Destructive) is NEVER preapproved, even under Turbo
    assert (
        broker.is_action_preapproved(
            "delete_file", PermissionTier.T4, {"path": "C:/sandbox/test.txt"}, AutonomyLevel.TURBO
        )
        is False
    )
