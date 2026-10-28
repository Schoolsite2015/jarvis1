"""Bounded schema snapshots, source-backed proposals, and immutable local review sheets."""

import asyncio
import hashlib
import json
import re
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError

from backend.forms.browser import inspect_browser, schema_hash
from backend.forms.models import Mapping, ReviewInput
from backend.forms.schema import inspect_markup, target_value
from backend.security.kill_switch import kill_switch
from backend.storage.database import DatabaseManager
from backend.storage.document_index import document_index
from backend.storage.memories import detect_sensitive_data, memory_manager, recallable
from backend.storage.personal import document_fingerprint, document_library


def memory_hash(record: dict[str, Any]) -> str:
    data = {key: record.get(key) for key in ("id", "content", "category", "updated_at", "expires_at", "archived_at", "sensitivity", "user_approved")}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def document_hash(record: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps({key: record[key] for key in ("id", "content", "source_sha256")}, sort_keys=True).encode()).hexdigest()


def active_memory(record: dict[str, Any] | None) -> bool:
    return bool(record and record["user_approved"] and not record["archived_at"] and recallable(record))


def review_hash(record: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()


def mapping_changes(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> list[dict[str, Any]]:
    old = {item["field_id"]: item for item in before}
    new = {item["field_id"]: item for item in after}
    changes = []
    for field_id in dict.fromkeys([*old, *new]):
        if old.get(field_id) == new.get(field_id):
            continue
        item = new.get(field_id) or old[field_id]
        changes.append({"field_id": field_id, "label": item["label"],
                        "change": "added" if field_id not in old else "removed" if field_id not in new else "changed",
                        "before": old.get(field_id), "after": new.get(field_id)})
    return changes


class FormReviews:
    def __init__(self) -> None:
        self.inspections: dict[str, dict[str, Any]] = {}

    @property
    def db(self) -> DatabaseManager:
        return document_library.db

    def remember_inspection(self, snapshot: dict[str, Any]) -> str:
        now = time.monotonic()
        self.inspections = {key: value for key, value in self.inspections.items() if now - value["created"] < 300}
        if len(self.inspections) >= 20:
            self.inspections.pop(next(iter(self.inspections)))
        identifier = uuid.uuid4().hex
        self.inspections[identifier] = dict(snapshot, inspection_id=identifier, created=now)
        return identifier

    async def inspect(self, mode: str = "pasted", markup: str = "", form_index: int = 0) -> dict[str, Any]:
        if kill_switch.is_halted or not isinstance(form_index, int) or not 0 <= form_index <= 9:
            raise ValueError("Emergency stop is active or form index is invalid")
        if mode == "browser":
            inspected = await inspect_browser(form_index)
        elif mode == "pasted":
            fields = inspect_markup(markup, form_index)
            inspected = {"fields": fields, "schema_hash": schema_hash(fields, "pasted"), "source_label": "Pasted form schema (not a live page)"}
        else:
            raise ValueError("Choose browser or pasted form inspection")
        identifier = self.remember_inspection(dict(inspected, mode=mode, form_index=form_index))
        snapshot = self.inspections[identifier]
        memories = [record for record in await memory_manager.list_memories(limit=100) if active_memory(record)]
        suggestions = []
        aliases = {"name": {"name", "full name", "applicant name", "student name", "candidate name"},
                   "language": {"language", "preferred language"}, "education": {"qualification", "education", "highest qualification"}}
        for field in snapshot["fields"]:
            key = " ".join(re.findall(r"[a-z]+", field["label"].lower()))
            candidates = []
            for record in memories:
                if key not in aliases.get(record["category"], set()) or field["blocked_reason"]:
                    continue
                try:
                    target_value(field, record["content"])
                except ValueError:
                    continue
                candidates.append({"field_id": field["field_id"], "kind": "memory", "quote": record["content"],
                                   "source_id": record["id"], "source_hash": memory_hash(record)})
            if len(candidates) == 1:
                suggestions.append(candidates[0])
        return {key: snapshot[key] for key in ("inspection_id", "mode", "source_label", "schema_hash", "fields")} | {
            "suggestions": suggestions, "expires_in_seconds": 300, "review_only": True}

    async def revise(self, review_id: str) -> dict[str, Any]:
        if kill_switch.is_halted:
            raise ValueError("Emergency stop is active")
        row = await self.db.fetch_one("SELECT * FROM form_reviews WHERE id=?", (review_id,))
        if not row:
            raise LookupError("Saved review unavailable")
        saved = json.loads(row["review_json"])
        suggestions, excluded = [], []
        checked: dict[str, str] = {}
        fields = {field["field_id"]: field for field in saved["fields"]}
        for item in saved["mappings"]:
            try:
                mapping = Mapping(field_id=item["field_id"], **{key: item["source"].get(key, "") for key in ("kind", "quote", "source_id", "source_hash")})
                await self.resolve(mapping, checked)
                if target_value(fields[mapping.field_id], mapping.quote) != item["value"]:
                    raise ValueError("Saved mapping no longer matches its field")
                suggestions.append(mapping.model_dump())
            except (ValueError, OSError):
                excluded.append({"field_id": item["field_id"], "label": item["label"],
                                 "reason": "Saved source or value changed or is unavailable; choose a source again"})
        if kill_switch.is_halted:
            raise ValueError("Emergency stop is active")
        snapshot = {"mode": "saved", "fields": saved["fields"], "schema_hash": saved["schema_hash"],
                    "source_label": f"Saved schema from {review_id} (not a live form)",
                    "parent_review_id": review_id, "parent_hash": review_hash(row)}
        identifier = self.remember_inspection(snapshot)
        return {"inspection_id": identifier, **{key: snapshot[key] for key in ("mode", "fields", "schema_hash", "source_label", "parent_review_id")},
                "suggestions": suggestions, "excluded_mappings": excluded, "expires_in_seconds": 300, "review_only": True}

    async def sources(self, query: str) -> dict[str, Any]:
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 200:
            raise ValueError("Source search requires 1–200 characters")
        memories = await memory_manager.search_memories(query, limit=5)
        indexed = await document_index.search(query, limit=5)
        candidates = [{"kind": "memory", "source_id": record["id"], "source_hash": memory_hash(record),
                       "quote": record["content"][:250], "label": "Saved " + record["category"] + " fact"} for record in memories]
        for hit in indexed["results"]:
            row = await self.db.fetch_one("SELECT c.*,i.source_sha256 FROM library_chunks c JOIN library_index i ON i.document_id=c.document_id WHERE c.id=?", (hit["chunk_id"],))
            if row and row["source_sha256"] == hit["source_sha256"]:
                candidates.append({"kind": "document", "source_id": row["id"], "source_hash": document_hash(row),
                                   "quote": hit["excerpt"], "label": hit["title"] + " · " + hit["location"]})
        return {"candidates": candidates, "excluded_sources": indexed["excluded_sources"], "untrusted": True}

    async def resolve(self, mapping: Mapping, checked: dict[str, str]) -> dict[str, Any]:
        if detect_sensitive_data(mapping.quote):
            raise ValueError("Sensitive values require manual handling; vault-to-form transfer is unavailable")
        if mapping.kind == "manual":
            return {"kind": "manual", "label": "User-entered value; not independently verified", "quote": mapping.quote}
        if mapping.kind == "memory":
            record = await memory_manager.get_memory(mapping.source_id)
            if not active_memory(record) or record is None or memory_hash(record) != mapping.source_hash or mapping.quote not in record["content"]:
                raise ValueError("Saved fact changed, expired, was archived, or does not contain the exact value")
            return {"kind": "memory", "label": "Saved " + record["category"] + " fact", "source_id": record["id"],
                    "source_hash": memory_hash(record), "quote": mapping.quote, "updated_at": record["updated_at"]}
        row = await self.db.fetch_one("""SELECT c.*,i.source_sha256,i.indexed_at,d.title,d.archived_at,d.source_path,d.sha256 AS catalog_sha256
            FROM library_chunks c JOIN library_index i ON i.document_id=c.document_id
            JOIN document_library d ON d.id=c.document_id WHERE c.id=?""", (mapping.source_id,))
        if not row or row["archived_at"] or row["catalog_sha256"] != row["source_sha256"] or document_hash(row) != mapping.source_hash or mapping.quote not in row["content"]:
            raise ValueError("Document source changed, was archived, or does not contain the exact value")
        document_id = row["document_id"]
        if document_id not in checked:
            if len(checked) >= 5:
                raise ValueError("A review may reference at most five documents")
            checked[document_id] = (await asyncio.to_thread(document_fingerprint, row["source_path"]))["sha256"]
        if checked[document_id] != row["source_sha256"]:
            raise ValueError("Document source changed or is unavailable")
        return {"kind": "document", "label": row["title"], "source_id": row["id"], "source_hash": document_hash(row),
                "quote": mapping.quote, "document_id": document_id, "document_sha256": row["source_sha256"], "location": row["location"]}

    async def prepare(self, arguments: dict[str, Any]) -> dict[str, Any]:
        try:
            request = ReviewInput.model_validate(arguments)
        except ValidationError:
            raise ValueError("Invalid review mapping; choose at most 20 bounded non-sensitive values") from None
        snapshot = self.inspections.get(request.inspection_id)
        if not snapshot or time.monotonic() - snapshot["created"] >= 300:
            raise ValueError("Form inspection expired or backend restarted; inspect the form again")
        if kill_switch.is_halted:
            raise ValueError("Emergency stop is active")
        if snapshot["mode"] == "browser":
            current = await inspect_browser(snapshot["form_index"])
            if current["page"] is not snapshot["page"] or current["schema_hash"] != snapshot["schema_hash"]:
                raise ValueError("Browser form changed; inspect and prepare a new review")
        fields = {field["field_id"]: field for field in snapshot["fields"]}
        mapped: list[dict[str, Any]] = []
        checked: dict[str, str] = {}
        seen = set()
        for mapping in request.mappings:
            if mapping.field_id in seen or mapping.field_id not in fields:
                raise ValueError("Each selected field must exist and be mapped only once")
            seen.add(mapping.field_id)
            field = fields[mapping.field_id]
            resolved = await self.resolve(mapping, checked)
            mapped.append({"field_id": field["field_id"], "label": field["label"], "value": target_value(field, mapping.quote), "source": resolved})
        missing = [field["label"] for field in snapshot["fields"] if field["required"] and field["field_id"] not in seen]
        prepared = {"inspection_id": request.inspection_id, "source_kind": snapshot["mode"], "source_label": snapshot["source_label"],
                    "schema_hash": snapshot["schema_hash"], "fields": snapshot["fields"], "mappings": mapped,
                    "unmapped_required": missing, "review_only": True}
        if snapshot.get("parent_review_id"):
            parent = await self.db.fetch_one("SELECT * FROM form_reviews WHERE id=?", (snapshot["parent_review_id"],))
            if not parent or review_hash(parent) != snapshot["parent_hash"]:
                raise ValueError("Original review changed or is unavailable; load a fresh revision")
            changes = mapping_changes(json.loads(parent["review_json"])["mappings"], mapped)
            if not changes:
                raise ValueError("No review changes detected; keep the existing sheet")
            prepared.update(parent_review_id=parent["id"], parent_hash=snapshot["parent_hash"], changes=changes)
        return prepared

    async def save(self, arguments: dict[str, Any]) -> dict[str, Any]:
        prepared = await self.prepare(arguments)
        identifier = "review-" + uuid.uuid4().hex[:12]
        now = datetime.now(UTC).isoformat()

        def transaction() -> None:
            connection = self.db.get_connection()
            try:
                connection.execute("BEGIN IMMEDIATE")
                if prepared.get("parent_review_id"):
                    parent = connection.execute("SELECT * FROM form_reviews WHERE id=?", (prepared["parent_review_id"],)).fetchone()
                    if not parent or review_hash(dict(parent)) != prepared["parent_hash"]:
                        raise ValueError("Original review changed or is unavailable; revision was not saved")
                connection.execute("INSERT INTO personal_revisions VALUES(?,?,?,?,?,?)", (
                    uuid.uuid4().hex, "form_reviews", identifier, "create", "null", now))
                connection.execute("INSERT INTO form_reviews(id,source_kind,source_label,schema_hash,review_json,mapping_count,created_at,parent_review_id) VALUES(?,?,?,?,?,?,?,?)", (
                    identifier, prepared["source_kind"], prepared["source_label"], prepared["schema_hash"],
                    json.dumps(prepared), len(prepared["mappings"]), now, prepared.get("parent_review_id"),
                ))
                if kill_switch.is_halted:
                    raise ValueError("Emergency stop is active; review was not saved")
                connection.commit()
            except BaseException:
                connection.rollback()
                raise
            finally:
                connection.close()

        await asyncio.to_thread(transaction)
        return {"id": identifier, "created_at": now, **prepared}

    async def list_reviews(self) -> list[dict[str, Any]]:
        return await self.db.fetch_all("SELECT id,source_kind,source_label,schema_hash,mapping_count,created_at,parent_review_id FROM form_reviews ORDER BY created_at DESC LIMIT 30")

    async def get(self, identifier: str, verify: bool = False) -> dict[str, Any]:
        row = await self.db.fetch_one("SELECT * FROM form_reviews WHERE id=?", (identifier,))
        if not row:
            raise LookupError("Saved review unavailable")
        result = {"id": identifier, "created_at": row["created_at"], **json.loads(row["review_json"])}
        result["parent_review_id"] = row["parent_review_id"]
        result["derived_reviews"] = await self.db.fetch_all("SELECT id,created_at,mapping_count FROM form_reviews WHERE parent_review_id=? ORDER BY created_at DESC LIMIT 20", (identifier,))
        if verify:
            if kill_switch.is_halted:
                raise ValueError("Emergency stop is active; source verification is paused")
            statuses = []
            checked: dict[str, str] = {}
            for item in result["mappings"]:
                source = item["source"]
                try:
                    mapping = Mapping(field_id=item["field_id"], **{key: source.get(key, "") for key in ("kind", "quote", "source_id", "source_hash")})
                    await self.resolve(mapping, checked)
                    status = "manual; no independent verification" if mapping.kind == "manual" else "current"
                except (ValueError, OSError):
                    status = "changed_or_unavailable"
                statuses.append({"field_id": item["field_id"], "status": status})
            result["source_statuses"] = statuses
        result["form_status"] = "saved schema snapshot; no live form approval or submission"
        return result


form_reviews = FormReviews()
