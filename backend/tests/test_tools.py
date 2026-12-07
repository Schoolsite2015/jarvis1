"""Comprehensive test suite for Phase 5 Tool Framework and Safe Windows Control."""

import pytest
from httpx import ASGITransport, AsyncClient

from backend.api.app import app
from backend.security.permissions import AutonomyLevel, PermissionTier
from backend.storage.audit import audit_manager
from backend.tools.allowlist import AllowlistManager, SecurityValidationError
from backend.tools.builtin.system import (
    CurrentTimeTool,
    GetCapabilitiesTool,
    GetWeatherTool,
    ListProcessesTool,
    SystemInfoTool,
)
from backend.tools.builtin.tasks import CreateTaskTool, ListTasksTool
from backend.tools.builtin.windows import (
    ClipboardTool,
    SystemVolumeTool,
)
from backend.tools.executor import MalformedToolCallError, ToolExecutor
from backend.tools.registry import ToolRegistry

# ============================================================================
# 1. Allowlist Manager & Canonical Path Validation Tests
# ============================================================================


def test_allowlist_executable_resolution():
    """Verify approved apps resolve to canonical absolute paths, while unapproved are rejected."""
    mgr = AllowlistManager()

    # Allowlisted names
    notepad_path = mgr.validate_executable("notepad")
    assert notepad_path.lower().endswith("notepad.exe")

    calc_path = mgr.validate_executable("calculator")
    assert "calc" in calc_path.lower()

    # Disallowed binary names must raise SecurityValidationError
    with pytest.raises(SecurityValidationError) as exc_info:
        mgr.validate_executable("powershell.exe")
    assert "not in the approved security allowlist" in str(exc_info.value)

    with pytest.raises(SecurityValidationError):
        mgr.validate_executable("cmd.exe")

    with pytest.raises(SecurityValidationError):
        mgr.validate_executable("mimikatz.exe")


def test_allowlist_path_traversal_rejection():
    """Strict canonical path validation must reject path traversal, junctions, and UNC paths."""
    mgr = AllowlistManager()

    # Path traversal with ..
    with pytest.raises(SecurityValidationError) as exc_info:
        mgr.validate_folder_path("C:\\Users\\pc\\Desktop\\..\\..\\Windows\\System32")
    assert "Path traversal" in str(exc_info.value) or "traversal" in str(exc_info.value).lower()

    # UNC network paths
    with pytest.raises(SecurityValidationError):
        mgr.validate_folder_path("\\\\evil-server\\share\\malware")

    # 8.3 Short filenames
    with pytest.raises(SecurityValidationError):
        mgr.validate_folder_path("C:\\PROGRA~1\\malware")


def test_allowlist_url_validation():
    """Verify HTTP/HTTPS schemes are validated and non-web schemes are rejected."""
    mgr = AllowlistManager()

    assert mgr.validate_url("https://www.google.com") == "https://www.google.com"
    assert mgr.validate_url("http://localhost:8000") == "http://localhost:8000"

    # Reject dangerous protocols
    with pytest.raises(SecurityValidationError):
        mgr.validate_url("file:///C:/Users/pc/secrets.txt")

    with pytest.raises(SecurityValidationError):
        mgr.validate_url("javascript:alert(1)")

    with pytest.raises(SecurityValidationError):
        mgr.validate_url("data:text/html;base64,PHNjcmlwdD4=")


# ============================================================================
# 2. Builtin Tools Unit Tests
# ============================================================================


@pytest.mark.asyncio
async def test_current_time_tool():
    """CurrentTimeTool returns structured date/time/timezone."""
    tool = CurrentTimeTool()
    assert tool.tier == PermissionTier.T0

    # Local time
    res = await tool.execute()
    assert "iso" in res
    assert "formatted" in res
    assert "date" in res
    assert "time" in res
    assert res["timezone"] == "Local"

    # Specific timezone
    res_utc = await tool.execute(timezone="UTC")
    assert res_utc["timezone"] == "UTC"


@pytest.mark.asyncio
async def test_system_info_tool():
    """SystemInfoTool returns real CPU, RAM, disk, and battery metrics."""
    tool = SystemInfoTool()
    assert tool.tier == PermissionTier.T0

    info = await tool.execute()
    assert "cpu" in info
    assert "usage_percent" in info["cpu"]
    assert info["cpu"]["logical_cores"] >= 1
    assert "memory" in info
    assert info["memory"]["total_gb"] > 0
    assert "disk" in info
    assert info["disk"]["total_gb"] > 0


