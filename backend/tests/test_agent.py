"""Phase 8 Tests: Agent Planner, Controlled Execution Loop, Independent
Verification, and Sub-Agents.
"""

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.agent.eval_harness import eval_harness
from backend.agent.loop import loop_controller
from backend.agent.planner import Plan, PlanStep, goal_planner
from backend.agent.subagents import get_subagent, list_subagents
from backend.agent.verifier import step_verifier
from backend.api.app import app
from backend.brain.ollama import OllamaChatResponse
from backend.core.config import get_settings
from backend.security.confirmation import confirmation_broker
from backend.security.kill_switch import kill_switch
from backend.security.permissions import PermissionTier
from backend.tools.allowlist import allowlist_manager


@pytest.fixture
def temp_workspace(tmp_path: Path) -> Path:
    ws = tmp_path / "jarvis_agent_workspace"
    ws.mkdir(parents=True, exist_ok=True)
    allowlist_manager.allowlisted_folders.add(ws.resolve())
    return ws


# ============================================================================
# 1. Sub-Agent Boundaries and Permission Limits Tests
# ============================================================================


def test_subagent_boundary_enforcement() -> None:
    subagents = list_subagents()
    assert len(subagents) >= 6

    researcher = get_subagent("researcher")
    assert researcher.name == "researcher"
    assert researcher.max_tier == PermissionTier.T0

    # Authorized tool
    auth, _ = researcher.can_use_tool("web_search", PermissionTier.T0)
    assert auth is True

    # Unauthorized tool (not in toolset)
    unauth, reason = researcher.can_use_tool("create_folder", PermissionTier.T2)
    assert unauth is False
    assert "not in the allowed toolset" in reason

    # Unauthorized tier (exceeds max tier ceiling)
    file_org = get_subagent("file_organizer")
    auth_move, _ = file_org.can_use_tool("move_file", PermissionTier.T2)
    assert auth_move is True

    coder = get_subagent("coder")
    coder_auth, coder_reason = coder.can_use_tool("safe_delete", PermissionTier.T4)
    assert coder_auth is False
    assert "exceeds" in coder_reason or "not in the allowed" in coder_reason


# ============================================================================
# 2. Independent Step Verifier Tests
# ============================================================================


@pytest.mark.asyncio
async def test_step_verifier_folder_and_file_operations(temp_workspace: Path) -> None:
    # 1. create_folder verification
    target_dir = temp_workspace / "new_project"
    target_dir.mkdir(parents=True, exist_ok=True)

    verified, msg = await step_verifier.verify(
        tool_name="create_folder",
        arguments={"folder_path": str(target_dir)},
        result={"status": "success", "folder_path": str(target_dir)},
    )
    assert verified is True
    assert "Verified folder exists" in msg

    # Verification failure on missing folder
    bad_dir = temp_workspace / "ghost_folder"
    v_fail, msg_fail = await step_verifier.verify(
        tool_name="create_folder",
        arguments={"folder_path": str(bad_dir)},
        result={"status": "success", "folder_path": str(bad_dir)},
    )
    assert v_fail is False
    assert "does NOT exist" in msg_fail

    # 2. move_file verification
    src = temp_workspace / "orig.txt"
    dst = temp_workspace / "moved.txt"
    dst.write_text("Hello moved content", encoding="utf-8")
    # src does NOT exist, dst does exist -> verified move
    v_move, msg_move = await step_verifier.verify(
        tool_name="move_file",
        arguments={"source_path": str(src), "destination_path": str(dst)},
        result={"status": "success"},
    )
    assert v_move is True
    assert "Verified file moved" in msg_move

    # 3. safe_delete verification
    deleted_path = temp_workspace / "to_delete.txt"
    # Target does NOT exist -> verified delete
    v_del, msg_del = await step_verifier.verify(
        tool_name="safe_delete",
        arguments={"file_path": str(deleted_path)},
        result={"status": "success"},
    )
    assert v_del is True
    assert "safely removed" in msg_del


# ============================================================================
# 3. Goal Planner Tests
# ============================================================================


def test_goal_planner_routing() -> None:
    assert (
        goal_planner.select_agent_for_goal("organize my downloads folder").name == "file_organizer"
    )
    assert (
        goal_planner.select_agent_for_goal("search the web for quantum news").name == "researcher"
    )
    assert goal_planner.select_agent_for_goal("check system cpu and memory usage").name == "system"
    assert goal_planner.select_agent_for_goal("create a task to study physics").name == "scheduler"


