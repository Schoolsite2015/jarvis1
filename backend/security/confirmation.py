"""Centralized, cryptographic single-use confirmation broker for T2, T3, and T4 actions."""

import asyncio
import hashlib
import json
import time
import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.core.logging import get_logger
from backend.security.permissions import PermissionTier

logger = get_logger("security.confirmation")


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    EXPIRED = "expired"
    CONSUMED = "consumed"


def canonicalize_arguments(args: dict[str, Any] | Any) -> str:
    """Canonicalize dictionary arguments into deterministic JSON representation."""
    if not isinstance(args, dict):
        args = {"_raw": str(args)}
    return json.dumps(args, sort_keys=True, separators=(",", ":"), default=str)


def compute_args_hash(args: dict[str, Any] | Any) -> str:
    """Compute SHA-256 hash of canonicalized arguments."""
    canonical = canonicalize_arguments(args)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class PendingApproval(BaseModel):
    """Pending confirmation request representation."""

    id: str = Field(default_factory=lambda: f"appr-{uuid.uuid4().hex[:12]}")
    tool_name: str
    arguments: dict[str, Any]
    tier: PermissionTier
    human_readable_preview: str
    args_hash: str
    created_at: str
    expires_at: str
    status: ApprovalStatus = ApprovalStatus.PENDING
    trace_id: str = ""
    decision_reason: str | None = None
    decided_at: str | None = None

    def is_expired(self) -> bool:
        """Return True if approval has expired."""
        if self.status == ApprovalStatus.EXPIRED:
            return True
        try:
            exp_dt = datetime.fromisoformat(self.expires_at)
            return datetime.now(UTC) > exp_dt
        except Exception:
            return False