@pytest.mark.asyncio
async def test_system_info_tool_skips_inaccessible_virtual_mounts(monkeypatch):
    """SystemInfoTool skips unavailable non-fixed mounts such as virtual drives."""
    from types import SimpleNamespace

    partitions = [
        SimpleNamespace(mountpoint="C:\\Users\\pc\\AppData\\Roaming\\pcsuite\\VDFS\\", opts="rw"),
        SimpleNamespace(mountpoint="C:\\", opts="rw,fixed"),
    ]
    usage_c = SimpleNamespace(used=50 * (1024**3), total=200 * (1024**3), percent=25.0)

    def fake_disk_usage(mountpoint: str):
        if mountpoint != "C:\\":
            raise FileNotFoundError(mountpoint)
        return usage_c

    monkeypatch.setattr("backend.tools.builtin.system.psutil.disk_partitions", lambda: partitions)
    monkeypatch.setattr("backend.tools.builtin.system.psutil.disk_usage", fake_disk_usage)

    info = await SystemInfoTool().execute()
    assert info["disk"] == {"mount": "C:\\", "used_gb": 50.0, "total_gb": 200.0, "percent": 25.0}


@pytest.mark.asyncio
async def test_list_processes_tool():
    """ListProcessesTool returns real running processes sorted by resource."""
    tool = ListProcessesTool()
    assert tool.tier == PermissionTier.T0

    procs = await tool.execute(limit=5, sort_by="cpu")
    assert isinstance(procs, list)
    assert len(procs) <= 5
    if procs:
        assert "pid" in procs[0]
        assert "name" in procs[0]
        assert "cpu_percent" in procs[0]
        assert "memory_mb" in procs[0]


@pytest.mark.asyncio
async def test_get_capabilities_tool():
    """GetCapabilitiesTool returns all registered tool definitions."""
    registry = ToolRegistry()
    tool = GetCapabilitiesTool(registry_getter=lambda: registry)
    caps = await tool.execute()
    assert isinstance(caps, list)
    names = [c["name"] for c in caps]
    assert "get_current_time" in names
    assert "get_system_info" in names
    assert "system_volume" in names


@pytest.mark.asyncio
async def test_weather_tool_offline_resilience():
    """GetWeatherTool safely returns weather data or graceful offline fallback."""
    tool = GetWeatherTool()
    res = await tool.execute(city="London")
    assert "city" in res
    assert "temperature_c" in res


@pytest.mark.asyncio
async def test_tasks_tools_integration():
    """CreateTaskTool and ListTasksTool interact with persistent task store."""
    create_tool = CreateTaskTool()
    list_tool = ListTasksTool()

    create_res = await create_tool.execute(
        title="Phase 5 Unit Test Task",
        priority="high",
        description="Verify task tool execution",
    )
    assert create_res["status"] == "pending"
    assert create_res["task"]["title"] == "Phase 5 Unit Test Task"

    tasks = await list_tool.execute(limit=10)
    assert isinstance(tasks, list)
    task_titles = [t["title"] for t in tasks]
    assert "Phase 5 Unit Test Task" in task_titles


@pytest.mark.asyncio
async def test_system_volume_tool_get():
    """SystemVolumeTool queries master volume."""
    tool = SystemVolumeTool()
    res = await tool.execute(action="get")
    assert res["status"] in ("success", "error")
    if res["status"] == "success":
        assert 0 <= res["level"] <= 100
        assert isinstance(res["is_muted"], bool)


@pytest.mark.asyncio
async def test_clipboard_tool_read_write():
    """ClipboardTool safely writes and reads back plain text."""
    tool = ClipboardTool()
    test_str = "JARVIS_PHASE_5_TEST_CLIPBOARD_STRING"

    write_res = await tool.execute(action="write", text=test_str)
    assert write_res["status"] == "success"
    assert write_res["characters_written"] == len(test_str)

    read_res = await tool.execute(action="read")
    assert read_res["action"] == "read"
    assert test_str in read_res["content"]


# ============================================================================
# 3. Tool Executor & JSON Repair Loop Tests
# ============================================================================


def test_tool_executor_json_repair_variants():
    """ToolExecutor repairs diverse LLM output variations into clean dictionaries."""
    executor = ToolExecutor()

    # 1. Clean JSON
    assert executor.repair_json('{"action": "get", "level": 50}') == {
        "action": "get",
        "level": 50,
    }

    # 2. Markdown fenced JSON
    fenced = '```json\n{"city": "Tokyo"}\n```'
    assert executor.repair_json(fenced) == {"city": "Tokyo"}

    # 3. Single quotes
    single_quoted = "{'app_name': 'notepad'}"
    assert executor.repair_json(single_quoted) == {"app_name": "notepad"}

    # 4. Truncated closing brace
    truncated = '{"action": "get"'
    assert executor.repair_json(truncated) == {"action": "get"}

    # 5. Unrecoverable garbage raises MalformedToolCallError
    with pytest.raises(MalformedToolCallError):
        executor.repair_json("Just random conversational text without json")


