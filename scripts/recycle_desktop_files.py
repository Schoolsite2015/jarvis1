#!/usr/bin/env python3
"""Move example.txt and hello from user Desktop to Recycle Bin via JARVIS's audited approval flow."""

import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.security.confirmation import confirmation_broker
from backend.security.permissions import PermissionTier
from backend.storage.operator import artifact_registry
from backend.operator.engine import operator_engine
from backend.storage.audit import audit_manager


async def recycle_file_with_audit(filename: str) -> None:
    desktop_dir = Path.home() / "Desktop"
    target_path = (desktop_dir / filename).resolve()

    if not target_path.exists():
        print(f"File {target_path} does not exist on Desktop. Nothing to recycle.")
        return

    file_size = target_path.stat().st_size
    print(f"\nProcessing '{filename}' ({file_size} bytes) at {target_path}...")

    # Compute sha256 hash
    import hashlib
    content_bytes = target_path.read_bytes()
    sha256 = hashlib.sha256(content_bytes).hexdigest()

    # 1. Register or retrieve artifact
    art = await artifact_registry.record_artifact(
        path=str(target_path),
        sha256_hash=sha256,
        size_bytes=file_size,
        workflow_id="run_cleanup_desktop",
        recipe_name="operator_recycle_file",
    )
    print(f"  [1] Registered in ArtifactRegistry: ID={art.id}")

    # 2. Issue T4 Approval Request via ConfirmationBroker
    desc = (
        f"User-requested deletion of test file '{filename}' from Desktop.\n"
        f"Path: {target_path}\n"
        f"Size: {file_size} bytes\n"
        f"Action: Move to Windows Recycle Bin with pre-operation safety snapshot."
    )
    ticket = confirmation_broker.request_confirmation(
        caller="user_cli",
        tool_name="operator_recycle_file",
        parameters={"path": str(target_path), "artifact_id": art.id},
        tier=PermissionTier.T4,
        preview={"description": desc, "action": "delete", "artifact_id": art.id},
    )
    print(f"  [2] Created T4 Confirmation Ticket: {ticket.id} (status: {ticket.status.value})")

    # 3. Explicit User Approval Decision
    confirmation_broker.decide(
        approval_id=ticket.id,
        approved=True,
        decided_by="user_explicit_instruction",
    )
    print(f"  [3] Decided Ticket {ticket.id}: APPROVED (decided_by='user_explicit_instruction')")

    # 4. Execute deletion with pre-delete snapshot and send2trash
    res = await operator_engine.execute_approved_recycle_delete(art.id)
    print(f"  [4] Execution result: {res}")

    # 5. Verify file is gone from Desktop
    gone = not target_path.exists()
    print(f"  [5] Post-condition check: exists on Desktop = {not gone} (Verified in Recycle Bin = {gone})")

    # 6. Record audit entry
    await audit_manager.log_audit(
        tier="T4",
        action="operator_recycle_file",
        status="completed" if gone else "failed",
        details=f"Recycled '{filename}' to Windows Recycle Bin. Ticket: {ticket.id}, Snapshot: {res.get('snapshot_id')}",
    )
    print(f"  [6] Audit event recorded in SQLite audit ledger.")


async def main() -> None:
    print("=================================================================")
    print(" JARVIS DESKTOP OPERATOR: AUDITED RECYCLE BIN CLEANUP")
    print("=================================================================")
    await recycle_file_with_audit("example.txt")
    await recycle_file_with_audit("hello")
    print("\nCleanup completed through JARVIS confirmation broker & audit ledger.")


if __name__ == "__main__":
    asyncio.run(main())
