"""Unit and mocked integration checks for native bootstrap and real command routing."""

import functools
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch
from zoneinfo import ZoneInfo

import httpx
import pytest

from backend.assistant.local_commands import run_local_command
from backend.brain.router import ModelRole, ModelRouter
from backend.core.config import get_settings
from backend.desktop.runtime import AssetHandler, AssetServer, DesktopBridge
from backend.operator.models import OperatorAction
from backend.operator.slots import extract_slots
from backend.security.confirmation import confirmation_broker
from backend.security.permissions import AutonomyLevel, PermissionTier
from backend.tools.base import ToolResult
from backend.tools.executor import ToolExecutor
from backend.tools.registry import ToolRegistry


def test_elevated_launcher_hands_app_to_standard_user(monkeypatch):
    import sys

    from backend.desktop import runtime, standard_user
    launch=Mock(return_value=123)
    monkeypatch.setattr(standard_user,"is_administrator",lambda:True)
    monkeypatch.setattr(standard_user,"launch_standard_user",launch)
    runtime.main()
    launch.assert_called_once_with(Path(sys.executable).with_name("pythonw.exe"),["-m","backend.desktop"],runtime.ROOT)


def test_desktop_bootstrap_rejects_external_and_non_dashboard_documents():
    bridge = DesktopBridge("http://127.0.0.1:53100", "http://127.0.0.1:8000", "test-value")
    bridge._window = Mock()
    for url in ("https://example.com/", "http://127.0.0.1:53101/", "http://127.0.0.1:53100/assets/untrusted.html"):
        bridge._window.get_current_url.return_value = url
        with pytest.raises(PermissionError):
            bridge.get_bootstrap()
    bridge._window.get_current_url.return_value = "http://127.0.0.1:53100/index.html?desktop=1"
    assert bridge.get_bootstrap()["api_url"] == "http://127.0.0.1:8000"


def test_native_asset_routes_require_capability_and_strict_host(tmp_path: Path):
    (tmp_path / "index.html").write_text("Local dashboard", encoding="utf-8")
    server = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    try:
        with httpx.Client() as client:
            assert client.get(origin + "/index.html").status_code == 401
            assert client.head(origin + "/index.html").status_code == 401
            assert client.get(origin + "/_launch/incorrect").status_code == 401
            response = client.get(origin + "/_launch/" + server.ui_capability)
            assert response.status_code == 303
            assert "HttpOnly" in response.headers["set-cookie"]
            assert client.get(origin + "/index.html").text == "Local dashboard"
            assert client.get(origin + "/index.html", headers={"Host": "example.com"}).status_code == 403
            assert client.get(origin + "/%2e%2e/private.txt").status_code == 403
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.asyncio
async def test_local_command_contractions_and_actual_tool_values():
    result = ToolResult(tool_name="get_system_info", tier=PermissionTier.T0, success=True, output={
        "cpu": {"usage_percent": 17}, "memory": {"used_gb": 9, "total_gb": 16, "percent": 56},
        "disk": {"percent": 42},
    })
    with patch("backend.assistant.local_commands.tool_executor.execute_tool", new=AsyncMock(return_value=result)) as execute:
        reply = await run_local_command("What's happening on my computer?", "turn-one")
        assert reply is not None and "17%" in reply[0] and "9 of 16 GB" in reply[0]
        assert execute.await_args is not None
        assert execute.await_args.kwargs["caller"] == "local_assistant"


@pytest.mark.asyncio
async def test_local_commands_never_match_unrelated_or_appended_instructions():
    with patch("backend.assistant.local_commands.tool_executor.execute_tool", new=AsyncMock()) as execute:
        for text in ("what time is it; delete files", "explain how CPU works", "send a message", "open calculator"):
            assert await run_local_command(text, "turn-one") is None
        execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_local_command_reports_failure_honestly():
    result = ToolResult(tool_name="get_current_time", tier=PermissionTier.T0, success=False, error="Emergency stop")
    with patch("backend.assistant.local_commands.tool_executor.execute_tool", new=AsyncMock(return_value=result)):
        reply = await run_local_command("What time is it?", "turn-one")
        assert reply is not None and "unavailable" in reply[0] and "Emergency stop" in reply[0]


@pytest.mark.asyncio
async def test_global_stop_cannot_be_bypassed_by_a_caller_false_flag(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(get_settings().security, "kill_switch_active", True)
    result = await ToolExecutor().execute_tool("get_current_time", {}, is_kill_switch_active=False)
    assert not result.success


def test_manual_model_selection_survives_discovery():
    router = ModelRouter()
    router.update_role_model(ModelRole.FAST_CHAT, "qwen2.5:3b")
    router.auto_assign_from_installed(["llama3.2:3b", "qwen3:0.6b", "qwen2.5:3b"])
    assert router.config.fast_chat == "qwen2.5:3b"
    assert router.config.tool_calling == "qwen3:0.6b"


@pytest.mark.parametrize("question", ["In one short sentence, what is a Python list?", "Explain Python type hints", "What is YouTube?", "How do I open Calculator?"])
def test_questions_and_python_never_launch_apps(question):
    assert extract_slots(question).action == OperatorAction.GENERAL_COMMAND


@pytest.mark.asyncio
async def test_startup_never_bypasses_exact_single_use_confirmation():
    """Mocked integration: no Windows startup setting is modified by this test."""
    registry = ToolRegistry()
    tool = registry.get("configure_desktop_startup")
    assert tool is not None
    executor = ToolExecutor(registry=registry)
    args = {"enabled": True}
    with patch("backend.tools.builtin.desktop.startup_value", return_value=None), patch.object(tool, "execute", new=AsyncMock(return_value={"verified": True})) as execute:
        preview = await executor.execute_tool(tool.name, args, autonomy_level=AutonomyLevel.TURBO, is_turbo_scoped=True, confirmed=True)
        assert preview.requires_confirmation and preview.approval_id
        assert preview.preview is not None and "HKCU" in preview.preview["target"]
        execute.assert_not_awaited()
        confirmation_broker.resolve_decision(preview.approval_id, "approve")
        result = await executor.execute_tool(tool.name, args, approval_id=preview.approval_id)
        assert result.success
        execute.assert_awaited_once()
        replay = await executor.execute_tool(tool.name, args, approval_id=preview.approval_id)
        assert not replay.success
        execute.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("legacy_local_timestamp", [False, True])
async def test_reminders_fire_once_at_the_correct_instant_across_offsets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, legacy_local_timestamp: bool):
    from backend.scheduler.engine import SchedulerEngine
    from backend.storage.database import DatabaseManager

    database = DatabaseManager(tmp_path / "scheduler.db")
    scheduler = SchedulerEngine(database)
    now = datetime.now(UTC)
    due = now + timedelta(seconds=1)
    job = await scheduler.create_job(name="Offset regression", schedule_expr=due.isoformat())
    assert job.next_run_at is not None and job.next_run_at.endswith("+00:00")
    if legacy_local_timestamp:
        await database.execute_query("UPDATE scheduled_jobs SET next_run_at=? WHERE id=?", (due.astimezone(ZoneInfo("Asia/Kolkata")).isoformat(), job.id))
    monkeypatch.setattr("backend.scheduler.engine.now_utc", lambda: now + timedelta(seconds=2))
    with patch("backend.scheduler.engine.notification_dispatcher.dispatch", new=AsyncMock(return_value={"hud": True})):
        await scheduler.tick()
        await scheduler.tick()
    saved = await scheduler.get_job(job.id)
    assert saved is not None and saved.state == "completed" and saved.fire_count == 1