@pytest.mark.asyncio
async def test_executor_permission_kill_switch_halt():
    """When kill switch is active, all tool executions must be immediately halted."""
    executor = ToolExecutor()

    result = await executor.execute_tool(
        tool_name="get_current_time",
        arguments={},
        is_kill_switch_active=True,
    )
    assert result.success is False
    assert "kill switch is active" in str(result.error).lower()


@pytest.mark.asyncio
async def test_executor_ask_everything_mode_gating():
    """In Ask-Everything mode, T1 actions must require confirmation preview."""
    executor = ToolExecutor()

    # T1 tool in Ask-Everything mode without confirmation
    result = await executor.execute_tool(
        tool_name="system_volume",
        arguments={"action": "get"},
        autonomy_level=AutonomyLevel.ASK_EVERYTHING,
        confirmed=False,
    )
    assert result.success is True
    assert result.requires_confirmation is True
    assert result.preview is not None
    assert "Action requires user confirmation" in result.output

    # With confirmed=True, execution proceeds
    exec_result = await executor.execute_tool(
        tool_name="system_volume",
        arguments={"action": "get"},
        autonomy_level=AutonomyLevel.ASK_EVERYTHING,
        confirmed=True,
    )
    assert exec_result.success is True
    assert exec_result.requires_confirmation is False


@pytest.mark.asyncio
async def test_executor_unknown_tool_and_missing_params():
    """Executor returns structured failures for unknown tools and invalid args."""
    executor = ToolExecutor()

    # Unknown tool
    res_unknown = await executor.execute_tool(tool_name="nonexistent_tool", arguments={})
    assert res_unknown.success is False
    assert "not found" in str(res_unknown.error)

    # Missing required param
    res_missing = await executor.execute_tool(tool_name="open_application", arguments={})
    assert res_missing.success is False
    assert "Missing required parameter" in str(res_missing.error)


@pytest.mark.asyncio
async def test_executor_audit_log_persisted():
    """Every tool execution generates an append-only audit log entry."""
    executor = ToolExecutor()

    await executor.execute_tool(
        tool_name="get_current_time",
        arguments={},
        caller="test_suite_runner",
    )

    logs = await audit_manager.get_audit_logs(limit=5)
    actions = [entry["action"] for entry in logs]
    assert any("tool_execution:get_current_time" in act for act in actions)


# ============================================================================
# 4. REST API Endpoint Tests
# ============================================================================


@pytest.mark.asyncio
async def test_api_tools_list_endpoint():
    """Verify /tools/list endpoint returns OpenAPI-compatible function schemas."""
    from backend.core.config import get_settings

    token = get_settings().security.session_token
    auth_headers = {"Authorization": f"Bearer {token}"}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/tools/list", headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert isinstance(data, list)
        tool_names = [t["function"]["name"] for t in data]
        assert "get_current_time" in tool_names
        assert "open_application" in tool_names


@pytest.mark.asyncio
async def test_api_tools_capabilities_endpoint():
    """Verify /tools/capabilities returns human-readable tools summary table."""
    from backend.core.config import get_settings

    token = get_settings().security.session_token
    auth_headers = {"Authorization": f"Bearer {token}"}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/tools/capabilities", headers=auth_headers)
        assert res.status_code == 200
        data = res.json()
        assert isinstance(data, list)
        time_tool = next((t for t in data if t["name"] == "get_current_time"), None)
        assert time_tool is not None
        assert time_tool["tier"] == "T0"


@pytest.mark.asyncio
async def test_api_tools_execute_endpoint():
    """Verify POST /tools/execute validates payload, checks permissions, and runs tool."""
    from backend.core.config import get_settings

    token = get_settings().security.session_token
    auth_headers = {"Authorization": f"Bearer {token}"}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "tool_name": "get_current_time",
            "arguments": {"timezone": "UTC"},
            "dry_run": False,
            "confirmed": False,
        }
        res = await client.post("/tools/execute", json=payload, headers=auth_headers)
        assert res.status_code == 200
        result = res.json()
        assert result["tool_name"] == "get_current_time"
        assert result["success"] is True
        assert result["output"]["timezone"] == "UTC"
