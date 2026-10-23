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
    arguments: dict[str, Any] = Field(default_factory=dict)
    tier: PermissionTier
    human_readable_preview: str = ""
    preview: dict[str, Any] = Field(default_factory=dict)
    args_hash: str = ""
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

    id: str = Field(default_factory=lambda: f"grant-{uuid.uuid4().hex[:8]}")
    name: str = ""
    allowed_tools: list[str] = Field(default_factory=list)
    allowed_paths: list[str] = Field(default_factory=list)
    max_tier: PermissionTier = PermissionTier.T2
    scope_type: Literal["folder", "app"] = "folder"
    target: str = ""
    granted_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    expires_at: float = 0.0  # Epoch timestamp
    is_revoked: bool = False
    revoked_at: str | None = None


def is_safe_scope_path(raw_path: str) -> tuple[bool, str]:
    """Validate that path does not attempt path traversal, UNC, symlinks, 8.3 names, or cross-user access."""
    if not raw_path or not raw_path.strip():
        return False, "empty_path"

    import os
    import re
    from pathlib import Path

    clean = raw_path.strip()

    # 1. Reject directory traversal tokens
    if (
        ".." in clean
        or clean.startswith("./")
        or clean.startswith(".\\")
        or "/." in clean
        or "\\." in clean
    ):
        return False, "path_traversal"

    # 2. Reject UNC paths (\\server\share or //server/share)
    if clean.startswith("\\\\") or clean.startswith("//"):
        return False, "unc_path"

    # 3. Reject 8.3 short names (~1, ~2, etc.)
    if re.search(r"~[0-9]", clean):
        return False, "short_name_8_3"

    try:
        p = Path(clean).resolve()
    except Exception:
        return False, "unresolvable_path"

    # 4. Reject symlinks / junctions
    try:
        if p.is_symlink() or os.path.islink(str(p)):
            return False, "symlink_or_junction"
    except Exception:
        pass

    # 5. Reject cross-user profile access
    user_prof = os.environ.get("USERPROFILE", "")
    if user_prof:
        try:
            norm_prof = Path(user_prof).resolve()
            users_parent = norm_prof.parent  # e.g. C:\Users
            if p.is_relative_to(users_parent) and not p.is_relative_to(norm_prof):
                return False, "cross_user_profile"
        except Exception:
            pass

    return True, str(p)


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
        preview: str | dict[str, Any] = "",
        context: dict[str, Any] | None = None,
        trace_id: str = "",
        timeout_seconds: float | None = None,
        arguments: dict[str, Any] | None = None,
        human_readable_preview: str = "",
    ) -> PendingApproval:
        """Alias for create_request supporting various parameter naming conventions."""
        args = parameters if parameters is not None else (arguments or {})
        prev_dict: dict[str, Any] | None = preview if isinstance(preview, dict) else None
        prev_str = (
            preview.get("description", str(preview))
            if isinstance(preview, dict)
            else (preview or human_readable_preview or f"Execute {tool_name}")
        )
        return self.create_request(
            tool_name=tool_name,
            arguments=args,
            tier=tier,
            human_readable_preview=prev_str,
            trace_id=trace_id,
            timeout_seconds=timeout_seconds,
            preview=prev_dict,
        )

    def request_confirmation(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        tier: PermissionTier = PermissionTier.T2,
        human_readable_preview: str = "",
        trace_id: str = "",
        timeout_seconds: float | None = None,
        parameters: dict[str, Any] | None = None,
        preview: dict[str, Any] | str | None = None,
        **kwargs: Any,
    ) -> PendingApproval:
        """Alias for creating confirmation request matching ConfirmationBroker interface."""
        actual_args = arguments if arguments is not None else (parameters or {})
        preview_dict: dict[str, Any] = {}
        if isinstance(preview, dict):
            preview_dict = preview
            if not human_readable_preview:
                human_readable_preview = str(preview.get("description", ""))
        elif isinstance(preview, str) and not human_readable_preview:
            human_readable_preview = preview

        return self.request_approval(
            tool_name=tool_name,
            tier=tier,
            arguments=actual_args,
            human_readable_preview=human_readable_preview,
            trace_id=trace_id,
            timeout_seconds=timeout_seconds,
            preview=preview_dict,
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
                and (
                    not grant.allowed_paths or any(path.startswith(p) for p in grant.allowed_paths)
                )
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
        preview: dict[str, Any] | None = None,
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
        preview_dict = (
            preview
            if isinstance(preview, dict)
            else (human_readable_preview if isinstance(human_readable_preview, dict) else {})
        )
        approval = PendingApproval(
            tool_name=tool_name,
            arguments=arguments,
            tier=tier,
            human_readable_preview=preview_text,
            preview=preview_dict,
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

    # Scoped Trust Grants (T2 and lower only)
    def add_scoped_trust_grant(
        self,
        scope_type: Literal["folder", "app"],
        target: str,
        duration_seconds: int = 300,
        grant_id: str | None = None,
        max_tier: PermissionTier = PermissionTier.T2,
    ) -> ScopedTrustGrant:
        """Add a scoped, time-limited trust grant for T2 actions only."""
        clean_target = target.strip()
        if max_tier in (PermissionTier.T3, PermissionTier.T4, PermissionTier.FORBIDDEN):
            raise ValueError(
                f"Trust grants cannot cover T3, T4, or FORBIDDEN (requested {max_tier.value})"
            )
        if scope_type == "folder":
            safe, resolved = is_safe_scope_path(clean_target)
            if not safe:
                raise ValueError(f"Unsafe folder path for trust grant ({resolved}): {clean_target}")
            clean_target = resolved

        now_ts = time.time()
        effective_max = max_tier if max_tier == PermissionTier.T1 else PermissionTier.T2
        grant = ScopedTrustGrant(
            id=grant_id or f"grant-{uuid.uuid4().hex[:8]}",
            scope_type=scope_type,
            target=clean_target,
            max_tier=effective_max,
            granted_at=datetime.now(UTC).isoformat(),
            expires_at=now_ts + duration_seconds,
        )
        self._trust_grants.append(grant)
        logger.info(
            "Granted temporary %s trust grant [%s] for '%s' (max %s, valid for %ds)",
            scope_type,
            grant.id,
            clean_target,
            effective_max.value,
            duration_seconds,
        )
        return grant

    def revoke_trust_grant(self, grant_id: str) -> bool:
        """Revoke an active trust grant immediately."""
        now_iso = datetime.now(UTC).isoformat()
        for g in self._trust_grants:
            if g.id == grant_id and not g.is_revoked:
                g.is_revoked = True
                g.revoked_at = now_iso
                logger.info("Revoked trust grant %s in broker", grant_id)
                return True
        return False

    def list_active_trust_grants(self) -> list[ScopedTrustGrant]:
        """Return all non-expired, non-revoked trust grants."""
        now = time.time()
        return [g for g in self._trust_grants if not g.is_revoked and g.expires_at > now]

    def check_scoped_trust(
        self,
        tier: PermissionTier,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> bool:
        """Check if an active scoped trust grant covers this action.

        Strict invariant: Trust grants and Turbo mode NEVER cover T3, T4, or FORBIDDEN.
        """
        # 1. Hard refusal: T3 (external side-effects), T4 (destructive), and FORBIDDEN never bypass
        if tier in (PermissionTier.T3, PermissionTier.T4, PermissionTier.FORBIDDEN):
            logger.info(
                "Trust grant rejected: Action '%s' has tier '%s' which can never be auto-approved.",
                tool_name,
                tier.value,
            )
            return False

        if tier not in (PermissionTier.T1, PermissionTier.T2):
            return False

        now = time.time()
        # Clean expired or revoked grants
        active_grants = [g for g in self._trust_grants if not g.is_revoked and g.expires_at > now]
        if not active_grants:
            return False

        target_path_raw = str(
            arguments.get("path")
            or arguments.get("target_path")
            or arguments.get("source_path")
            or arguments.get("folder_path")
            or arguments.get("destination_path")
            or arguments.get("parent_path")
            or arguments.get("directory")
            or arguments.get("file_path")
            or ""
        ).strip()

        target_app = (
            str(
                arguments.get("app_name")
                or arguments.get("executable")
                or arguments.get("app")
                or ""
            )
            .strip()
            .lower()
        )

        import os
        from pathlib import Path

        for grant in active_grants:
            # Check folder-scoped grants
            if grant.scope_type == "folder" and target_path_raw:
                is_safe, resolved_path = is_safe_scope_path(target_path_raw)
                if not is_safe:
                    logger.warning(
                        "Trust grant bypass attempt blocked: raw='%s' reason='%s'",
                        target_path_raw,
                        resolved_path,
                    )
                    return False

                try:
                    p = Path(resolved_path)
                    grant_p = Path(grant.target)
                    if p == grant_p or p.is_relative_to(grant_p):
                        logger.info(
                            "Action '%s' covered by folder trust grant [%s] '%s'",
                            tool_name,
                            grant.id,
                            grant.target,
                        )
                        return True
                except Exception as e:
                    logger.warning("Error checking path containment: %s", e)

            # Check app-scoped grants
            elif grant.scope_type == "app" and target_app:
                grant_target_clean = grant.target.lower().strip()
                app_base = os.path.basename(target_app).lower()
                # App grant is strictly limited to specific app
                if (
                    target_app == grant_target_clean
                    or app_base == grant_target_clean
                    or f"{target_app}.exe" == grant_target_clean
                    or app_base == f"{grant_target_clean}.exe"
                ):
                    logger.info(
                        "Action '%s' covered by app trust grant [%s] '%s'",
                        tool_name,
                        grant.id,
                        grant.target,
                    )
                    return True

        return False


confirmation_broker = ConfirmationBroker()
