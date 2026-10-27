"""Immutable correction tests on isolated, harmless local review fixtures."""

import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.computer_use.browser import browser_controller
from backend.core.config import get_settings
from backend.forms.review import FormReviews, form_reviews
from backend.security.confirmation import confirmation_broker
from backend.security.permissions import AutonomyLevel
from backend.security.taint import taint_tracker
from backend.storage import migrations
from backend.storage.database import DatabaseManager
from backend.storage.memories import memory_manager
from backend.tests.test_form_reviews import inspect, preview_review
from backend.tests.test_form_reviews import isolated_inspections as isolated_inspections
from backend.tests.test_personal_center import apply
from backend.tests.test_personal_center import client as client
from backend.tests.test_personal_center import personal_db as personal_db
from backend.tools.executor import tool_executor

MARKUP = '<form><label>Full name<input name="name"></label><label>Language<input name="language"></label><label>Course<input name="course"></label><input type="email" name="email" required></form>'


def manual(field: str, quote: str) -> dict[str, Any]:
    return {"field_id": field, "kind": "manual", "quote": quote, "source_id": "", "source_hash": ""}


def save(client: TestClient, snapshot: dict[str, Any], mappings: list[dict[str, Any]]) -> dict[str, Any]:
    result = client.post("/forms/reviews", json=preview_review(client, snapshot, mappings)).json()
    assert result["success"], result
    return dict(result["output"])


def revise(client: TestClient, identifier: str) -> dict[str, Any]:
    result = client.post(f"/forms/reviews/{identifier}/revise", json={}).json()
    assert result["success"] and result["untrusted_output"], result
    return dict(result["output"])


def test_revision_route_requires_auth_and_matrix_entry(personal_db):
    unauth = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    assert unauth.post("/forms/reviews/example/revise", json={}).status_code == 401
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(encoding="utf-8")
    assert "POST /forms/reviews/{review_id}/revise" in matrix


@pytest.mark.asyncio
async def test_revision_diff_approval_replay_lineage_and_original_bytes(client, personal_db):
    original = save(client, inspect(client, MARKUP), [manual("f0", "Vera Shah"), manual("f1", "Hindi")])
    before = await personal_db.fetch_one("SELECT * FROM form_reviews WHERE id=?", (original["id"],))
    snapshot = revise(client, original["id"])
    mappings = [manual("f0", "Vera Rao"), manual("f2", "Physics")]
    body = {"inspection_id": snapshot["inspection_id"], "mappings": mappings, "task_id": uuid.uuid4().hex}
    initial = client.post("/forms/reviews", json=body).json()
    assert initial["requires_confirmation"]
    assert [(item["field_id"], item["change"]) for item in initial["preview"]["changes"]] == [("f0", "changed"), ("f1", "removed"), ("f2", "added")]
    assert initial["preview"]["changes"][0]["before"]["value"] == "Vera Shah"
    assert initial["preview"]["changes"][0]["after"]["value"] == "Vera Rao"
    assert len(client.get("/forms/reviews").json()) == 1
    client.post(f"/approvals/{initial['approval_id']}/decision", json={"decision": "approve"})
    approved = dict(body, approval_id=initial["approval_id"])
    saved = client.post("/forms/reviews", json=approved).json()["output"]
    for _ in range(5):
        replay = client.post("/forms/reviews", json=approved).json()
        assert replay["duplicate"] and replay["output"]["id"] == saved["id"]
    assert saved["parent_review_id"] == original["id"]
    assert await personal_db.fetch_one("SELECT * FROM form_reviews WHERE id=?", (original["id"],)) == before
    assert len(await personal_db.fetch_all("SELECT * FROM form_reviews")) == 2
    revisions = await personal_db.fetch_all("SELECT * FROM personal_revisions WHERE resource='form_reviews'")
    assert len(revisions) == 2 and all(row["before_json"] == "null" for row in revisions)
    reopened = await FormReviews().get(original["id"])
    assert reopened["derived_reviews"][0]["id"] == saved["id"]
    assert reopened["mappings"] == original["mappings"]
    second = save(client, revise(client, saved["id"]), [manual("f0", "Vera Rao"), manual("f2", "Chemistry")])
    assert (await FormReviews().get(second["id"]))["parent_review_id"] == saved["id"]