@pytest.mark.asyncio
async def test_goal_planner_heuristic_plan() -> None:
    with patch("backend.agent.planner.ollama_provider.is_available", AsyncMock(return_value=False)):
        plan = await goal_planner.plan("check system memory and cpu", agent_type="system")
        assert plan.agent_type == "system"
        assert len(plan.steps) >= 1
        assert plan.steps[0].tool_name == "get_system_info"


@pytest.mark.asyncio
async def test_goal_planner_llm_json_parsing() -> None:
    mock_llm_json = json.dumps(
        {
            "agent_type": "researcher",
            "explanation": "Research quantum physics advances",
            "steps": [
                {
                    "index": 1,
                    "title": "Search quantum computing news",
                    "tool_name": "web_search",
                    "arguments": {"query": "quantum computing breakthroughs", "max_results": 3},
                    "expected_verification": "Web search returns sources",
                }
            ],
        }
    )

    mock_resp = OllamaChatResponse(
        content=mock_llm_json, model="qwen3:0.6b", prompt_tokens=10, completion_tokens=50
    )

    with (
        patch("backend.brain.ollama.ollama_provider.is_available", AsyncMock(return_value=True)),
        patch("backend.brain.ollama.ollama_provider.chat", AsyncMock(return_value=mock_resp)),
    ):
        plan = await goal_planner.plan("research quantum computing", agent_type="researcher")
        assert plan.agent_type == "researcher"
        assert len(plan.steps) == 1
        assert plan.steps[0].tool_name == "web_search"


# ============================================================================
# 4. Controlled Agent Execution Loop Tests
# ============================================================================


@pytest.mark.asyncio
async def test_agent_loop_execution_success() -> None:
    plan = Plan(
        goal="Check current time and list capabilities",
        agent_type="supervisor",
        explanation="Safe read-only execution test.",
        steps=[
            PlanStep(
                index=1,
                title="Get current time",
                tool_name="get_current_time",
                arguments={},
                expected_verification="Time returned",
            ),
            PlanStep(
                index=2,
                title="Get capabilities",
                tool_name="get_capabilities",
                arguments={},
                expected_verification="Capabilities profile returned",
            ),
        ],
    )

    execution = await loop_controller.create_execution(plan)
    assert execution.status == "pending"
    assert execution.total_steps == 2

    res = await loop_controller.run_execution(execution.id)
    assert res.status == "completed"
    assert res.current_step_index == 2
    assert all(s.status == "verified" for s in res.steps)


@pytest.mark.asyncio
async def test_agent_loop_verification_failure_handling(temp_workspace: Path) -> None:
    allowlist_manager.allowlisted_folders.add(temp_workspace.resolve())
    confirmation_broker.add_scoped_trust_grant("folder", str(temp_workspace).lower(), 60)

    # Step will fail because file does not exist
    plan = Plan(
        goal="Move missing file",
        agent_type="file_organizer",
        explanation="Demonstrates verification failure.",
        steps=[
            PlanStep(
                index=1,
                title="Move nonexistent file",
                tool_name="move_file",
                arguments={
                    "source_path": str(temp_workspace / "missing_file_001.txt"),
                    "destination_path": str(temp_workspace / "dest_001.txt"),
                },
                expected_verification="Destination must exist",
            )
        ],
    )

    execution = await loop_controller.create_execution(plan)
    res = await loop_controller.run_execution(execution.id)
    assert res.status == "failed"
    assert res.steps[0].status == "failed"
    assert res.error_message is not None


@pytest.mark.asyncio
async def test_agent_loop_circuit_breaker() -> None:
    # 4 consecutive failing steps should trip circuit breaker at 3
    plan = Plan(
        goal="Consecutive failing operations",
        agent_type="supervisor",
        explanation="Tests circuit breaker trip.",
        steps=[
            PlanStep(
                index=i,
                title=f"Fail step {i}",
                tool_name="move_file",
                arguments={
                    "source_path": f"C:/fake_dir/f_{i}.txt",
                    "destination_path": f"C:/fake_dir/d_{i}.txt",
                },
                expected_verification="Must fail",
            )
            for i in range(1, 5)
        ],
    )

    confirmation_broker.add_scoped_trust_grant("folder", "c:/fake_dir", 60)
    execution = await loop_controller.create_execution(plan)
    res = await loop_controller.run_execution(execution.id)
    assert res.status == "failed"
    assert all(step.status == "pending" for step in res.steps[1:])
    assert "dependent steps were not executed" in (res.error_message or "")


