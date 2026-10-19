"""Tests for permission tiers, autonomy levels, and kill switch rules."""

import pytest

from backend.security.permissions import (
    AutonomyLevel,
    PermissionEngine,
    PermissionTier,
)


@pytest.fixture
def engine():
    return PermissionEngine()


def test_t0_always_auto_allowed(engine: PermissionEngine):
    """T0 read-only actions must always be auto-allowed."""
    for level in AutonomyLevel:
        dec = engine.evaluate(PermissionTier.T0, level)
        assert dec.allowed is True
        assert dec.requires_confirmation is False


def test_t1_balanced_vs_ask_everything(engine: PermissionEngine):
    """T1 auto-allowed in Balanced, but requires confirmation in Ask-Everything."""
    dec_balanced = engine.evaluate(PermissionTier.T1, AutonomyLevel.BALANCED)
    assert dec_balanced.allowed is True
    assert dec_balanced.requires_confirmation is False

    dec_ask = engine.evaluate(PermissionTier.T1, AutonomyLevel.ASK_EVERYTHING)
    assert dec_ask.allowed is True
    assert dec_ask.requires_confirmation is True


def test_t2_confirmation_and_turbo_bypass(engine: PermissionEngine):
    """T2 requires confirmation in Balanced, but allows scoped execution in Turbo."""
    # Balanced mode
    dec_balanced = engine.evaluate(PermissionTier.T2, AutonomyLevel.BALANCED)
    assert dec_balanced.allowed is True
    assert dec_balanced.requires_confirmation is True

    # Turbo without scope
    dec_unscoped = engine.evaluate(
        PermissionTier.T2, AutonomyLevel.TURBO, is_turbo_scoped=False
    )
    assert dec_unscoped.requires_confirmation is True

    # Turbo with valid scope
    dec_scoped = engine.evaluate(
        PermissionTier.T2, AutonomyLevel.TURBO, is_turbo_scoped=True
    )
    assert dec_scoped.allowed is True
    assert dec_scoped.requires_confirmation is False


def test_t3_and_t4_never_bypassed_by_turbo(engine: PermissionEngine):
    """T3 (external) and T4 (destructive) must ALWAYS require confirmation even in Turbo."""
    for tier in (PermissionTier.T3, PermissionTier.T4):
        dec = engine.evaluate(tier, AutonomyLevel.TURBO, is_turbo_scoped=True)
        assert dec.allowed is True
        assert dec.requires_confirmation is True


def test_forbidden_never_allowed(engine: PermissionEngine):
    """FORBIDDEN actions must be strictly rejected under any autonomy level."""
    for level in AutonomyLevel:
        dec = engine.evaluate(PermissionTier.FORBIDDEN, level, is_turbo_scoped=True)
        assert dec.allowed is False
        assert dec.requires_confirmation is False
        assert "FORBIDDEN" in dec.reason


def test_kill_switch_halts_all(engine: PermissionEngine):
    """When kill switch is active, all operations are rejected immediately."""
    for tier in PermissionTier:
        dec = engine.evaluate(
            tier, AutonomyLevel.BALANCED, is_kill_switch_active=True
        )
        assert dec.allowed is False
        assert "Kill Switch" in dec.reason