def test_noop_order_and_denied_or_tampered_correction_do_not_save(client):
    original = save(client, inspect(client, MARKUP), [manual("f0", "Vera Shah"), manual("f1", "Hindi")])
    snapshot = revise(client, original["id"])
    no_change = client.post("/forms/reviews", json={"inspection_id": snapshot["inspection_id"], "mappings": list(reversed(snapshot["suggestions"]))}).json()
    assert not no_change["success"] and "No review changes" in no_change["error"]
    args = {"inspection_id": snapshot["inspection_id"], "mappings": [manual("f0", "Vera Rao")]}
    preview = client.post("/forms/reviews", json=args).json()
    client.post(f"/approvals/{preview['approval_id']}/decision", json={"decision": "deny"})
    assert not client.post("/forms/reviews", json={**args, "approval_id": preview["approval_id"]}).json()["success"]
    approved = preview_review(client, snapshot, args["mappings"])
    approved["mappings"][0]["quote"] = "Tampered fixture"
    assert not client.post("/forms/reviews", json=approved).json()["success"]
    assert len(client.get("/forms/reviews").json()) == 1


@pytest.mark.asyncio
async def test_stale_sources_are_excluded_and_reselected_explicitly(client):
    fact = apply(client, "remember_memory", {"content": "Vera Shah", "category": "name"})
    inspected = inspect(client, MARKUP)
    original = save(client, inspected, inspected["suggestions"] + [manual("f1", "Hindi")])
    apply(client, "update_memory", {"memory_id": fact["id"], "content": "Vera Rao", "category": "name"})
    snapshot = revise(client, original["id"])
    assert [item["field_id"] for item in snapshot["suggestions"]] == ["f1"]
    assert snapshot["excluded_mappings"][0]["field_id"] == "f0"
    assert "Vera Rao" not in json.dumps(snapshot) and "Vera Shah" not in json.dumps(snapshot)
    candidate = client.post("/forms/sources", json={"query": "Vera Rao"}).json()["output"]["candidates"][0]
    replacement = {"field_id": "f0", **{key: candidate[key] for key in ("kind", "quote", "source_id", "source_hash")}}
    body = preview_review(client, snapshot, [replacement, *snapshot["suggestions"]])
    await memory_manager.update_memory(fact["id"], content="Vera Singh")
    assert not client.post("/forms/reviews", json=body).json()["success"]
    assert len(client.get("/forms/reviews").json()) == 1


def test_source_version_change_counts_even_when_the_value_is_unchanged(client):
    fact = apply(client, "remember_memory", {"content": "Vera Shah", "category": "name"})
    inspected = inspect(client, MARKUP)
    original = save(client, inspected, inspected["suggestions"])
    apply(client, "update_memory", {"memory_id": fact["id"], "content": "Vera Shah", "category": "name"})
    loaded = revise(client, original["id"])
    assert loaded["suggestions"] == []
    candidate = client.post("/forms/sources", json={"query": "Vera Shah"}).json()["output"]["candidates"][0]
    selected = {"field_id": "f0", **{key: candidate[key] for key in ("kind", "quote", "source_id", "source_hash")}}
    preview = client.post("/forms/reviews", json={"inspection_id": loaded["inspection_id"], "mappings": [selected]}).json()
    change = preview["preview"]["changes"][0]
    assert change["change"] == "changed" and change["before"]["value"] == change["after"]["value"]
    assert change["before"]["source"]["source_hash"] != change["after"]["source"]["source_hash"]


@pytest.mark.asyncio
@pytest.mark.parametrize("mutation", ["change", "remove"])
async def test_changed_or_removed_parent_cannot_be_saved_after_preview(client, personal_db, mutation):
    original = save(client, inspect(client, MARKUP), [manual("f0", "Vera Shah")])
    snapshot = revise(client, original["id"])
    body = preview_review(client, snapshot, [manual("f0", "Vera Rao")])
    if mutation == "change":
        await personal_db.execute_query("UPDATE form_reviews SET source_label=? WHERE id=?", ("Changed test snapshot", original["id"]))
    else:
        await personal_db.execute_query("DELETE FROM form_reviews WHERE id=?", (original["id"],))
    result = client.post("/forms/reviews", json=body).json()
    assert not result["success"] and "Original review" in result["error"]
    assert len(client.get("/forms/reviews").json()) == (1 if mutation == "change" else 0)


@pytest.mark.asyncio
async def test_parent_change_between_validation_and_transaction_rolls_back(client, personal_db, monkeypatch):
    original = save(client, inspect(client, MARKUP), [manual("f0", "Vera Shah")])
    snapshot = revise(client, original["id"])
    prepare = form_reviews.prepare

    async def change_after_prepare(arguments):
        result = await prepare(arguments)
        await personal_db.execute_query("UPDATE form_reviews SET source_label=? WHERE id=?", ("Changed in test race", original["id"]))
        return result

    monkeypatch.setattr(form_reviews, "prepare", change_after_prepare)
    with pytest.raises(ValueError, match="Original review"):
        await form_reviews.save({"inspection_id": snapshot["inspection_id"], "mappings": [manual("f0", "Vera Rao")]})
    assert len(await personal_db.fetch_all("SELECT * FROM form_reviews")) == 1
    assert len(await personal_db.fetch_all("SELECT * FROM personal_revisions WHERE resource='form_reviews'")) == 1


