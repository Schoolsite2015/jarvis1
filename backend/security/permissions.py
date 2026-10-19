from enum import StrEnum

from pydantic import BaseModel


class PermissionTier(StrEnum):
    """JARVIS Permission Tiers from Master Prompt Section 3.1."""

    T0 = "T0"  # Read-only, harmless
    T1 = "T1"  # Low-risk local actions
    T2 = "T2"  # Modifies user data or local state
    T3 = "T3"  # External side effects (email, telephony, web post)
    T4 = "T4"  # Destructive or high-impact actions
    FORBIDDEN = "FORBIDDEN"  # Never allowed under any condition


class AutonomyLevel(StrEnum):
    """Autonomy operating modes."""

    ASK_EVERYTHING = "Ask-Everything"
    BALANCED = "Balanced"
    TURBO = "Turbo"


class PermissionDecision(BaseModel):
    """Evaluation result for an attempted action or tool call."""

    tier: PermissionTier
    allowed: bool
    requires_confirmation: bool
    reason: str
    preview_required: bool = False


class PermissionEngine:
    """Evaluates whether an action can execute given tier and autonomy level."""

    def evaluate(
        self,
        tier: PermissionTier,
        autonomy_level: AutonomyLevel,
        is_turbo_scoped: bool = False,
        is_kill_switch_active: bool = False,
    ) -> PermissionDecision:
        """Evaluate permission rules strictly according to Section 3."""
        if is_kill_switch_active:
            return PermissionDecision(
                tier=tier,
                allowed=False,
                requires_confirmation=False,
                reason="Global Kill Switch is ACTIVE. All operations are halted.",
            )

        if tier == PermissionTier.FORBIDDEN:
            return PermissionDecision(
                tier=tier,
                allowed=False,
                requires_confirmation=False,
                reason="Action is strictly FORBIDDEN by security policy.",
            )

        if tier == PermissionTier.T0:
            return PermissionDecision(
                tier=tier,
                allowed=True,
                requires_confirmation=False,
                reason="Tier 0 read-only actions are auto-allowed.",
            )

        if autonomy_level == AutonomyLevel.ASK_EVERYTHING:
            return PermissionDecision(
                tier=tier,
                allowed=True,
                requires_confirmation=True,
                reason="Ask-Everything mode requires explicit confirmation for all non-T0 actions.",
                preview_required=True,
            )

        if tier == PermissionTier.T1:
            return PermissionDecision(
                tier=tier,
                allowed=True,
                requires_confirmation=False,
                reason="Tier 1 low-risk local actions are auto-allowed in Balanced mode.",
            )

        if tier == PermissionTier.T2:
            if autonomy_level == AutonomyLevel.TURBO and is_turbo_scoped:
                return PermissionDecision(
                    tier=tier,
                    allowed=True,
                    requires_confirmation=False,
                    reason="Tier 2 auto-allowed under active, scoped Turbo session.",
                )
            return PermissionDecision(
                tier=tier,
                allowed=True,
                requires_confirmation=True,
                reason="Tier 2 state modification requires user preview and confirmation.",
                preview_required=True,
            )

        if tier in (PermissionTier.T3, PermissionTier.T4):
            # T3 & T4 ALWAYS require explicit confirmation, Turbo CANNOT bypass
            return PermissionDecision(
                tier=tier,
                allowed=True,
                requires_confirmation=True,
                reason=f"Tier {tier.value} actions always require explicit user confirmation.",
                preview_required=True,
            )

        return PermissionDecision(
            tier=tier,
            allowed=False,
            requires_confirmation=False,
            reason="Unknown permission state.",
        )
