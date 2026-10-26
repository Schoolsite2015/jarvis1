"""Unit and mocked integration tests; no real user documents or external actions."""

import asyncio
import json
import subprocess
import threading
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.core.config import get_settings
from backend.operator.adapters.notepad import NotepadAdapter
from backend.operator.computer import ComputerOperator, ComputerOperatorError
from backend.operator.engine import OperatorEngine
from backend.operator.execution import execute_once
from backend.operator.models import ExtractedSlots, OperatorAction
from backend.operator.recipe_loader import get_recipe
from backend.security.confirmation import confirmation_broker
from backend.storage.operator import workflow_run_store
from backend.tools.application_index import ApplicationEntry, ApplicationIndex
from backend.tools.application_launcher import launch_application


@pytest.fixture
def indexed(monkeypatch):
    from backend.tools.application_index import application_index

    app = ApplicationEntry("test-package", "Calculator", "Calculator", "aumid",
                           "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App", "packaged")
    monkeypatch.setattr(application_index, "entries", [app])
    monkeypatch.setattr(application_index, "refreshed_at", "test")
    monkeypatch.setattr(application_index, "record_launch", MagicMock())
    return app


@pytest.mark.asyncio
async def test_duplicate_delivery_is_durable_and_conflicting_content_is_rejected():
    task_id = str(uuid.uuid4())
    action = AsyncMock(return_value={"status": "completed"})
    results = await asyncio.gather(*(execute_once(task_id, "open", action) for _ in range(20)))
    assert action.await_count == 1
    assert sum(not result.get("duplicate") for result in results) == 1
    assert (await execute_once(task_id, "open", action))["duplicate"]
    assert (await execute_once(task_id, "changed", action))["status"] == "failed"
    assert action.await_count == 1


@pytest.mark.asyncio
async def test_cancelled_receipt_does_not_replay():
    task_id = str(uuid.uuid4())
    started = asyncio.Event()

    async def action():
        started.set()
        await asyncio.Event().wait()
        return {}

    task = asyncio.create_task(execute_once(task_id, "write", action))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    replay = await execute_once(task_id, "write", AsyncMock(side_effect=AssertionError("replayed")))
    assert replay["status"] == "cancelled"


@pytest.mark.asyncio
async def test_packaged_launch_observes_delayed_window_without_relaunch(indexed):
    with patch("backend.tools.application_launcher.observe_application", AsyncMock(side_effect=[([], []), ([21], []), ([21], [123])])), patch("backend.tools.application_launcher.subprocess.Popen") as launch:
        result = await launch_application("calc")
    assert result["verified"] and result["window_handles"] == [123]
    launch.assert_called_once()
    assert launch.call_args.args[0][1] == "shell:AppsFolder\\" + indexed.target
    assert launch.call_args.kwargs["shell"] is False


@pytest.mark.asyncio
async def test_launch_reuses_existing_window(indexed):
    with patch("backend.tools.application_launcher.observe_application", AsyncMock(return_value=([21], [123]))), patch("backend.tools.application_launcher.subprocess.Popen") as launch:
        result = await launch_application("Calculator")
    assert result["reused"]
    launch.assert_not_called()


@pytest.mark.asyncio
async def test_launch_timeout_does_not_relaunch(indexed):
    with patch("backend.tools.application_launcher.observe_application", AsyncMock(return_value=([], []))), patch("backend.tools.application_launcher.subprocess.Popen") as launch, pytest.raises(RuntimeError, match="requested once"):
        await launch_application("Calculator", timeout=0)
    launch.assert_called_once()


def test_index_discovery_does_not_grant_permission_and_fuzzy_match_is_suggestion(indexed):
    index = ApplicationIndex()
    index.entries = [indexed, ApplicationEntry("x", "Unapproved", "Unapproved", "aumid", "Other_family!App", "packaged")]
    index.refreshed_at = "test"
    assert index.search("Calclator")[0]["display_name"] == "Calculator"
    assert not index.search("Unapproved")[0]["enabled"]
    with pytest.raises(Exception, match="not enabled"):
        index.resolve("Unapproved")
    with pytest.raises(Exception, match="not enabled"):
        index.resolve("Calclator")


