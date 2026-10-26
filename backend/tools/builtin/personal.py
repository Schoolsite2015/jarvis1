"""Broker-managed personal facts and explicit document metadata operations."""

import asyncio
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from backend.security.permissions import PermissionTier
from backend.storage.memories import memory_manager, normalize_expiry, validate_memory
from backend.storage.personal import document_fingerprint, document_library, mutate_record
from backend.tools.base import BaseTool


class RememberMemoryTool(BaseTool):
    name = "remember_memory"
    description = "Save an explicitly selected non-sensitive fact or preference after approval."
    tier = PermissionTier.T2
    redacted_parameters = frozenset({"content", "category"})
    parameters_schema = {"type": "object", "properties": {"content": {"type": "string"}, "category": {"type": "string"}, "expires_at": {"type": ["string", "null"]}}, "required": ["content"]}

    async def dry_run(self, **kwargs: Any) -> dict[str, Any]:
        if not isinstance(kwargs.get("content"), str) or not isinstance(kwargs.get("category", "general"), str):
            raise ValueError("Memory content and category must be text")
        content, category = str(kwargs["content"]), str(kwargs.get("category", "general"))
        validate_memory(content, category)
        expiry = normalize_expiry(kwargs.get("expires_at"))
        return {"description": "Save this non-sensitive fact in local personal memory", "content": content,
                "category": category, "expires_at": expiry, "storage": "Local AppData SQLite; no vault or cloud upload"}

    async def execute(self, content: str = "", category: str = "general", expires_at: str | None = None, **kwargs: Any) -> dict[str, Any]:
        return await memory_manager.create_memory(content, category, expires_at=expires_at)


class UpdateMemoryTool(RememberMemoryTool):
    name = "update_memory"
    description = "Correct a saved memory or its retention after approval, preserving the prior record."
    parameters_schema = {"type": "object", "properties": {"memory_id": {"type": "string"}, "content": {"type": "string"}, "category": {"type": "string"}, "expires_at": {"type": ["string", "null"]}}, "required": ["memory_id", "content", "category"]}

    async def dry_run(self, **kwargs: Any) -> dict[str, Any]:
        existing = await memory_manager.get_memory(str(kwargs["memory_id"]))
        if not existing:
            raise LookupError("Memory unavailable")
        return dict(await super().dry_run(**kwargs), description="Correct this memory; the previous record is retained for rollback", previous=existing["content"])

    async def execute(self, content: str = "", category: str = "general", expires_at: str | None = None, *, memory_id: str = "", **kwargs: Any) -> dict[str, Any]:
        record = await memory_manager.update_memory(memory_id, content, category, expires_at, clear_expiry=True, user_approved=True)
        if not record:
            raise LookupError("Memory unavailable")
        return record


class ArchiveMemoryTool(BaseTool):
    name = "archive_memory"
    description = "Remove a memory from recall by reversible archive. Always requires T4 approval."
    tier = PermissionTier.T4
    parameters_schema = {"type": "object", "properties": {"memory_id": {"type": "string"}}, "required": ["memory_id"]}
    restore = False

    async def dry_run(self, **kwargs: Any) -> dict[str, Any]:
        record = await memory_manager.get_memory(str(kwargs["memory_id"]))
        if not record:
            raise LookupError("Memory unavailable")
        return {"description": "Restore this archived memory; its existing expiry still applies" if self.restore else "Archive this memory and exclude it from recall; no permanent deletion",
                "memory_id": record["id"], "content": record["content"], "category": record["category"]}

    async def execute(self, memory_id: str = "", **kwargs: Any) -> dict[str, Any]:
        record = await memory_manager.update_memory(memory_id, archived=not self.restore, user_approved=True if self.restore else None)
        if not record:
            raise LookupError("Memory unavailable")
        return record


class RestoreMemoryTool(ArchiveMemoryTool):
    name = "restore_memory"
    description = "Restore an explicitly selected archived memory after approval."
    tier = PermissionTier.T2
    restore = True


