"""Authenticated direct HUD channel. Plaintext never enters ToolExecutor or receipts."""

import asyncio
import json
import uuid
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.routing import APIRoute

from backend.security.confirmation import confirmation_broker
from backend.security.permissions import PermissionTier
from backend.storage.audit import audit_manager
from backend.vault.crypto import VaultError
from backend.vault.handoff import VaultHandoff
from backend.vault.service import vault as vault


class PrivateRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                response = await handler(request)
            except HTTPException as exc:
                exc.headers = dict(exc.headers or {}, **{"Cache-Control": "no-store", "Pragma": "no-cache"})
                raise
            headers(response)
            return response
        return handle


router = APIRouter(prefix="/vault", route_class=PrivateRoute)


def headers(response: Response) -> None:
    response.headers.update({"Cache-Control": "no-store", "Pragma": "no-cache", "X-Content-Type-Options": "nosniff"})


async def body(request: Request, allowed: set[str]) -> dict[str, Any]:
    # Avoid FastAPI/Pydantic's input-echoing validation errors on private bodies.
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 16_384:
            raise HTTPException(400, "Vault request exceeds the size limit")
    try:
        parsed = json.loads(data)
        if not isinstance(parsed, dict) or set(parsed) - allowed or any(not isinstance(v, str) for v in parsed.values()):
            raise ValueError
        for value in parsed.values():
            value.encode("utf-8")
        return parsed
    except (ValueError, UnicodeError) as exc:
        raise HTTPException(400, "Invalid vault request") from exc
    finally:
        data[:] = b"\0" * len(data)


def access(request: Request) -> tuple[str, str]:
    client = request.headers.get("X-Jarvis-Vault-Client", "")
    capability = request.headers.get("X-Jarvis-Vault", "")
    try:
        if uuid.UUID(client).hex != client or len(capability) > 128:
            raise ValueError
    except ValueError as exc:
        raise HTTPException(400, "Invalid vault client") from exc
    return client, capability


async def consent(action: str, arguments: dict[str, Any], approval: str | None, preview: dict[str, Any], tier: PermissionTier = PermissionTier.T2) -> dict[str, Any] | None:
    if not approval:
        ticket = confirmation_broker.create_request(tool_name=action, arguments=arguments, tier=tier,
            human_readable_preview=str(preview["description"]), preview=preview)
        await audit_manager.log_audit(tier.value, action, "pending_confirmation", ticket.id, "vault_hud")
        return {"requires_confirmation": True, "approval_id": ticket.id, "preview": preview}
    try:
        confirmation_broker.consume_approval(approval, action, arguments)
    except PermissionError as exc:
        raise HTTPException(403, "Exact vault approval required; request a fresh preview") from exc
    # Audit before releasing a key or plaintext; fail closed if audit cannot persist.
    await audit_manager.log_audit(tier.value, action, "approved_attempt", json.dumps(arguments), "vault_hud")
    return None


@router.get("/status")
async def status(response: Response) -> dict[str, Any]:
    headers(response)
    return await asyncio.to_thread(vault.status)