def test_discovery_validates_shortcuts_and_registered_package_ids(monkeypatch):
    from backend.tools import application_index as module

    monkeypatch.setattr(module, "validated_executable", lambda raw: raw if raw.endswith(".exe") else (_ for _ in ()).throw(FileNotFoundError()))
    # Use safe, nonexistent executable paths only as mocked provider data.
    data = {"apps": [{"Name": "Calculator", "AppID": "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"},
                     {"Name": "Injected", "AppID": "bad!id & command"}],
            "links": [{"Name": "Shortcut", "Target": "test.exe", "Arguments": ""},
                      {"Name": "Script", "Target": "cmd.exe", "Arguments": "/c anything"}]}
    index = ApplicationIndex()
    with patch("backend.tools.application_index.subprocess.run", return_value=MagicMock(stdout=json.dumps(data))), patch("backend.tools.application_index.allowlist_manager.allowlisted_apps", {}):
        entries = index.refresh()
    assert {e.name for e in entries} >= {"Calculator", "Shortcut"}
    assert not any(e.name in ("Injected", "Script") for e in entries)


@pytest.mark.asyncio
async def test_completed_approval_replay_never_restarts_steps(monkeypatch, tmp_path):
    engine = OperatorEngine()
    recipe = get_recipe("notepad_write_save")
    assert recipe
    slots = ExtractedSlots(action=OperatorAction.NOTEPAD_WRITE_SAVE, folder=str(tmp_path), content="hello", file_name="hello.txt")
    monkeypatch.setattr(confirmation_broker, "check_scoped_trust", lambda *a: False)
    preview = await engine.start_workflow(recipe, slots)
    assert preview["status"] == "waiting_approval"
    blocked = await engine.resume_approved_workflow(preview["run_id"])
    assert blocked["status"] == "failed"
    confirmation_broker.resolve_decision(preview["approval_id"], "approve")
    run = AsyncMock(return_value={})
    monkeypatch.setattr(engine, "_run_step_tool", run)
    monkeypatch.setattr(engine, "_verify_step", AsyncMock(return_value={"verified": True}))
    result = await engine.resume_approved_workflow(preview["run_id"], preview["approval_id"])
    assert result["status"] == "completed"
    for _ in range(20):
        assert (await engine.resume_approved_workflow(preview["run_id"], preview["approval_id"]))["duplicate"]
    assert run.await_count == len(recipe.steps)
    state = await workflow_run_store.get_run(preview["run_id"])
    assert state and all(r["status"] == "completed" for r in state.step_results)


@pytest.mark.asyncio
async def test_failed_verification_does_not_replay_or_run_dependent_steps(monkeypatch):
    engine = OperatorEngine()
    run = AsyncMock(return_value={"launched": True})
    monkeypatch.setattr(engine, "_run_step_tool", run)
    monkeypatch.setattr(engine, "_verify_step", AsyncMock(return_value={"verified": False}))
    recipe = get_recipe("open_app")
    assert recipe
    result = await engine.start_workflow(recipe, ExtractedSlots(action=OperatorAction.OPEN_APP, app="notepad"))
    assert result["status"] == "failed"
    assert (await engine.resume_approved_workflow(result["run_id"]))["status"] == "failed"
    run.assert_awaited_once()


@pytest.mark.asyncio
async def test_emergency_stop_between_steps(monkeypatch):
    engine = OperatorEngine()
    recipe = get_recipe("open_app")
    assert recipe

    async def side_effect(*args):
        get_settings().security.kill_switch_active = True
        return {}

    monkeypatch.setattr(engine, "_run_step_tool", side_effect)
    verify = AsyncMock()
    monkeypatch.setattr(engine, "_verify_step", verify)
    monkeypatch.setattr(get_settings().security, "kill_switch_active", False)
    result = await engine.start_workflow(recipe, ExtractedSlots(action=OperatorAction.OPEN_APP, app="notepad"))
    assert result["status"] == "cancelled"
    verify.assert_not_awaited()


def test_exact_content_rejects_duplicate_text_and_accepts_utf8_bom(tmp_path):
    target = tmp_path / "hello.txt"
    target.write_text("hellohello", encoding="utf-8")
    assert not NotepadAdapter.verify_file_on_disk(str(target), "hello")["verified"]
    target.write_text("hello", encoding="utf-8-sig")
    assert NotepadAdapter.verify_file_on_disk(str(target), "hello")["verified"]