@pytest.mark.asyncio
async def test_snapshot_restart_browser_independence_expiry_stop_and_wipe(client, personal_db, monkeypatch):
    original = save(client, inspect(client, MARKUP), [manual("f0", "Vera Shah")])
    start = AsyncMock(side_effect=AssertionError("Revision must not open a browser"))
    monkeypatch.setattr(browser_controller, "_ensure_browser", start)
    restored = await FormReviews().revise(original["id"])
    assert restored["mode"] == "saved" and "not a live form" in restored["source_label"]
    assert restored["suggestions"][0]["quote"] == "Vera Shah"
    snapshot = revise(client, original["id"])
    blocked = client.post("/forms/reviews", json={"inspection_id": snapshot["inspection_id"], "mappings": [manual("f3", "example")] }).json()
    assert not blocked["success"] and "manual handling" in blocked["error"]
    form_reviews.inspections[snapshot["inspection_id"]]["created"] = time.monotonic() - 301
    expired = client.post("/forms/reviews", json={"inspection_id": snapshot["inspection_id"], "mappings": [manual("f0", "Vera Rao")]}).json()
    assert not expired["success"] and "expired" in expired["error"]
    child = save(client, revise(client, original["id"]), [manual("f0", "Vera Rao")])
    get_settings().security.kill_switch_active = True
    assert not client.post(f"/forms/reviews/{child['id']}/revise", json={}).json()["success"]
    get_settings().security.kill_switch_active = False
    await memory_manager.wipe_system_data(scope="everything", delete_backups=False)
    assert await personal_db.fetch_all("SELECT * FROM form_reviews") == []
    assert not client.post(f"/forms/reviews/{child['id']}/revise", json={}).json()["success"]
    start.assert_not_called()


@pytest.mark.asyncio
async def test_tool_taint_and_exact_turbo_broker_are_preserved(client, monkeypatch):
    original = save(client, inspect(client, MARKUP), [manual("f0", "Vera Shah")])
    turn = uuid.uuid4().hex
    loaded = await tool_executor.execute_tool("revise_form_review", {"review_id": original["id"]}, turn_id=turn)
    assert loaded.success and loaded.untrusted_output and taint_tracker.is_tainted(turn)
    monkeypatch.setattr(confirmation_broker, "check_scoped_trust", lambda *args: True)
    preview = await tool_executor.execute_tool("save_form_review", {"inspection_id": loaded.output["inspection_id"], "mappings": [manual("f0", "Vera Rao")]},
        autonomy_level=AutonomyLevel.TURBO, is_turbo_scoped=True, confirmed=True)
    assert preview.requires_confirmation and preview.untrusted_output


@pytest.mark.parametrize("partial_upgrade", [False, True])
def test_v9_database_upgrade_preserves_old_sheet_and_resumes_partial_upgrade(tmp_path, monkeypatch, partial_upgrade):
    path = tmp_path / "v9.db"
    with monkeypatch.context() as patcher:
        patcher.setattr(migrations, "MIGRATIONS", [row for row in migrations.MIGRATIONS if row[0] <= 9])
        with sqlite3.connect(path) as connection:
            migrations.ensure_schema_sync(connection)
            connection.execute("INSERT INTO form_reviews VALUES(?,?,?,?,?,?,?)", ("old-fixture", "pasted", "Legacy schema", "legacy-hash", '{"historical":"unchanged"}', 1, "2026-10-26"))
            if partial_upgrade:
                connection.execute("ALTER TABLE form_reviews ADD COLUMN parent_review_id TEXT")
            connection.commit()
    database = DatabaseManager(path)
    with database.get_connection() as connection:
        row = connection.execute("SELECT * FROM form_reviews WHERE id='old-fixture'").fetchone()
        assert row["review_json"] == '{"historical":"unchanged"}' and row["parent_review_id"] is None
        assert connection.execute("SELECT count(*) FROM schema_migrations WHERE version=10").fetchone()[0] == 1


@pytest.mark.asyncio
async def test_async_migration_resumes_partial_column_upgrade(tmp_path, monkeypatch):
    database = DatabaseManager(tmp_path / "v9-async.db", auto_migrate=False)
    runner = migrations.MigrationRunner(database)
    with monkeypatch.context() as patcher:
        patcher.setattr(migrations, "MIGRATIONS", [row for row in migrations.MIGRATIONS if row[0] <= 9])
        await runner.run_migrations()
    await database.execute_query("ALTER TABLE form_reviews ADD COLUMN parent_review_id TEXT")
    applied = await runner.run_migrations()
    assert len(applied) == len([row for row in migrations.MIGRATIONS if row[0] >= 10])
    assert any("0010_form_review_lineage" in name for name in applied)
    assert await runner.run_migrations() == []