class RecallMemoryTool(BaseTool):
    name = "recall_memory"
    description = "Find up to five approved, non-expired personal facts relevant to a query."
    tier = PermissionTier.T0
    redacted_parameters = frozenset({"query"})
    parameters_schema = {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}

    async def execute(self, query: str = "", **kwargs: Any) -> dict[str, Any]:
        return {"memories": await memory_manager.search_memories(query), "retrieval": "local FTS5"}


def validate_document_metadata(title: str, category: str) -> None:
    if not 1 <= len(title.strip()) <= 150 or not re.fullmatch(r"[\w -]{1,50}", category):
        raise ValueError("Choose a 1–150 character document title and a 1–50 character category")


class RegisterDocumentTool(BaseTool):
    name = "register_library_document"
    description = "Catalog one explicitly selected document by path and verified hash. Never scans folders or reads text."
    tier = PermissionTier.T2
    redacted_parameters = frozenset({"source_path", "title", "category"})
    parameters_schema = {"type": "object", "properties": {key: {"type": "string"} for key in ("source_path", "title", "category", "expected_sha256")}, "required": ["source_path", "title", "category", "expected_sha256"]}

    async def _inspect(self, source_path: str, title: str, category: str, expected_sha256: str) -> dict[str, Any]:
        validate_document_metadata(title, category)
        info = await asyncio.to_thread(document_fingerprint, source_path)
        if info["sha256"] != expected_sha256:
            raise ValueError("Document changed since selection; inspect and approve it again")
        return info

    async def dry_run(self, **kwargs: Any) -> dict[str, Any]:
        info = await self._inspect(**{key: str(kwargs[key]) for key in self.parameters_schema["required"]})
        return dict(info, title=kwargs["title"], category=kwargs["category"],
                    description="Add this exact file reference to the local document catalog. No copy, text extraction, AI ingestion, or upload.")

    async def execute(self, source_path: str = "", title: str = "", category: str = "other", expected_sha256: str = "", **kwargs: Any) -> dict[str, Any]:
        info = await self._inspect(source_path, title, category, expected_sha256)
        now = datetime.now(UTC).isoformat()
        record_id = "doc-" + uuid.uuid4().hex[:12]
        await mutate_record(document_library.db, "document_library", record_id, "create", dict(
            info, title=title.strip(), category=category.strip().lower(), created_at=now, updated_at=now,
        ))
        return await document_library.get(record_id)


class ArchiveDocumentTool(BaseTool):
    name = "archive_library_document"
    description = "Archive one catalog entry after T4 approval; the original file is preserved."
    tier = PermissionTier.T4
    restore = False
    parameters_schema = {"type": "object", "properties": {"document_id": {"type": "string"}}, "required": ["document_id"]}

    async def dry_run(self, **kwargs: Any) -> dict[str, Any]:
        record = await document_library.get(str(kwargs["document_id"]))
        return {"description": "Restore this catalog entry" if self.restore else "Archive this catalog entry only. The original file will remain unchanged.",
                "document_id": record["id"], "title": record["title"], "source_path": record["source_path"]}

    async def execute(self, document_id: str = "", **kwargs: Any) -> dict[str, Any]:
        now = datetime.now(UTC).isoformat()
        await mutate_record(document_library.db, "document_library", document_id, "restore" if self.restore else "archive",
                            {"archived_at": None if self.restore else now, "updated_at": now})
        return await document_library.get(document_id)


class RestoreDocumentTool(ArchiveDocumentTool):
    name = "restore_library_document"
    description = "Restore a selected archived document catalog entry after approval."
    tier = PermissionTier.T2
    restore = True


class FindDocumentTool(BaseTool):
    name = "find_library_document"
    description = "Search only the user's explicitly selected document catalog by title/category. No disk scan."
    tier = PermissionTier.T0
    redacted_parameters = frozenset({"query"})
    parameters_schema = {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}

    async def execute(self, query: str = "", **kwargs: Any) -> dict[str, Any]:
        return {"documents": await document_library.list_documents(query)}
