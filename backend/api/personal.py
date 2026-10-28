"""Authenticated Personal Center API; all state changes share the tool broker."""

import asyncio
import json
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.core.config import get_settings
from backend.operator.execution import execute_once
from backend.security.permissions import AutonomyLevel
from backend.storage.memories import memory_manager
from backend.storage.personal import document_fingerprint, document_library
from backend.tools.allowlist import SecurityValidationError
from backend.tools.executor import tool_executor

router = APIRouter(prefix="/personal")
PERSONAL_TOOLS = {"remember_memory", "update_memory", "archive_memory", "restore_memory",
                  "register_library_document", "archive_library_document", "restore_library_document", "index_library_document"}


class PersonalAction(BaseModel):
    tool_name: str
    arguments: dict[str, Any]
    approval_id: str | None = None
    task_id: str = Field(default_factory=lambda: str(uuid.uuid4()), min_length=1, max_length=64)


async def run_personal_action(tool_name: str, arguments: dict[str, Any], approval_id: str | None = None,
                              task_id: str | None = None) -> dict[str, Any]:
    if tool_name not in PERSONAL_TOOLS:
        raise HTTPException(400, "Unsupported Personal Center action")
    payload = json.dumps({"tool": tool_name, "arguments": arguments}, sort_keys=True)
    if len(payload) > 8000:
        raise HTTPException(400, "Personal action exceeds the size limit")

    async def execute() -> dict[str, Any]:
        try:
            result = await tool_executor.execute_tool(tool_name, arguments, approval_id=approval_id,
                autonomy_level=AutonomyLevel(get_settings().security.autonomy_level), caller="personal_center")
            return result.model_dump(mode="json")
        except (ValueError, LookupError, OSError) as exc:
            return {"success": False, "error": str(exc)}

    return await execute_once("personal:" + (task_id or str(uuid.uuid4())) + ":" + (approval_id or "preview"), payload, execute)


@router.get("/center")
async def personal_center(query: str = "", include_archived: bool = False) -> dict[str, Any]:
    return {"memories": await memory_manager.list_memories(limit=100, include_archived=include_archived),
            "documents": await document_library.list_documents(query, include_archived),
            "retrieval": "local FTS5, maximum five approved active facts", "vault": "Private Vault HUD only; no memory retrieval or form autofill"}


@router.post("/actions")
async def personal_action(request: PersonalAction) -> dict[str, Any]:
    return await run_personal_action(request.tool_name, request.arguments, request.approval_id, request.task_id)


class InspectDocument(BaseModel):
    source_path: str = Field(min_length=3, max_length=1000)


@router.post("/documents/inspect")
async def inspect_document(request: InspectDocument) -> dict[str, Any]:
    try:
        return await asyncio.to_thread(document_fingerprint, request.source_path)
    except (OSError, ValueError, SecurityValidationError, RuntimeError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/documents/{document_id}/verify")
async def verify_document(document_id: str) -> dict[str, Any]:
    try:
        return await document_library.verify(document_id)
    except LookupError as exc:
        raise HTTPException(404, "Document record unavailable") from exc


class SearchDocuments(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    limit: int = Field(default=5, ge=1, le=5)
    document_id: str | None = Field(default=None, max_length=64)


@router.post("/documents/search")
async def search_documents(request: SearchDocuments) -> dict[str, Any]:
    result = await tool_executor.execute_tool("search_indexed_documents", request.model_dump(),
        autonomy_level=AutonomyLevel(get_settings().security.autonomy_level), caller="document_search")
    return result.model_dump(mode="json")
