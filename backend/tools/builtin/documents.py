"""Broker-gated ingestion and source-cited local document search."""

import asyncio
import re
from pathlib import Path
from typing import Any

from backend.documents.text import SUPPORTED_TEXT_TYPES, ExtractionError
from backend.security.permissions import PermissionTier
from backend.storage.document_index import document_index
from backend.storage.personal import document_fingerprint, document_library
from backend.tools.base import BaseTool


class IndexLibraryDocumentTool(BaseTool):
    name = "index_library_document"
    description = "Extract one selected catalog document into a local text search index after exact approval. Supports TXT, PDF text layers and DOCX; no OCR or cloud upload."
    tier = PermissionTier.T2
    require_exact_approval = True
    timeout_seconds = 25.0
    parameters_schema = {"type": "object", "properties": {"document_id": {"type": "string"}, "expected_sha256": {"type": "string"}}, "required": ["document_id", "expected_sha256"]}

    async def dry_run(self, **kwargs: Any) -> dict[str, Any]:
        record = await document_library.get(str(kwargs["document_id"]))
        if record["archived_at"]:
            raise ExtractionError("Restore the catalog record before indexing")
        if Path(record["source_path"]).suffix.lower() not in SUPPORTED_TEXT_TYPES:
            raise ExtractionError("OCR is unavailable here; images remain reference-only")
        if not re.fullmatch(r"[0-9a-f]{64}", str(kwargs["expected_sha256"])):
            raise ValueError("An exact SHA-256 is required")
        actual = await asyncio.to_thread(document_fingerprint, record["source_path"])
        if actual["sha256"] != kwargs["expected_sha256"]:
            raise ExtractionError("Document changed since selection; inspect and approve it again")
        return {"description": "Extract this exact document into local text search and update its reference hash. Previous local index and metadata are retained for recovery.",
                "document_id": record["id"], "title": record["title"], "source_path": record["source_path"],
                "previous_sha256": record["sha256"], "sha256": actual["sha256"], "size_bytes": actual["size_bytes"],
                "privacy": "Extracted text is stored in ordinary local AppData SQLite. No encrypted vault, cloud upload, or automatic model ingestion. Recognizable secrets/IDs are refused.",
                "limits": "25 MiB file; 100 PDF pages; 200,000 text characters; parser 15 seconds / 512 MiB"}

    async def execute(self, document_id: str = "", expected_sha256: str = "", **kwargs: Any) -> dict[str, Any]:
        return await document_index.index(document_id, expected_sha256)


class SearchLibraryTextTool(BaseTool):
    name = "search_indexed_documents"
    description = "Search approved extracted document text locally. Returns verified source locations and untrusted excerpts; changed/missing/archived sources are excluded."
    tier = PermissionTier.T0
    untrusted_output = True
    redacted_parameters = frozenset({"query"})
    timeout_seconds = 25.0
    parameters_schema = {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}, "document_id": {"type": ["string", "null"]}}, "required": ["query"]}

    async def execute(self, query: str = "", limit: int = 5, document_id: str | None = None, **kwargs: Any) -> dict[str, Any]:
        return await document_index.search(query, limit, document_id)