def test_failed_save_never_fabricates_file_or_closes_document(tmp_path, monkeypatch):
    operator = ComputerOperator()
    window = MagicMock()
    monkeypatch.setattr(operator, "window", lambda handle: window)
    monkeypatch.setattr(operator, "focus_window", lambda win: None)
    monkeypatch.setattr(operator, "verify_text", lambda *a: {"verified": True})
    monkeypatch.setattr(operator, "wait_for_state", MagicMock(side_effect=ComputerOperatorError("dialog unavailable")))
    target = tmp_path / "hello.txt"
    with pytest.raises(ComputerOperatorError, match="dialog unavailable"):
        operator.save_as(123, str(target), "hello")
    assert not target.exists()
    window.close.assert_not_called()


def test_application_inventory_endpoint_requires_auth(indexed, monkeypatch):
    from backend.api.app import create_app

    client = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    assert client.get("/operator/apps").status_code == 401
    result = client.get("/operator/apps", headers={"Authorization": "Bearer " + get_settings().security.session_token})
    assert result.status_code == 200
    assert result.json()["applications"][0]["id"] == indexed.id
    matrix = Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md"
    assert "GET /operator/apps" in matrix.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_cancellation_reaps_only_the_owned_desktop_helper(monkeypatch):
    started = threading.Event()
    stopped = threading.Event()
    process = MagicMock(returncode=0)

    def communicate(*args, **kwargs):
        started.set()
        assert stopped.wait(3)
        return '{"ok": false, "error": "cancelled"}', ""

    process.communicate.side_effect = communicate
    process.poll.return_value = None
    process.terminate.side_effect = stopped.set
    monkeypatch.setattr("backend.operator.engine.subprocess.Popen", lambda *a, **k: process)
    engine = OperatorEngine()
    task = asyncio.create_task(engine._desktop_call(engine.notepad.verify_text, 123, "hello"))
    assert await asyncio.to_thread(started.wait, 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 2)
    process.terminate.assert_called_once()
    process.kill.assert_not_called()
    assert stopped.is_set()


@pytest.mark.asyncio
async def test_tainted_and_ask_everything_launches_require_broker(monkeypatch):
    from backend.core.logging import current_trace_id
    from backend.security.taint import taint_tracker

    engine = OperatorEngine()
    recipe = get_recipe("open_app")
    assert recipe
    trace = str(uuid.uuid4())
    context = current_trace_id.set(trace)
    taint_tracker.mark_tainted(trace, "test document")
    try:
        result = await engine.start_workflow(recipe, ExtractedSlots(action=OperatorAction.OPEN_APP, app="calculator"))
        assert result["status"] == "waiting_approval" and result["tier"] == "T1"
    finally:
        taint_tracker.clear_turn(trace)
        current_trace_id.reset(context)
    monkeypatch.setattr(get_settings().security, "autonomy_level", "Ask-Everything")
    result = await engine.start_workflow(recipe, ExtractedSlots(action=OperatorAction.OPEN_APP, app="calculator"))
    assert result["status"] == "waiting_approval"


def test_redirected_known_folder_is_used_by_engine(monkeypatch, tmp_path):
    monkeypatch.delenv("JARVIS_TEST_WORKSPACE_DIR", raising=False)
    monkeypatch.setattr("backend.operator.known_folders.known_folder", lambda name: tmp_path)
    assert OperatorEngine()._resolve_target_dir("Desktop") == tmp_path


def test_direct_file_request_does_not_choose_gui_and_typing_does_not_save():
    from backend.operator.slots import extract_slots

    assert extract_slots("Create hello.txt on my Desktop containing hello").action == OperatorAction.CREATE_FILE
    assert extract_slots("Open Notepad and write hello").action == OperatorAction.NOTEPAD_WRITE
    assert extract_slots("Open Notepad, write hello, and save it as hello.txt").action == OperatorAction.NOTEPAD_WRITE_SAVE


