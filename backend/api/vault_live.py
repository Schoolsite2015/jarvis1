"""Private, authenticated live workflow. No private value enters model tools/broker."""

import asyncio
import base64
import json
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from backend.api import vault as api
from backend.forms.live import live_forms
from backend.forms.live_schema import target_url
from backend.security.permissions import PermissionTier
from backend.storage.audit import audit_manager
from backend.vault.crypto import VaultError
from backend.vault.documents import PrivateDocuments

router = APIRouter(prefix="/live", route_class=api.PrivateRoute)


async def data(request: Request, keys: set[str], maximum: int = 64_000) -> dict[str, str]:
    raw = bytearray()
    try:
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > maximum:
                raise ValueError
        parsed = json.loads(raw)
        if not isinstance(parsed, dict) or set(parsed) - keys or any(not isinstance(v, str) for v in parsed.values()):
            raise ValueError
        for value in parsed.values():
            value.encode("utf-8")
        return parsed
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise HTTPException(400, "Invalid private workflow request") from exc
    finally:
        raw[:] = b"\0" * len(raw)


@router.post("/documents/stage")
async def stage_document(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    body = await data(request, {"name", "bytes", "doc_type", "source_label"}, 15 * 1024 * 1024)
    try:
        raw = base64.b64decode(body.get("bytes", ""), validate=True)
        return await asyncio.to_thread(
            PrivateDocuments(api.vault).stage,
            client,
            capability,
            body.get("name", ""),
            raw,
            body.get("doc_type", "other"),
            body.get("source_label", "manual_upload"),
        )
    except (VaultError, OSError, ValueError) as exc:
        raise HTTPException(409, "Private document intake unavailable; no content was logged or indexed") from exc


@router.post("/documents/commit")
async def commit_document(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    body = await data(request, {"document_id", "document_hash", "lease_id", "approval_id"})
    args = {key: body.get(key, "") for key in ("document_id", "document_hash", "lease_id")}
    args["client_id"] = client
    try:
        documents = PrivateDocuments(api.vault)
        preview = await asyncio.to_thread(documents.draft, client, capability, args)
        pending = await api.consent("vault_document_save", args, body.get("approval_id"), preview)
        if pending:
            return pending
        return await asyncio.to_thread(documents.draft, client, capability, args, body["approval_id"])
    except (VaultError, OSError, KeyError) as exc:
        raise HTTPException(409, "Private document save unavailable or expired") from exc


@router.post("/documents/extract")
async def extract_document(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    body = await data(request, {"document_id"})
    try:
        if uuid.UUID(body.get("document_id", "")).hex != body.get("document_id"):
            raise VaultError("Invalid document selection")
        await audit_manager.log_audit("T0", "vault_document_extract", "attempt", body.get("document_id", ""), "private_form_hud")
        return await PrivateDocuments(api.vault).extract(client, capability, body.get("document_id", ""))
    except (VaultError, OSError, ValueError) as exc:
        raise HTTPException(409, "Private extraction unavailable or locked") from exc


@router.post("/documents/list")
async def document_catalog(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    await data(request, set())
    try:
        docs_svc = PrivateDocuments(api.vault)
        return {
            "documents": await asyncio.to_thread(docs_svc.catalog, client, capability),
            "metadata": await asyncio.to_thread(docs_svc.catalog_detailed, client, capability),
        }
    except (VaultError, OSError) as exc:
        raise HTTPException(409, "Private document catalog unavailable or locked") from exc


@router.post("/open")
async def open_form(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    body = await data(request, {"url", "lease_id", "approval_id"})
    try:
        api.vault.active(client, capability)
        url, origin = target_url(body.get("url", ""))
        args = {"url": url, "origin": origin, "client_id": client, "lease_id": body.get("lease_id", "")}
        if api.vault.active(client, capability)["id"] != args["lease_id"]:
            raise VaultError("Private session changed")
        pending = await api.consent("live_form_open", args, body.get("approval_id"), {
            "description": "Open this exact real website in a visible isolated browser for this task. Only this HTTPS origin is allowed. Inspect actual fields; no data filling, uploads or submission yet. Browser capture stays shielded until this owned browser closes.", "url": url})
        if pending:
            return pending
        return await live_forms.open(api.vault, client, capability, url, body["approval_id"])
    except (VaultError, OSError, ValueError) as exc:
        raise HTTPException(409, str(exc) if isinstance(exc, VaultError) else "Live website could not be opened; existing data preserved") from exc


SESSION_KEYS = {"session_id", "session_access"}


@router.post("/inspect")
async def inspect_form(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    body = await data(request, SESSION_KEYS)
    try:
        lease = api.vault.active(client, capability)
        expires_in = api.vault.keepalive(client, capability, lease["id"])["expires_in"]
        res = await live_forms.inspect(live_forms.owned(client, body))
        return {**res, "expires_in": expires_in}
    except (VaultError, OSError) as exc:
        raise HTTPException(409, str(exc) if isinstance(exc, VaultError) else "Live form inspection unavailable, closed or locked") from exc


@router.post("/map")
async def map_form(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    body = await data(request, SESSION_KEYS)
    try:
        return await live_forms.map_current(api.vault, client, capability, body)
    except (VaultError, OSError) as exc:
        raise HTTPException(409, str(exc) if isinstance(exc, VaultError) else "Live form mapping unavailable, closed or locked") from exc


@router.post("/validate")
async def validate_form(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    body = await data(request, SESSION_KEYS | {"mappings"})
    try:
        return await live_forms.validate_current(api.vault, client, capability, body)
    except (VaultError, OSError, ValueError) as exc:
        raise HTTPException(409, str(exc) if isinstance(exc, VaultError) else "Live form validation unavailable") from exc


@router.post("/pause")
async def pause_form(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    body = await data(request, SESSION_KEYS)
    try:
        api.vault.active(client, capability)
        return live_forms.pause(client, body)
    except (VaultError, OSError) as exc:
        raise HTTPException(409, str(exc) if isinstance(exc, VaultError) else "Live form pause unavailable") from exc


@router.post("/resume")
async def resume_form(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    body = await data(request, SESSION_KEYS)
    try:
        api.vault.active(client, capability)
        return live_forms.resume(client, body)
    except (VaultError, OSError) as exc:
        raise HTTPException(409, str(exc) if isinstance(exc, VaultError) else "Live form resume unavailable") from exc


@router.post("/state")
async def form_state(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    body = await data(request, SESSION_KEYS)
    try:
        api.vault.active(client, capability)
        return live_forms.dashboard_status(client, body, capability=capability)
    except (VaultError, OSError) as exc:
        raise HTTPException(409, str(exc) if isinstance(exc, VaultError) else "Live form state unavailable") from exc


@router.post("/prepare")
async def prepare_action(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    body = await data(request, SESSION_KEYS | {"mode", "action_id", "mappings", "guardian_confirmed"})
    try:
        return await live_forms.prepare(api.vault, client, capability, body)
    except (VaultError, OSError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(409, str(exc) if isinstance(exc, VaultError) else "Live mapping or page action unavailable; inspect and correct the selection") from exc


@router.post("/execute")
async def execute_action(request: Request) -> dict[str, Any]:
    client, capability = api.access(request)
    body = await data(request, SESSION_KEYS | {"plan_id", "plan_hash", "lease_id", "approval_id"})
    try:
        preview = await live_forms.plan(api.vault, client, capability, body)
        args = {key: body.get(key, "") for key in ("plan_id", "plan_hash", "lease_id", "session_id")}
        args["client_id"] = client
        args["origin"] = preview["origin"]
        private_preview = preview.pop("private_preview")
        action_label = preview.pop("action_label")
        expires_in = preview.pop("expires_in", None)
        pending = await api.consent("live_form_" + preview["mode"], args, body.get("approval_id"), preview, PermissionTier.T3)
        if pending:
            return {**pending, "private_preview": private_preview, "action_label": action_label, "expires_in": expires_in}
        return await live_forms.plan(api.vault, client, capability, body, body["approval_id"])
    except (VaultError, OSError, ValueError, KeyError) as exc:
        raise HTTPException(409, str(exc) if isinstance(exc, VaultError) else "Live action unavailable, consumed or changed; inspect before preparing another batch") from exc


@router.post("/close")
async def close_form(request: Request) -> dict[str, Any]:
    client, _ = api.access(request)
    body = await data(request, SESSION_KEYS)
    try:
        return await live_forms.close(client, body)
    except (VaultError, OSError) as exc:
        raise HTTPException(409, "Owned browser close unavailable; private shield remains latched") from exc
