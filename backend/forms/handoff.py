"""Exact-approved handoff to a separate local static form sandbox, never the source tab."""

import asyncio
import hashlib
import json
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.forms.browser import inspect_browser
from backend.forms.models import Mapping
from backend.forms.review import form_reviews, review_hash
from backend.forms.sandbox import FormSandbox, local_target
from backend.forms.schema import target_value
from backend.security.kill_switch import kill_switch


class HandoffInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    handoff_id: str = Field(min_length=1, max_length=64)
    plan_hash: str = Field(min_length=64, max_length=64)
    field_ids: list[str] = Field(min_length=1, max_length=20)


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def same_field(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return all(left.get(key) == right.get(key) for key in ("type", "label", "name", "dom_id"))


class FormHandoffs:
    def __init__(self) -> None:
        self.plans: dict[str, dict[str, Any]] = {}
        self.sandbox: FormSandbox | None = None
        self.live_id: str | None = None
        self.active_id: str | None = None
        self.stopped = False

    async def prepare(self, review_id: str, form_index: int = 0) -> dict[str, Any]:
        if not isinstance(review_id, str) or not 1 <= len(review_id) <= 64 or not isinstance(form_index, int) or not 0 <= form_index <= 9:
            raise ValueError("Choose one saved review and a form index from 0 to 9")
        current = await inspect_browser(form_index)
        url = local_target(current["page"].url)
        row = await form_reviews.db.fetch_one("SELECT * FROM form_reviews WHERE id=?", (review_id,))
        if not row:
            raise ValueError("Saved review unavailable")
        saved = json.loads(row["review_json"])
        originals = {item["field_id"]: item for item in saved["fields"]}
        candidates, excluded = [], []
        checked: dict[str, str] = {}
        for item in saved["mappings"]:
            matching = [field for field in current["fields"] if not field["blocked_reason"] and same_field(originals[item["field_id"]], field)]
            try:
                if len(matching) != 1:
                    raise ValueError("No unique field match")
                mapping = Mapping(field_id=item["field_id"], **{key: item["source"].get(key, "") for key in ("kind", "quote", "source_id", "source_hash")})
                source = await form_reviews.resolve(mapping, checked)
                if target_value(matching[0], mapping.quote) != item["value"]:
                    raise ValueError("Field options or constraints changed")
                candidates.append({"field_id": matching[0]["field_id"], "label": matching[0]["label"], "value": item["value"], "source": source})
            except (ValueError, OSError):
                excluded.append({"label": item["label"], "reason": "Source stale, field ambiguous, or target incompatible; manual handling required"})
        if not candidates or len({item["field_id"] for item in candidates}) != len(candidates):
            raise ValueError("No unique compatible handoff mappings; inspect and correct the review first")
        if kill_switch.is_halted:
            raise ValueError("Emergency stop is active")
        plan = {"review_id": review_id, "review_hash": review_hash(row), "target_url": url, "form_index": form_index,
                "schema_hash": current["schema_hash"], "fields": current["fields"], "mappings": candidates, "excluded": excluded}
        now = time.monotonic()
        self.plans = {key: item for key, item in self.plans.items() if now - item["created"] < 300}
        if len(self.plans) >= 10:
            self.plans.pop(next(iter(self.plans)))
        identifier = uuid.uuid4().hex
        public = {"handoff_id": identifier, "plan_hash": digest(plan), **plan, "expires_in_seconds": 300,
                  "scope": "Separate static local sandbox; JavaScript disabled; browser network and submission blocked"}
        self.plans[identifier] = {**public, "created": now, "source_page": current["page"]}
        return public

    async def validate(self, arguments: dict[str, Any], allow_active: str | None = None) -> tuple[HandoffInput, dict[str, Any], list[dict[str, Any]]]:
        try:
            request = HandoffInput.model_validate(arguments)
        except ValidationError:
            raise ValueError("Invalid sandbox handoff selection") from None
        plan = self.plans.get(request.handoff_id)
        if not plan or time.monotonic() - plan["created"] >= 300 or request.plan_hash != plan["plan_hash"]:
            raise ValueError("Handoff plan expired, changed, or backend restarted; prepare it again")
        if kill_switch.is_halted or self.active_id not in (None, allow_active):
            raise ValueError("Emergency stop or another sandbox handoff is active")
        current = await inspect_browser(plan["form_index"])
        if current["page"] is not plan["source_page"] or current["page"].url != plan["target_url"] or current["schema_hash"] != plan["schema_hash"]:
            raise ValueError("Source tab or target form changed; prepare a new handoff")
        row = await form_reviews.db.fetch_one("SELECT * FROM form_reviews WHERE id=?", (plan["review_id"],))
        if not row or review_hash(row) != plan["review_hash"]:
            raise ValueError("Saved review changed or is unavailable")
        chosen = set(request.field_ids)
        selected = [item for item in plan["mappings"] if item["field_id"] in chosen]
        if len(chosen) != len(request.field_ids) or len(selected) != len(chosen):
            raise ValueError("Choose each prepared handoff field at most once")
        checked: dict[str, str] = {}
        for item in selected:
            mapping = Mapping(field_id=item["field_id"], **{key: item["source"].get(key, "") for key in ("kind", "quote", "source_id", "source_hash")})
            await form_reviews.resolve(mapping, checked)
        return request, plan, selected

    async def preview(self, arguments: dict[str, Any]) -> dict[str, Any]:
        _, plan, selected = await self.validate(arguments)
        return {"description": "Fetch this local target once without cookies, open a separate script-disabled sandbox, snapshot and fill these fields there. The source tab stays unchanged. The previous handoff sandbox will close.",
                "target_url": plan["target_url"], "scope": plan["scope"], "mappings": selected,
                "unmapped_required": [item["label"] for item in plan["fields"] if item["required"] and item["field_id"] not in {entry["field_id"] for entry in selected}],
                "privacy": "Only selected non-sensitive sandbox values are snapshotted in local AppData SQLite. No upload, login, live-tab filling or submission."}

    async def apply(self, arguments: dict[str, Any]) -> dict[str, Any]:
        request, plan, selected = await self.validate(arguments)
        now = datetime.now(UTC).isoformat()
        request_hash = digest({"plan_hash": request.plan_hash, "field_ids": sorted(request.field_ids)})

        def claim() -> dict[str, Any] | None:
            connection = form_reviews.db.get_connection()
            try:
                connection.execute("BEGIN IMMEDIATE")
                existing = connection.execute("SELECT * FROM form_handoffs WHERE id=?", (request.handoff_id,)).fetchone()
                if existing:
                    return dict(existing)
                review = connection.execute("SELECT * FROM form_reviews WHERE id=?", (plan["review_id"],)).fetchone()
                if not review or review_hash(dict(review)) != plan["review_hash"]:
                    raise ValueError("Saved review changed; handoff was not started")
                connection.execute("INSERT INTO form_handoffs(id,review_id,request_hash,status,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                    (request.handoff_id, plan["review_id"], request_hash, "claimed", now, now))
                connection.commit()
                return None
            finally:
                connection.close()

        if self.active_id:
            raise ValueError("Another sandbox handoff is active")
        self.active_id, self.stopped = request.handoff_id, False
        try:
            previous = await asyncio.to_thread(claim)
        except BaseException:
            self.active_id = None
            raise
        if previous:
            self.active_id = None
            if previous["request_hash"] != request_hash:
                raise ValueError("Handoff already claimed with a different selection")
            return {**(json.loads(previous["result_json"]) if previous["result_json"] else {"status": "in_progress_or_interrupted", "id": request.handoff_id}), "duplicate": True}
        verified: list[str] = []
        result: dict[str, Any] = {"id": request.handoff_id, "status": "aborted", "verified_fields": verified, "source_tab_unchanged": True}
        try:
            if self.sandbox and not await self.sandbox.close():
                raise ValueError("Previous sandbox close could not be confirmed")
            self.live_id = None
            self.sandbox = FormSandbox(lambda: self.stopped)
            browser = plan["source_page"].context.browser
            if browser is None:
                raise ValueError("Isolated browser unavailable")
            await self.sandbox.load(browser, plan["target_url"])
            current = await self.sandbox.inspect(plan["form_index"], plan["target_url"])
            if current["schema_hash"] != plan["schema_hash"]:
                raise ValueError("Fetched sandbox schema differs from the inspected target")
            before = [{"field_id": item["field_id"], "value": await self.sandbox.read(plan["form_index"], item["field_id"])} for item in selected]
            snapshot = {"target_url": plan["target_url"], "form_index": plan["form_index"], "schema_hash": plan["schema_hash"], "before": before, "mappings": selected}
            saved_snapshot = await form_reviews.db.execute_query("UPDATE form_handoffs SET snapshot_json=?,status='snapshotted',updated_at=? WHERE id=?", (json.dumps(snapshot), datetime.now(UTC).isoformat(), request.handoff_id))
            if saved_snapshot != 1:
                raise ValueError("Handoff snapshot unavailable; fields were not written")
            fields = {field["field_id"]: field for field in current["fields"]}
            for item in selected:
                current = await self.sandbox.inspect(plan["form_index"], plan["target_url"])
                if current["schema_hash"] != plan["schema_hash"]:
                    raise ValueError("Sandbox schema changed")
                await self.sandbox.write(plan["form_index"], fields[item["field_id"]], item["value"])
                if await self.sandbox.read(plan["form_index"], item["field_id"]) != item["value"]:
                    raise ValueError("Sandbox field post-condition failed")
                verified.append(item["field_id"])
            await self.validate(arguments, allow_active=request.handoff_id)
            for item in selected:
                if await self.sandbox.read(plan["form_index"], item["field_id"]) != item["value"]:
                    raise ValueError("Final sandbox field verification failed")
            self.sandbox.check()
            self.live_id = request.handoff_id
            result.update(status="verified_in_sandbox", target_url=plan["target_url"], mappings=selected,
                          blocked_requests=self.sandbox.blocked_requests, submission="blocked", javascript="disabled")
        except asyncio.CancelledError:
            result["status"] = "interrupted"
            result["error"] = "Sandbox interrupted; inspect history before preparing a new operation"
            raise
        except Exception:
            result["error"] = "Sandbox handoff failed or stopped; sandbox discarded. Prepare a fresh plan after checking the target and sources."
        finally:
            if result["status"] != "verified_in_sandbox" and self.sandbox:
                if not await self.sandbox.close():
                    result["cleanup"] = "unavailable"
                    result["error"] = "Sandbox halted; closing it could not be confirmed. Use the global kill switch before continuing."
                self.live_id = None
            self.active_id = None
            await form_reviews.db.execute_query("UPDATE form_handoffs SET status=?,result_json=?,updated_at=? WHERE id=?",
                (result["status"], json.dumps(result), datetime.now(UTC).isoformat(), request.handoff_id))
        return result

    async def stop(self) -> dict[str, Any]:
        self.stopped = True
        closed = True
        if self.sandbox:
            closed = await self.sandbox.close()
        deadline = time.monotonic() + 8
        while self.active_id and time.monotonic() < deadline:
            await asyncio.sleep(0.05)
        self.live_id = None
        return {"status": "stopped" if closed and self.active_id is None else "stop_unconfirmed", "source_tab_unchanged": True}

    async def list(self) -> list[dict[str, Any]]:
        return await form_reviews.db.fetch_all("SELECT id,review_id,status,created_at,updated_at FROM form_handoffs ORDER BY created_at DESC LIMIT 20")

    async def get(self, identifier: str, verify: bool = False) -> dict[str, Any]:
        row = await form_reviews.db.fetch_one("SELECT * FROM form_handoffs WHERE id=?", (identifier,))
        if not row:
            raise LookupError("Sandbox handoff unavailable")
        result = {"id": identifier, "review_id": row["review_id"], "status": row["status"], "snapshot_saved": row["snapshot_json"] is not None,
                  "result": json.loads(row["result_json"]) if row["result_json"] else None, "live_status": "not_checked"}
        if verify:
            result["live_status"] = "sandbox_unavailable"
            if self.live_id == identifier and self.sandbox and result["result"]:
                try:
                    self.sandbox.deadline = time.monotonic() + 10
                    snapshot = json.loads(row["snapshot_json"])
                    current = await self.sandbox.inspect(snapshot["form_index"], snapshot["target_url"])
                    matches = current["schema_hash"] == snapshot["schema_hash"]
                    for item in result["result"]["mappings"]:
                        matches = await self.sandbox.read(snapshot["form_index"], item["field_id"]) == item["value"] and matches
                    result["live_status"] = "verified" if matches else "changed"
                except Exception:
                    result["live_status"] = "changed_or_unavailable"
        return result


form_handoffs = FormHandoffs()