@pytest.mark.asyncio
async def test_snapshot_restore_endpoint_cannot_bypass_broker(tmp_path, monkeypatch):
    from backend.api.app import create_app
    from backend.tools.snapshots import snapshot_manager

    monkeypatch.setattr(confirmation_broker, "check_scoped_trust", lambda *a: False)
    target = tmp_path / "restore.txt"
    target.write_text("original", encoding="utf-8")
    snapshot = await snapshot_manager.create_snapshot(target)
    target.write_text("current", encoding="utf-8")
    client = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    headers = {"Authorization": "Bearer " + get_settings().security.session_token}
    assert client.post("/snapshots/restore", json={"snapshot_id": snapshot["snapshot_id"]}).status_code == 401
    preview = client.post("/snapshots/restore", headers=headers, json={"snapshot_id": snapshot["snapshot_id"]}).json()
    assert preview["requires_confirmation"]
    assert target.read_text() == "current"
    confirmation_broker.resolve_decision(preview["approval_id"], "approve")
    result = client.post("/snapshots/restore", headers=headers, json={"snapshot_id": snapshot["snapshot_id"], "approval_id": preview["approval_id"]}).json()
    assert result["success"] and result["output"]["verified"]
    assert target.read_text() == "original"
    rows = await snapshot_manager.list_snapshots(100)
    assert any(row["action_type"] == "restore_preimage" and row["source_path"] == str(target.resolve()) for row in rows)
    replay = client.post("/snapshots/restore", headers=headers, json={"snapshot_id": snapshot["snapshot_id"], "approval_id": preview["approval_id"]}).json()
    assert not replay["success"]


@pytest.mark.asyncio
async def test_desktop_helper_timeout_does_not_leave_worker_running(monkeypatch):
    process = MagicMock()
    process.communicate.side_effect = [subprocess.TimeoutExpired("owned helper", 20), ("", "")]
    monkeypatch.setattr("backend.operator.engine.subprocess.Popen", lambda *a, **k: process)
    engine = OperatorEngine()
    with pytest.raises(TimeoutError, match="uncertain action"):
        await engine._desktop_call(engine.notepad.verify_text, 123, "hello")
    process.kill.assert_called_once()
    assert process.communicate.call_count == 2


def test_raw_websocket_operator_does_not_block_emergency_stop(monkeypatch):
    from backend.api.app import create_app
    from backend.operator.engine import operator_engine

    started = threading.Event()
    calls = []

    async def blocked_step(tool, *args):
        calls.append(tool)
        started.set()
        await asyncio.Event().wait()
        calls.append("unexpected post-stop action")
        return {}

    monkeypatch.setattr(get_settings().security, "kill_switch_active", False)
    monkeypatch.setattr(operator_engine, "_run_step_tool", blocked_step)
    client = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    with client.websocket_connect("/ws", subprotocols=["jarvis-token", get_settings().security.session_token]) as socket:
        socket.receive_json()
        socket.send_json({"type": "operator_command", "prompt": "Open Calculator", "task_id": str(uuid.uuid4())})
        assert started.wait(5)
        socket.send_json({"type": "kill_switch", "active": True})
        while True:
            event = socket.receive_json()
            if event.get("type") == "kill_switch_state":
                break
        assert calls == ["operator_launch_app"]
        assert not operator_engine._active_tasks


@pytest.mark.asyncio
async def test_running_step_is_visible_before_side_effect(monkeypatch):
    from backend.api.websocket import ws_manager

    messages = []
    monkeypatch.setattr(ws_manager, "broadcast", AsyncMock(side_effect=lambda message: messages.append(message)))
    engine = OperatorEngine()
    recipe = get_recipe("open_app")
    assert recipe

    async def step(*args):
        assert messages[-1]["result"]["status"] == "running"
        return {}

    monkeypatch.setattr(engine, "_run_step_tool", step)
    monkeypatch.setattr(engine, "_verify_step", AsyncMock(return_value={"verified": True}))
    result = await engine.start_workflow(recipe, ExtractedSlots(action=OperatorAction.OPEN_APP, app="calculator"))
    assert result["status"] == "completed"
    assert messages[-1]["result"]["status"] == "completed"
    from backend.storage.audit import audit_manager

    entries = [entry for entry in await audit_manager.get_audit_logs(100) if result["run_id"] in entry["details"]]
    assert {entry["status"] for entry in entries} == {"started", "completed"}
    assert all(entry["caller"] == "desktop_operator" and entry["tier"] == "T1" for entry in entries)


@pytest.mark.asyncio
async def test_stop_tracks_overlapping_commands_even_after_latest_task_changes():
    from backend.api.websocket import command_tasks, stop_command_tasks, track_command_task

    owner = MagicMock()
    async def pending() -> None:
        await asyncio.Event().wait()

    first = asyncio.create_task(pending())
    second = asyncio.create_task(pending())
    track_command_task(owner, first)
    track_command_task(owner, second)
    await stop_command_tasks(owner)
    assert first.cancelled() and second.cancelled()
    assert first not in command_tasks and second not in command_tasks