class ScopedTrustGrant(BaseModel):
    """Temporary, time-limited trust grant for specific folders or applications (T2 only)."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = ""
    allowed_tools: list[str] = Field(default_factory=list)
    allowed_paths: list[str] = Field(default_factory=list)
    max_tier: PermissionTier = PermissionTier.T2
    scope_type: Literal["folder", "app"] = "folder"
    target: str = ""
    expires_at: float = 0.0  # Epoch timestamp


class ConfirmationBroker:
    """Single-use, hash-bound, expiring approval broker across all entry points."""

    def __init__(
        self, default_timeout_sec: float = 120.0, default_ttl: float | None = None
    ) -> None:
        self.default_timeout_sec = default_ttl if default_ttl is not None else default_timeout_sec
        self._approvals: dict[str, PendingApproval] = {}
        self._events: dict[str, asyncio.Event] = {}
        self._trust_grants: list[ScopedTrustGrant] = []

    def request_approval(
        self,
        tool_name: str,
        tier: PermissionTier,
        parameters: dict[str, Any] | None = None,
        preview: str = "",
        context: dict[str, Any] | None = None,
        trace_id: str = "",
        timeout_seconds: float | None = None,
        arguments: dict[str, Any] | None = None,
        human_readable_preview: str = "",
    ) -> PendingApproval:
        """Alias for create_request supporting various parameter naming conventions."""
        args = parameters if parameters is not None else (arguments or {})
        prev = preview or human_readable_preview or f"Execute {tool_name}"
        return self.create_request(
            tool_name=tool_name,
            arguments=args,
            tier=tier,
            human_readable_preview=prev,
            trace_id=trace_id,
            timeout_seconds=timeout_seconds,
        )

    def request_confirmation(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        tier: PermissionTier = PermissionTier.T2,
        human_readable_preview: str = "",
        trace_id: str = "",
        timeout_seconds: float | None = None,
        **kwargs: Any,
    ) -> PendingApproval:
        """Alias for creating confirmation request matching ConfirmationBroker interface."""
        return self.request_approval(
            tool_name=tool_name,
            tier=tier,
            arguments=arguments,
            human_readable_preview=human_readable_preview,
            trace_id=trace_id,
            timeout_seconds=timeout_seconds,
        )

    def decide(
        self, approval_id: str, approved: bool, decided_by: str = "user"
    ) -> PendingApproval | None:
        """Alias to resolve decision with boolean approved."""
        try:
            return self.resolve_decision(
                approval_id,
                "approve" if approved else "deny",
                reason=f"Decided by {decided_by}",
            )
        except Exception:
            return None

    def has_valid_approval(
        self, approval_id: str, tool_name: str, arguments: dict[str, Any]
    ) -> bool:
        """Check if an approval is currently valid and unconsumed for the specific tool and arguments."""
        approval = self.get_approval(approval_id)
        if not approval or approval.status != ApprovalStatus.APPROVED:
            return False
        if approval.tool_name != tool_name:
            return False
        return approval.args_hash == compute_args_hash(arguments)

    def create_trust_grant(
        self,
        name: str,
        allowed_tools: list[str],
        allowed_paths: list[str],
        max_tier: PermissionTier = PermissionTier.T2,
        duration_seconds: int = 300,
    ) -> ScopedTrustGrant:
        """Create a scoped trust grant."""
        grant = ScopedTrustGrant(
            name=name,
            allowed_tools=allowed_tools,
            allowed_paths=[p.lower() for p in allowed_paths],
            max_tier=max_tier,
            scope_type="folder",
            target=allowed_paths[0].lower() if allowed_paths else "",
            expires_at=time.time() + duration_seconds,
        )
        self._trust_grants.append(grant)
        return grant

    def is_action_preapproved(
        self,
        tool_name: str,
        tier: PermissionTier,
        arguments: dict[str, Any],
        autonomy_level: Any = None,
    ) -> bool:
        """Determine if action is preapproved without prompt."""
        # T3 and T4 are NEVER preapproved under ANY circumstances
        if tier in (PermissionTier.T3, PermissionTier.T4):
            return False
        # T0 is always preapproved
        if tier == PermissionTier.T0:
            return True
        # Check active trust grants for T2
        now = time.time()
        self._trust_grants = [g for g in self._trust_grants if g.expires_at > now]
        path = str(arguments.get("path") or arguments.get("target_path") or "").lower()
        for grant in self._trust_grants:
            if (
                tier <= grant.max_tier
                and (not grant.allowed_tools or tool_name in grant.allowed_tools)
                and (not grant.allowed_paths or any(path.startswith(p) for p in grant.allowed_paths))
            ):
                return True
        return False

    def create_request(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        tier: PermissionTier,
        human_readable_preview: str | dict[str, Any],
        trace_id: str = "",
        timeout_seconds: float | None = None,
    ) -> PendingApproval:
        """Create a new pending approval and register an event for async wait."""
        timeout = timeout_seconds or self.default_timeout_sec
        now = datetime.now(UTC)
        expires = datetime.fromtimestamp(now.timestamp() + timeout, tz=UTC)

        args_hash = compute_args_hash(arguments)
        preview_text = (
            json.dumps(human_readable_preview)
            if isinstance(human_readable_preview, dict)
            else str(human_readable_preview)
        )
        approval = PendingApproval(
            tool_name=tool_name,
            arguments=arguments,
            tier=tier,
            human_readable_preview=preview_text,
            args_hash=args_hash,
            created_at=now.isoformat(),
            expires_at=expires.isoformat(),
            trace_id=trace_id,
        )

        self._approvals[approval.id] = approval
        self._events[approval.id] = asyncio.Event()

        logger.info(
            "Created pending approval [%s] for tool '%s' (Tier %s). Hash: %s. Expires in %ds.",
            approval.id,
            tool_name,
            tier.value,
            args_hash[:10],
            timeout,
        )
        return approval

    def get_approval(self, approval_id: str) -> PendingApproval | None:
        """Fetch approval and update status if expired."""
        approval = self._approvals.get(approval_id)
        if not approval:
            return None

        # Check expiration
        if approval.status == ApprovalStatus.PENDING:
            exp_dt = datetime.fromisoformat(approval.expires_at)
            if datetime.now(UTC) > exp_dt:
                approval.status = ApprovalStatus.EXPIRED
                logger.info("Approval [%s] for '%s' has expired.", approval.id, approval.tool_name)

        return approval

    def list_pending(self) -> list[PendingApproval]:
        """Return list of all currently active pending approvals."""
        pending = []
        for app_id in list(self._approvals.keys()):
            app = self.get_approval(app_id)
            if app and app.status == ApprovalStatus.PENDING:
                pending.append(app)
        return pending

    def resolve_decision(
        self,
        approval_id: str,
        decision: Literal["approve", "deny"],
        reason: str = "",
    ) -> PendingApproval:
        """Resolve a pending approval. Can only be invoked via authenticated HUD channel."""
        approval = self.get_approval(approval_id)
        if not approval:
            raise ValueError(f"Approval request '{approval_id}' not found.")

        if approval.status == ApprovalStatus.EXPIRED:
            raise ValueError(f"Approval request '{approval_id}' has already expired.")

        if approval.status in (
            ApprovalStatus.APPROVED,
            ApprovalStatus.DENIED,
            ApprovalStatus.CONSUMED,
        ):
            raise ValueError(
                f"Approval request '{approval_id}' is already finalized ({approval.status.value})."
            )

        now_iso = datetime.now(UTC).isoformat()
        approval.decided_at = now_iso
        approval.decision_reason = reason

        if decision == "approve":
            approval.status = ApprovalStatus.APPROVED
            logger.info(
                "Approval [%s] APPROVED by user for tool '%s'", approval_id, approval.tool_name
            )
        else:
            approval.status = ApprovalStatus.DENIED
            logger.warning(
                "Approval [%s] DENIED by user for tool '%s'", approval_id, approval.tool_name
            )

        event = self._events.get(approval_id)
        if event:
            event.set()

        return approval

    async def await_decision(
        self,
        approval_id: str,
        timeout: float | None = None,
    ) -> PendingApproval:
        """Pause and wait asynchronously until decision is made or timeout fires."""
        approval = self.get_approval(approval_id)
        if not approval:
            raise ValueError(f"Approval request '{approval_id}' not found.")

        event = self._events.get(approval_id)
        if not event:
            event = asyncio.Event()
            self._events[approval_id] = event

        wait_time = timeout or self.default_timeout_sec
        try:
            await asyncio.wait_for(event.wait(), timeout=wait_time)
        except TimeoutError:
            approval.status = ApprovalStatus.EXPIRED
            logger.warning("Approval [%s] timed out waiting for human decision.", approval_id)

        return self.get_approval(approval_id) or approval

    def consume_approval(
        self,
        approval_id: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> bool:
        """Validate single-use approval, bind to args_hash, and mark consumed.

        Raises PermissionError if invalid, expired, mismatched, or replayed.
        """
        approval = self.get_approval(approval_id)
        if not approval:
            raise PermissionError(
                f"Security violation: Approval ID '{approval_id}' does not exist."
            )

        if approval.status == ApprovalStatus.CONSUMED:
            raise PermissionError(
                f"Security violation: Approval ID '{approval_id}' has already been used (single-use replay attack blocked)."
            )

        if approval.status == ApprovalStatus.DENIED:
            raise PermissionError(
                f"Security violation: Approval ID '{approval_id}' was DENIED by the user."
            )

        if approval.status == ApprovalStatus.EXPIRED:
            raise PermissionError(f"Security violation: Approval ID '{approval_id}' has expired.")

        if approval.status != ApprovalStatus.APPROVED:
            raise PermissionError(
                f"Security violation: Approval ID '{approval_id}' is not in approved state (status: {approval.status.value})."
            )

        # Check tool name
        if approval.tool_name != tool_name:
            raise PermissionError(
                f"Security violation: Approval was granted for '{approval.tool_name}', cannot be used for '{tool_name}'."
            )

        # Check args hash
        actual_hash = compute_args_hash(arguments)
        if approval.args_hash != actual_hash:
            raise PermissionError(
                f"Security violation: Argument hash mismatch! Granted for args_hash={approval.args_hash[:10]}, "
                f"actual={actual_hash[:10]}. Tampering blocked."
            )

        # Single-use consumption
        approval.status = ApprovalStatus.CONSUMED
        logger.info(
            "Approval [%s] successfully consumed for tool '%s'. Replay is now blocked.",
            approval_id,
            tool_name,
        )
        return True

    # Scoped Trust Grants (T2 only)
    def add_scoped_trust_grant(
        self,
        scope_type: Literal["folder", "app"],
        target: str,
        duration_seconds: int = 300,
    ) -> ScopedTrustGrant:
        """Add a scoped, time-limited trust grant for T2 actions only."""
        grant = ScopedTrustGrant(
            scope_type=scope_type,
            target=target.lower().strip(),
            expires_at=time.time() + duration_seconds,
        )
        self._trust_grants.append(grant)
        logger.info(
            "Granted temporary %s trust grant for '%s' (valid for %ds)",
            scope_type,
            target,
            duration_seconds,
        )
        return grant

    def check_scoped_trust(
        self,
        tier: PermissionTier,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> bool:
        """Check if an active scoped trust grant covers this T2 action.

        Strict rule: Turbo and trust grants NEVER cover T3, T4, or FORBIDDEN.
        """
        if tier != PermissionTier.T2:
            return False

        now = time.time()
        # Clean expired grants
        self._trust_grants = [g for g in self._trust_grants if g.expires_at > now]

        target_path = (
            str(
                arguments.get("path")
                or arguments.get("target_path")
                or arguments.get("source_path")
                or arguments.get("folder_path")
                or arguments.get("destination_path")
                or arguments.get("parent_path")
                or arguments.get("directory")
                or ""
            )
            .lower()
            .replace("\\", "/")
        )
        target_app = str(arguments.get("app_name") or arguments.get("executable") or "").lower()

        for grant in self._trust_grants:
            norm_grant_target = grant.target.lower().replace("\\", "/")
            if (
                grant.scope_type == "folder"
                and target_path
                and target_path.startswith(norm_grant_target)
            ):
                return True
            if grant.scope_type == "app" and target_app and norm_grant_target in target_app:
                return True

        return False


confirmation_broker = ConfirmationBroker()