@router.post("/unlock")
async def unlock(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    client, _ = access(request)
    data = await body(request, {"expected_state", "approval_id"})
    state = data.get("expected_state", "")
    current = await asyncio.to_thread(vault.status)
    if not current.get("available") or state != current.get("state"):
        raise HTTPException(409, "Vault unavailable or changed; refresh status")
    args = {"client_id": client, "expected_state": state}
    pending = await consent("vault_unlock", args, data.get("approval_id"), {
        "description": "Create/unlock the encrypted vault for this HUD for 120 seconds. Windows account protection; no OS reauthentication. Screen/UI automation pauses until this display is cleared.",
        "client_id": client, "seconds": 120, "creates_store": state == "uninitialized"})
    if pending:
        return pending
    try:
        return await asyncio.to_thread(vault.unlock, client, state)
    except (VaultError, OSError) as exc:
        raise HTTPException(409, "Vault unlock unavailable; existing data preserved") from exc


@router.post("/lock")
async def lock(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    client, capability = access(request)
    try:
        await audit_manager.log_audit("T0", "vault_lock", "display_clear_attempt", client, "vault_hud")
        vault.lock(client, capability)
    except VaultError as exc:
        raise HTTPException(403, str(exc)) from exc
    return {"locked": True}


@router.get("/items")
async def items(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    client, capability = access(request)
    try:
        result = await asyncio.to_thread(vault.catalog, client, capability)
        vault.active(client, capability)
        return {"items": result}
    except (VaultError, OSError, ValueError) as exc:
        raise HTTPException(403, "Vault catalog unavailable or locked") from exc


@router.post("/display-reset")
async def reset_display(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    data = await body(request, {"display_state", "approval_id"})
    expected = data.get("display_state", "")
    try:
        preview = vault.reset_displays(expected)
        preview["description"] = "T4 privacy recovery: first close or clear EVERY old Vault HUD. Approval releases the screen/UI shield for these abandoned displays. Private entries are preserved. A snapshot of display claims is retained."
        pending = await consent("vault_display_reset", {"display_state": expected, "clients": preview["clients"]}, data.get("approval_id"), preview, PermissionTier.T4)
        if pending:
            return pending
        return vault.reset_displays(expected, data["approval_id"])
    except (VaultError, OSError) as exc:
        raise HTTPException(409, "Display recovery unavailable; lock live sessions and request a fresh preview") from exc


@router.post("/stage")
async def stage(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    client, capability = access(request)
    data = await body(request, {"label", "kind", "value"})
    label, kind, value = data.get("label", ""), data.get("kind", ""), data.get("value", "")
    if not 1 <= len(label.strip()) <= 80 or kind not in {"identity", "contact", "credential", "note"} or not 1 <= len(value) <= 2048:
        raise HTTPException(400, "Enter a label (1–80 characters), valid kind and value (1–2048 characters)")
    try:
        await audit_manager.log_audit("T2", "vault_stage", "draft_attempt", "Explicit HUD entry; content omitted", "vault_hud")
        return await asyncio.to_thread(vault.stage, client, capability, label.strip(), kind, value)
    except (VaultError, OSError) as exc:
        raise HTTPException(403, "Vault draft unavailable or locked") from exc


@router.post("/commit")
async def commit(request: Request, response: Response) -> dict[str, Any]:
    return await operation(request, response, False)


@router.post("/reveal")
async def reveal(request: Request, response: Response) -> dict[str, Any]:
    return await operation(request, response, True)


async def operation(request: Request, response: Response, reveal: bool) -> dict[str, Any]:
    headers(response)
    client, capability = access(request)
    keys = {"entry_id" if reveal else "draft_id", "record_hash", "lease_id"}
    data = await body(request, keys | {"approval_id"})
    if not keys <= data.keys() or any(len(data[k]) > 128 for k in keys):
        raise HTTPException(400, "Invalid vault operation")
    arguments = {k: data[k] for k in sorted(keys)}
    arguments["client_id"] = client
    function = vault.entry if reveal else vault.draft
    try:
        preview = await asyncio.to_thread(function, client, capability, arguments)
        preview["description"] = "Reveal this single entry in this HUD for 10 seconds" if reveal else "Save this explicitly entered encrypted draft as a new immutable entry"
        if "lifecycle_hash" in preview:
            arguments["lifecycle_hash"] = preview["lifecycle_hash"]
        pending = await consent("vault_reveal" if reveal else "vault_commit", arguments, data.get("approval_id"), preview)
        if pending:
            return pending
        result = await asyncio.to_thread(function, client, capability, arguments, True)
        vault.active(client, capability)
        return result
    except (VaultError, OSError) as exc:
        raise HTTPException(409, "Vault operation unavailable, changed or locked") from exc


@router.post("/versions")
async def versions(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    client, capability = access(request)
    data = await body(request, {"entry_id"})
    if not data.get("entry_id") or len(data["entry_id"]) > 128:
        raise HTTPException(400, "Select one vault entry")
    try:
        result = await asyncio.to_thread(vault.versions, client, capability, data["entry_id"])
        vault.active(client, capability)
        return result
    except (VaultError, OSError) as exc:
        raise HTTPException(409, "Vault history unavailable or locked") from exc


@router.post("/versions/stage")
async def stage_version(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    client, capability = access(request)
    data = await body(request, {"entry_id", "record_hash", "lease_id", "label", "kind", "value"})
    keys = {"entry_id", "record_hash", "lease_id"}
    if not keys <= data.keys() or any(len(data[key]) > 128 for key in keys):
        raise HTTPException(400, "Select a current vault version")
    label, kind, value = data.get("label", ""), data.get("kind", ""), data.get("value", "")
    if not 1 <= len(label.strip()) <= 80 or kind not in {"identity", "contact", "credential", "note"} or not 1 <= len(value) <= 2048:
        raise HTTPException(400, "Enter a label (1–80 characters), valid kind and value (1–2048 characters)")
    try:
        await audit_manager.log_audit("T2", "vault_stage_version", "draft_attempt", "Explicit HUD correction; content omitted", "vault_hud")
        return await asyncio.to_thread(vault.stage_version, client, capability, {key: data[key] for key in keys}, label.strip(), kind, value)
    except (VaultError, OSError) as exc:
        raise HTTPException(409, "Vault correction unavailable, stale or locked") from exc


@router.post("/versions/commit")
async def commit_version(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    client, capability = access(request)
    data = await body(request, {"draft_id", "record_hash", "lease_id", "approval_id"})
    keys = {"draft_id", "record_hash", "lease_id"}
    if not keys <= data.keys() or any(len(data[key]) > 128 for key in keys):
        raise HTTPException(400, "Invalid encrypted correction")
    arguments = {key: data[key] for key in sorted(keys)}
    arguments["client_id"] = client
    try:
        preview = await asyncio.to_thread(vault.revision, client, capability, arguments)
        arguments["lifecycle_hash"] = preview["lifecycle_hash"]
        pending = await consent("vault_commit_version", arguments, data.get("approval_id"), preview)
        if pending:
            return pending
        result = await asyncio.to_thread(vault.revision, client, capability, arguments, True)
        vault.active(client, capability)
        return result
    except (VaultError, OSError) as exc:
        raise HTTPException(409, "Vault correction unavailable, stale or locked") from exc


@router.post("/versions/restore")
async def restore_version(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    client, capability = access(request)
    keys = {"entry_id", "record_hash", "source_id", "source_hash", "lease_id"}
    data = await body(request, keys | {"approval_id"})
    if not keys <= data.keys() or any(len(data[key]) > 128 for key in keys):
        raise HTTPException(400, "Select current and historical versions")
    arguments = {key: data[key] for key in sorted(keys)}
    arguments["client_id"] = client
    try:
        preview = await asyncio.to_thread(vault.restore_version, client, capability, arguments)
        arguments["lifecycle_hash"] = preview["lifecycle_hash"]
        pending = await consent("vault_restore_version", arguments, data.get("approval_id"), preview)
        if pending:
            return pending
        result = await asyncio.to_thread(vault.restore_version, client, capability, arguments, data["approval_id"])
        vault.active(client, capability)
        return result
    except (VaultError, OSError) as exc:
        raise HTTPException(409, "Vault restore unavailable, stale or locked") from exc


@router.get("/archived")
async def archived_items(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    client, capability = access(request)
    try:
        result = await asyncio.to_thread(vault.catalog, client, capability, True)
        vault.active(client, capability)
        return {"items": result}
    except (VaultError, OSError, ValueError) as exc:
        raise HTTPException(409, "Archived catalog unavailable or locked") from exc


@router.post("/lifecycle")
async def lifecycle_action(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    client, capability = access(request)
    keys = {"action", "entry_id", "record_hash", "state_hash", "lease_id"}
    data = await body(request, keys | {"review_on", "approval_id"})
    if not keys <= data.keys() or any(len(data[key]) > 128 for key in keys) or len(data.get("review_on", "")) > 10:
        raise HTTPException(400, "Select one current vault entry and lifecycle action")
    if data["action"] not in {"archive", "restore", "review"} or (data["action"] == "restore" and "review_on" in data):
        raise HTTPException(400, "Unsupported lifecycle action")
    arguments = {key: data[key] for key in sorted(keys)}
    if data["action"] != "restore":
        arguments["review_on"] = data.get("review_on", "")
    arguments["client_id"] = client
    try:
        preview = await asyncio.to_thread(vault.lifecycle_action, client, capability, arguments)
        tier = PermissionTier.T4 if data["action"] == "archive" else PermissionTier.T2
        pending = await consent("vault_lifecycle_" + data["action"], arguments, data.get("approval_id"), preview, tier)
        if pending:
            return pending
        result = await asyncio.to_thread(vault.lifecycle_action, client, capability, arguments, data["approval_id"])
        vault.active(client, capability)
        return result
    except (VaultError, OSError) as exc:
        raise HTTPException(409, "Vault lifecycle unavailable, stale or locked; refresh and preview again") from exc


@router.post("/handoff/prepare")
async def prepare_handoff(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    client, capability = access(request)
    data = await body(request, {"lease_id", "mappings"})
    try:
        mappings = json.loads(data.get("mappings", ""))
        return await asyncio.to_thread(VaultHandoff(vault).prepare, client, capability, data.get("lease_id", ""), mappings)
    except (VaultError, OSError, ValueError) as exc:
        raise HTTPException(409, "Private handoff selection unavailable, invalid or stale") from exc


@router.post("/handoff/deliver")
async def deliver_handoff(request: Request, response: Response) -> dict[str, Any]:
    headers(response)
    client, capability = access(request)
    keys = {"plan_id", "plan_hash", "lease_id"}
    data = await body(request, keys | {"approval_id"})
    if not keys <= data.keys() or any(not 1 <= len(data[key]) <= 128 for key in keys):
        raise HTTPException(400, "Select one private handoff plan")
    arguments = {key: data[key] for key in sorted(keys)}
    arguments["client_id"] = client
    handoff = VaultHandoff(vault)
    try:
        preview = await asyncio.to_thread(handoff.deliver, client, capability, arguments)
        pending = await consent("vault_private_handoff", arguments, data.get("approval_id"), preview)
        if pending:
            return pending
        result = await asyncio.to_thread(handoff.deliver, client, capability, arguments, data["approval_id"])
        vault.active(client, capability)
        return result
    except (VaultError, OSError) as exc:
        raise HTTPException(409, "Private handoff unavailable, consumed, stale or locked; no replay is available") from exc
