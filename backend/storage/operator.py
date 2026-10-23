"""Storage managers for Desktop Operator: Artifacts, Contacts, Trust Grants, and WhatsApp usage."""

import json
import os
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from backend.core.logging import get_logger
from backend.operator.models import (
    OperatorArtifact,
    OperatorContact,
    TrustGrant,
    WhatsAppRateLimitInfo,
    WorkflowRunState,
)
from backend.storage.database import DatabaseManager, db

logger = get_logger("storage.operator")


class ArtifactRegistry:
    """Tracks files and generated resources created by JARVIS in SQLite."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db

    async def record_artifact(
        self,
        path: str,
        sha256_hash: str,
        size_bytes: int,
        workflow_id: str | None = None,
        recipe_name: str | None = None,
        meta: dict[str, Any] | None = None,
    ) -> OperatorArtifact:
        """Register a new created file in the artifact registry."""
        canonical_path = os.path.realpath(os.path.abspath(path))
        artifact_id = f"art-{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(UTC).isoformat()
        meta_json = json.dumps(meta or {})

        sql = """
        INSERT INTO operator_artifacts (
            id, path, canonical_path, sha256_hash, size_bytes,
            workflow_id, recipe_name, status, snapshot_path,
            created_at, updated_at, meta_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'active', NULL, ?, ?, ?)
        ON CONFLICT(canonical_path) DO UPDATE SET
            sha256_hash = excluded.sha256_hash,
            size_bytes = excluded.size_bytes,
            workflow_id = COALESCE(excluded.workflow_id, operator_artifacts.workflow_id),
            recipe_name = COALESCE(excluded.recipe_name, operator_artifacts.recipe_name),
            status = 'active',
            updated_at = excluded.updated_at,
            meta_json = excluded.meta_json;
        """
        await self.db.execute_query(
            sql,
            (
                artifact_id,
                path,
                canonical_path,
                sha256_hash,
                size_bytes,
                workflow_id,
                recipe_name,
                now_iso,
                now_iso,
                meta_json,
            ),
        )
        existing = await self.db.fetch_one(
            "SELECT id FROM operator_artifacts WHERE canonical_path = ?;",
            (canonical_path,),
        )
        if existing and existing.get("id"):
            artifact_id = str(existing["id"])

        logger.info("Recorded artifact %s at %s", artifact_id, canonical_path)
        return OperatorArtifact(
            id=artifact_id,
            path=path,
            canonical_path=canonical_path,
            sha256_hash=sha256_hash,
            size_bytes=size_bytes,
            workflow_id=workflow_id,
            recipe_name=recipe_name,
            status="active",
            created_at=now_iso,
            updated_at=now_iso,
            meta=meta or {},
        )

    async def get_by_id(self, artifact_id: str) -> OperatorArtifact | None:
        """Fetch artifact record by ID."""
        row = await self.db.fetch_one(
            "SELECT * FROM operator_artifacts WHERE id = ?;",
            (artifact_id,),
        )
        if not row:
            return None
        return self._row_to_artifact(row)

    async def find_by_canonical_path(self, path: str) -> OperatorArtifact | None:
        """Fetch artifact record by canonical file path."""
        canonical_path = os.path.realpath(os.path.abspath(path))
        row = await self.db.fetch_one(
            "SELECT * FROM operator_artifacts WHERE canonical_path = ?;",
            (canonical_path,),
        )
        if not row:
            return None
        return self._row_to_artifact(row)

    async def resolve_recent(self, limit: int = 1) -> list[OperatorArtifact]:
        """Fetch the most recent artifacts created by JARVIS ("that file")."""
        rows = await self.db.fetch_all(
            "SELECT * FROM operator_artifacts WHERE status = 'active' ORDER BY created_at DESC LIMIT ?;",
            (limit,),
        )
        return [self._row_to_artifact(r) for r in rows]

    async def list_artifacts(
        self,
        status: str | None = None,
        limit: int = 50,
    ) -> list[OperatorArtifact]:
        """List artifacts with optional status filter."""
        if status:
            rows = await self.db.fetch_all(
                "SELECT * FROM operator_artifacts WHERE status = ? ORDER BY created_at DESC LIMIT ?;",
                (status, limit),
            )
        else:
            rows = await self.db.fetch_all(
                "SELECT * FROM operator_artifacts ORDER BY created_at DESC LIMIT ?;",
                (limit,),
            )
        return [self._row_to_artifact(r) for r in rows]

    async def update_status(
        self,
        artifact_id: str,
        status: str,
        snapshot_path: str | None = None,
    ) -> bool:
        """Update artifact status (e.g. pending_delete, deleted, restored)."""
        now_iso = datetime.now(UTC).isoformat()
        sql = """
        UPDATE operator_artifacts
        SET status = ?, snapshot_path = COALESCE(?, snapshot_path), updated_at = ?
        WHERE id = ?;
        """
        await self.db.execute_query(sql, (status, snapshot_path, now_iso, artifact_id))
        return True

    def _row_to_artifact(self, row: dict[str, Any]) -> OperatorArtifact:
        try:
            meta = json.loads(row.get("meta_json") or "{}")
        except Exception:
            meta = {}
        return OperatorArtifact(
            id=row["id"],
            path=row["path"],
            canonical_path=row["canonical_path"],
            sha256_hash=row["sha256_hash"],
            size_bytes=row["size_bytes"],
            workflow_id=row.get("workflow_id"),
            recipe_name=row.get("recipe_name"),
            status=row.get("status", "active"),
            snapshot_path=row.get("snapshot_path"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            meta=meta,
        )


class ContactManager:
    """Manages the allowlisted contacts for WhatsApp and external messaging."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db

    async def add_contact(
        self,
        name: str,
        phone_e164: str,
        aliases: list[str] | None = None,
        notes: str = "",
    ) -> OperatorContact:
        """Add or update an allowlisted contact."""
        contact_id = f"con-{uuid.uuid4().hex[:8]}"
        now_iso = datetime.now(UTC).isoformat()
        aliases_json = json.dumps([a.strip().lower() for a in (aliases or []) if a.strip()])

        sql = """
        INSERT INTO operator_contacts (
            id, name, aliases_json, phone_e164, notes, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(phone_e164) DO UPDATE SET
            name = excluded.name,
            aliases_json = excluded.aliases_json,
            notes = excluded.notes,
            updated_at = excluded.updated_at;
        """
        await self.db.execute_query(
            sql,
            (
                contact_id,
                name.strip(),
                aliases_json,
                phone_e164.strip(),
                notes.strip(),
                now_iso,
                now_iso,
            ),
        )
        return OperatorContact(
            id=contact_id,
            name=name.strip(),
            aliases=[a.strip().lower() for a in (aliases or []) if a.strip()],
            phone_e164=phone_e164.strip(),
            notes=notes.strip(),
            created_at=now_iso,
            updated_at=now_iso,
        )

    async def list_contacts(self) -> list[OperatorContact]:
        """Fetch all allowlisted contacts."""
        rows = await self.db.fetch_all("SELECT * FROM operator_contacts ORDER BY name ASC;")
        return [self._row_to_contact(r) for r in rows]

    async def get_contact(self, contact_id: str) -> OperatorContact | None:
        """Fetch contact by ID."""
        row = await self.db.fetch_one(
            "SELECT * FROM operator_contacts WHERE id = ?;", (contact_id,)
        )
        return self._row_to_contact(row) if row else None

    async def resolve_contact(self, query: str) -> OperatorContact | None:
        """Resolve contact by exact name, partial name, phone, or alias."""
        clean_q = query.strip().lower()
        if not clean_q:
            return None

        # Check phone match
        if clean_q.startswith("+") or clean_q.replace("-", "").replace(" ", "").isdigit():
            normalized = clean_q.replace("-", "").replace(" ", "")
            row = await self.db.fetch_one(
                "SELECT * FROM operator_contacts WHERE phone_e164 = ? OR phone_e164 LIKE ?;",
                (normalized, f"%{normalized}"),
            )
            if row:
                return self._row_to_contact(row)

        # Check name or alias match
        contacts = await self.list_contacts()
        # 1. Exact name match
        for c in contacts:
            if c.name.lower() == clean_q:
                return c
        # 2. Exact alias match
        for c in contacts:
            if clean_q in c.aliases:
                return c
        # 3. Substring name match
        for c in contacts:
            if clean_q in c.name.lower():
                return c
        return None

    async def delete_contact(self, contact_id: str) -> bool:
        """Remove a contact from the allowlist."""
        await self.db.execute_query("DELETE FROM operator_contacts WHERE id = ?;", (contact_id,))
        return True

    def _row_to_contact(self, row: dict[str, Any]) -> OperatorContact:
        try:
            aliases = json.loads(row.get("aliases_json") or "[]")
        except Exception:
            aliases = []
        return OperatorContact(
            id=row["id"],
            name=row["name"],
            aliases=aliases,
            phone_e164=row["phone_e164"],
            notes=row.get("notes", ""),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


class TrustGrantManager:
    """Manages time-limited Turbo+ trust grants in SQLite."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db

    async def create_grant(
        self,
        scope_type: str,
        scope_target: str,
        duration_hours: float = 2.0,
        max_tier: str = "T2",
        created_by: str = "user",
    ) -> TrustGrant:
        """Create a new time-limited scoped trust grant."""
        from backend.security.confirmation import confirmation_broker
        from backend.security.permissions import PermissionTier

        grant_id = f"grant-{uuid.uuid4().hex[:8]}"
        now = datetime.now(UTC)
        duration_clamped = max(0.1, min(8.0, duration_hours))
        expires = now + timedelta(hours=duration_clamped)

        # Canonicalize target if it is a folder path
        target_canonical = scope_target
        if scope_type == "folder":
            target_canonical = os.path.realpath(os.path.abspath(scope_target))

        now_iso = now.isoformat()
        expires_iso = expires.isoformat()

        sql = """
        INSERT INTO trust_grants (
            id, scope_type, scope_target, max_tier, granted_at,
            expires_at, is_revoked, revoked_at, created_by
        ) VALUES (?, ?, ?, ?, ?, ?, 0, NULL, ?);
        """
        await self.db.execute_query(
            sql,
            (grant_id, scope_type, target_canonical, max_tier, now_iso, expires_iso, created_by),
        )

        # Register in central ConfirmationBroker as single source of truth
        duration_sec = int(duration_clamped * 3600)
        tier_enum = PermissionTier(max_tier) if max_tier in ("T1", "T2") else PermissionTier.T2
        confirmation_broker.add_scoped_trust_grant(
            scope_type=scope_type,  # type: ignore[arg-type]
            target=target_canonical,
            duration_seconds=duration_sec,
            grant_id=grant_id,
            max_tier=tier_enum,
        )

        logger.info(
            "Created trust grant %s for %s '%s' (expires in %.1f hrs)",
            grant_id,
            scope_type,
            target_canonical,
            duration_clamped,
        )
        return TrustGrant(
            id=grant_id,
            scope_type=scope_type,  # type: ignore[arg-type]
            scope_target=target_canonical,
            max_tier=max_tier,  # type: ignore[arg-type]
            granted_at=now_iso,
            expires_at=expires_iso,
            is_revoked=False,
            created_by=created_by,
        )

    async def list_active_grants(self) -> list[TrustGrant]:
        """Return all active, non-revoked, non-expired trust grants."""
        now_iso = datetime.now(UTC).isoformat()
        rows = await self.db.fetch_all(
            "SELECT * FROM trust_grants WHERE is_revoked = 0 AND expires_at > ? ORDER BY expires_at ASC;",
            (now_iso,),
        )
        return [self._row_to_grant(r) for r in rows]

    async def is_trusted(self, scope_type: str, target: str, required_tier: str) -> bool:
        """Check whether a target operation is covered by an active trust grant via ConfirmationBroker."""
        from backend.security.confirmation import confirmation_broker
        from backend.security.permissions import PermissionTier

        # Non-negotiable safety invariant: T3, T4, and FORBIDDEN can NEVER be auto-approved
        if required_tier in ("T3", "T4", "FORBIDDEN"):
            return False

        tier_enum = (
            PermissionTier(required_tier)
            if required_tier in ("T0", "T1", "T2")
            else PermissionTier.T2
        )
        if scope_type == "folder":
            return confirmation_broker.check_scoped_trust(
                tier_enum, "operator_action", {"path": target}
            )
        else:
            return confirmation_broker.check_scoped_trust(
                tier_enum, "operator_action", {"app": target}
            )

    async def revoke_grant(self, grant_id: str) -> bool:
        """Immediately revoke an active trust grant in SQLite and ConfirmationBroker."""
        from backend.security.confirmation import confirmation_broker

        now_iso = datetime.now(UTC).isoformat()
        await self.db.execute_query(
            "UPDATE trust_grants SET is_revoked = 1, revoked_at = ? WHERE id = ?;",
            (now_iso, grant_id),
        )
        confirmation_broker.revoke_trust_grant(grant_id)
        logger.info("Revoked trust grant %s", grant_id)
        return True

    async def sync_with_broker(self) -> int:
        """Load active unexpired grants from SQLite into ConfirmationBroker."""
        from backend.security.confirmation import confirmation_broker
        from backend.security.permissions import PermissionTier

        grants = await self.list_active_grants()
        now = datetime.now(UTC)
        synced = 0
        for g in grants:
            try:
                exp = datetime.fromisoformat(g.expires_at)
                remaining_sec = max(1, int((exp - now).total_seconds()))
                tier = (
                    PermissionTier(g.max_tier) if g.max_tier in ("T1", "T2") else PermissionTier.T2
                )
                confirmation_broker.add_scoped_trust_grant(
                    scope_type=g.scope_type,
                    target=g.scope_target,
                    duration_seconds=remaining_sec,
                    grant_id=g.id,
                    max_tier=tier,
                )
                synced += 1
            except Exception as e:
                logger.warning("Failed syncing grant %s with broker: %s", g.id, e)
        return synced

    def _row_to_grant(self, row: dict[str, Any]) -> TrustGrant:
        return TrustGrant(
            id=row["id"],
            scope_type=row["scope_type"],
            scope_target=row["scope_target"],
            max_tier=row.get("max_tier", "T2"),
            granted_at=row["granted_at"],
            expires_at=row["expires_at"],
            is_revoked=bool(row["is_revoked"]),
            revoked_at=row.get("revoked_at"),
            created_by=row.get("created_by", "user"),
        )


class WhatsAppTracker:
    """Tracks WhatsApp messaging volume to enforce strict rate limits."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db

    async def record_send(self, recipient: str, phone: str, message_hash: str) -> None:
        """Record an outgoing WhatsApp message execution."""
        log_id = f"wa-{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(UTC).isoformat()
        await self.db.execute_query(
            """
            INSERT INTO whatsapp_usage_log (id, recipient, phone_e164, message_hash, sent_at, status)
            VALUES (?, ?, ?, ?, ?, 'sent');
            """,
            (log_id, recipient, phone, message_hash, now_iso),
        )

    async def get_rate_limit_info(
        self, hourly_limit: int = 10, daily_limit: int = 40
    ) -> WhatsAppRateLimitInfo:
        """Calculate rate limit counters for 1 hour and 24 hours."""
        now = datetime.now(UTC)
        one_hour_ago = (now - timedelta(hours=1)).isoformat()
        one_day_ago = (now - timedelta(days=1)).isoformat()

        row_hour = await self.db.fetch_one(
            "SELECT COUNT(*) as cnt FROM whatsapp_usage_log WHERE sent_at >= ?;",
            (one_hour_ago,),
        )
        row_day = await self.db.fetch_one(
            "SELECT COUNT(*) as cnt FROM whatsapp_usage_log WHERE sent_at >= ?;",
            (one_day_ago,),
        )

        h_count = int(row_hour["cnt"]) if row_hour else 0
        d_count = int(row_day["cnt"]) if row_day else 0

        can_send = (h_count < hourly_limit) and (d_count < daily_limit)

        # Check cooldown from last sent message (e.g. 5 seconds)
        last_row = await self.db.fetch_one(
            "SELECT sent_at FROM whatsapp_usage_log ORDER BY sent_at DESC LIMIT 1;"
        )
        cooldown_remaining = 0
        if last_row and last_row.get("sent_at"):
            try:
                last_time = datetime.fromisoformat(last_row["sent_at"])
                elapsed = (now - last_time).total_seconds()
                if elapsed < 5.0:
                    cooldown_remaining = int(5.0 - elapsed)
                    can_send = False
            except Exception:
                pass

        return WhatsAppRateLimitInfo(
            hourly_count=h_count,
            hourly_limit=hourly_limit,
            daily_count=d_count,
            daily_limit=daily_limit,
            can_send=can_send,
            cooldown_seconds_remaining=cooldown_remaining,
        )


class WorkflowRunStore:
    """Persists workflow run execution states in SQLite across restarts."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db

    async def save_run(self, state: WorkflowRunState) -> None:
        """Create or update a workflow run state."""
        sql = """
        INSERT INTO operator_workflow_runs (
            id, recipe_name, status, slots_json, current_step_idx,
            step_results_json, linked_job_id, linked_artifact_id,
            error_message, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            status = excluded.status,
            slots_json = excluded.slots_json,
            current_step_idx = excluded.current_step_idx,
            step_results_json = excluded.step_results_json,
            linked_job_id = COALESCE(excluded.linked_job_id, operator_workflow_runs.linked_job_id),
            linked_artifact_id = COALESCE(excluded.linked_artifact_id, operator_workflow_runs.linked_artifact_id),
            error_message = excluded.error_message,
            updated_at = excluded.updated_at;
        """
        await self.db.execute_query(
            sql,
            (
                state.id,
                state.recipe_name,
                state.status,
                json.dumps(state.slots),
                state.current_step_idx,
                json.dumps(state.step_results),
                state.linked_job_id,
                state.linked_artifact_id,
                state.error_message,
                state.created_at,
                state.updated_at,
            ),
        )

    async def get_run(self, run_id: str) -> WorkflowRunState | None:
        """Fetch workflow run by ID."""
        row = await self.db.fetch_one(
            "SELECT * FROM operator_workflow_runs WHERE id = ?;",
            (run_id,),
        )
        if not row:
            return None
        return self._row_to_run(row)

    async def list_runs(self, limit: int = 30) -> list[WorkflowRunState]:
        """Fetch recent workflow runs."""
        rows = await self.db.fetch_all(
            "SELECT * FROM operator_workflow_runs ORDER BY created_at DESC LIMIT ?;",
            (limit,),
        )
        return [self._row_to_run(r) for r in rows]

    def _row_to_run(self, row: dict[str, Any]) -> WorkflowRunState:
        try:
            slots = json.loads(row.get("slots_json") or "{}")
        except Exception:
            slots = {}
        try:
            step_results = json.loads(row.get("step_results_json") or "[]")
        except Exception:
            step_results = []
        return WorkflowRunState(
            id=row["id"],
            recipe_name=row["recipe_name"],
            status=row["status"],
            slots=slots,
            current_step_idx=row["current_step_idx"],
            step_results=step_results,
            linked_job_id=row.get("linked_job_id"),
            linked_artifact_id=row.get("linked_artifact_id"),
            error_message=row.get("error_message"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


# Global singletons
artifact_registry = ArtifactRegistry()
contact_manager = ContactManager()
trust_grant_manager = TrustGrantManager()
whatsapp_tracker = WhatsAppTracker()
workflow_run_store = WorkflowRunStore()