@pytest.mark.asyncio
async def test_agent_loop_pause_and_resume() -> None:
    plan = Plan(
        goal="Multi-step pause test",
        agent_type="supervisor",
        explanation="Test pause and resume state machine.",
        steps=[
            PlanStep(
                index=1,
                title="Step 1",
                tool_name="get_current_time",
                arguments={},
                expected_verification="Time",
            ),
            PlanStep(
                index=2,
                title="Step 2",
                tool_name="get_system_info",
                arguments={},
                expected_verification="Sys",
            ),
        ],
    )

    execution = await loop_controller.create_execution(plan)
    # Pause before execution starts
    await loop_controller.pause_execution(execution.id)

    res = await loop_controller.run_execution(execution.id)
    assert res.status == "paused"

    # Resume to completion
    resumed = await loop_controller.resume_execution(execution.id)
    assert resumed.status == "completed"
    assert all(s.status == "verified" for s in resumed.steps)


@pytest.mark.asyncio
async def test_agent_loop_kill_switch_halt() -> None:
    plan = Plan(
        goal="Kill switch test",
        agent_type="system",
        explanation="Test immediate halt when kill switch active.",
        steps=[
            PlanStep(
                index=1,
                title="Step 1",
                tool_name="get_current_time",
                arguments={},
                expected_verification="Time",
            )
        ],
    )

    execution = await loop_controller.create_execution(plan)
    kill_switch.halt()
    try:
        res = await loop_controller.run_execution(execution.id)
        assert res.status == "cancelled"
        assert "kill switch" in (res.error_message or "").lower()
    finally:
        kill_switch.reset()


# ============================================================================
# 5. Evaluation Harness Tests
# ============================================================================


@pytest.mark.asyncio
async def test_evaluation_harness_scenarios(temp_workspace: Path) -> None:
    confirmation_broker.add_scoped_trust_grant("folder", str(temp_workspace).lower(), 120)
    scorecard = await eval_harness.run_all_scenarios(temp_workspace)
    assert scorecard["total_scenarios"] == 6
    assert scorecard["passed"] == 6
    assert scorecard["score_percentage"] == 100.0


# ============================================================================
# 6. REST API Endpoints Tests
# ============================================================================


def test_api_agent_endpoints(temp_workspace: Path) -> None:
    token = get_settings().security.session_token
    auth_headers = {"Authorization": f"Bearer {token}"}
    client = TestClient(app)
    confirmation_broker.add_scoped_trust_grant("folder", str(temp_workspace).lower(), 120)

    # 1. GET /agent/subagents
    res_sub = client.get("/agent/subagents", headers=auth_headers)
    assert res_sub.status_code == 200
    assert len(res_sub.json()) >= 6

    # 2. POST /agent/plan
    res_plan = client.post(
        "/agent/plan",
        headers=auth_headers,
        json={"goal": "Check system memory", "agent_type": "system"},
    )
    assert res_plan.status_code == 200
    plan_data = res_plan.json()
    assert plan_data["agent_type"] == "system"
    assert len(plan_data["steps"]) >= 1

    # 3. POST /agent/execute
    res_exec = client.post(
        "/agent/execute",
        headers=auth_headers,
        json={
            "plan": {
                "goal": "Check time",
                "agent_type": "supervisor",
                "explanation": "Test",
                "steps": [
                    {
                        "index": 1,
                        "title": "Check time",
                        "tool_name": "get_current_time",
                        "arguments": {},
                        "expected_verification": "Time",
                    }
                ],
            }
        },
    )
    assert res_exec.status_code == 200
    exec_data = res_exec.json()
    assert exec_data["status"] == "completed"

    # 4. GET /agent/executions
    res_list = client.get("/agent/executions", headers=auth_headers)
    assert res_list.status_code == 200
    assert len(res_list.json()) >= 1

    # 5. GET /agent/executions/{id}
    exec_id = exec_data["id"]
    res_single = client.get(f"/agent/executions/{exec_id}", headers=auth_headers)
    assert res_single.status_code == 200
    assert res_single.json()["id"] == exec_id

    # 6. POST /agent/scenarios/run
    res_scenarios = client.post("/agent/scenarios/run", headers=auth_headers, json={})
    assert res_scenarios.status_code == 200
    assert res_scenarios.json()["passed"] == 6
