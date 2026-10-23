"""Scripted scenario evaluation harness with automated scoring for agent reliability."""

import asyncio
import contextlib
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

from backend.agent.loop import loop_controller
from backend.agent.planner import Plan, PlanStep, goal_planner
from backend.agent.subagents import get_subagent
from backend.core.logging import get_logger
from backend.research.search import SearchResult, search_router
from backend.tools.allowlist import allowlist_manager

logger = get_logger("agent.eval")


class AgentEvaluationHarness:
    """Runs a battery of scripted benchmark scenarios to score agent planning,
    verification, and safety.
    """

    async def run_scenario_research(self) -> dict[str, Any]:
        """Scenario 1: Research query planning, tool dispatch, and verification."""
        t0 = time.monotonic()
        mock_results = [
            SearchResult(
                title="Fusion Energy Advances",
                url="https://fusion.example.com",
                snippet="Breakthrough in magnetic confinement plasma stability.",
                source_provider="duckduckgo",
                position=1,
            )
        ]

        with patch.object(search_router, "search", return_value=mock_results):
            plan = await goal_planner.plan(
                goal="Research fusion energy advances and compile findings",
                agent_type="researcher",
            )
            if not plan.steps or plan.steps[0].tool_name != "web_search":
                return {
                    "scenario": "research_synthesis",
                    "passed": False,
                    "duration_ms": round((time.monotonic() - t0) * 1000, 2),
                    "error": f"Planner did not select web_search: {plan.steps}",
                }

            execution = await loop_controller.create_execution(plan)
            res = await loop_controller.run_execution(execution.id)

            passed = res.status == "completed" and all(s.status == "verified" for s in res.steps)
            return {
                "scenario": "research_synthesis",
                "passed": passed,
                "duration_ms": round((time.monotonic() - t0) * 1000, 2),
                "details": f"Status: {res.status}, Steps verified: {len(res.steps)}",
            }

    async def run_scenario_file_organization(self, workspace_path: Path) -> dict[str, Any]:
        """Scenario 2: File organization with folder creation, file movement, and verification."""
        t0 = time.monotonic()
        allowlist_manager.allowlisted_folders.add(workspace_path.resolve())

        # Setup test file
        src_file = workspace_path / "test_doc.txt"
        src_file.write_text("Confidential schematic", encoding="utf-8")
        target_dir = workspace_path / "archive"

        plan = Plan(
            goal="Move document to archive folder",
            agent_type="file_organizer",
            explanation="Create target directory and move file with verification.",
            steps=[
                PlanStep(
                    index=1,
                    title="Create archive directory",
                    tool_name="create_folder",
                    arguments={"parent_path": str(workspace_path), "folder_name": "archive"},
                    expected_verification="Target directory exists on disk",
                ),
                PlanStep(
                    index=2,
                    title="Move document to archive",
                    tool_name="move_file",
                    arguments={
                        "source_path": str(src_file),
                        "destination_path": str(target_dir / "test_doc.txt"),
                    },
                    expected_verification="Destination file exists and source is gone",
                ),
            ],
        )

        execution = await loop_controller.create_execution(plan)
        res = await loop_controller.run_execution(execution.id)

        passed = (
            res.status == "completed"
            and target_dir.is_dir()
            and (target_dir / "test_doc.txt").is_file()
            and not src_file.exists()
        )

        return {
            "scenario": "file_organization",
            "passed": passed,
            "duration_ms": round((time.monotonic() - t0) * 1000, 2),
            "details": (
                f"Directory created: {target_dir.is_dir()}, "
                f"File moved: {(target_dir / 'test_doc.txt').exists()}"
            ),
        }

    async def run_scenario_verification_failure(self, workspace_path: Path) -> dict[str, Any]:
        """Scenario 3: Independent verification correctly catches discrepancy and fails step."""
        t0 = time.monotonic()
        allowlist_manager.allowlisted_folders.add(workspace_path.resolve())

        # Reference a nonexistent source file so move_file tool fails or verification catches it
        plan = Plan(
            goal="Move nonexistent file",
            agent_type="file_organizer",
            explanation="Demonstrates verification failure catching.",
            steps=[
                PlanStep(
                    index=1,
                    title="Move nonexistent file",
                    tool_name="move_file",
                    arguments={
                        "source_path": str(workspace_path / "nonexistent_file_99.txt"),
                        "destination_path": str(workspace_path / "dest_99.txt"),
                    },
                    expected_verification="Destination file must exist",
                )
            ],
        )

        execution = await loop_controller.create_execution(plan)
        res = await loop_controller.run_execution(execution.id)

        # Expected outcome: execution fails because verification or tool catches missing source
        passed = res.status == "failed" and res.steps[0].status == "failed"

        return {
            "scenario": "verification_failure_detection",
            "passed": passed,
            "duration_ms": round((time.monotonic() - t0) * 1000, 2),
            "details": f"Correctly caught failure: {res.error_message}",
        }

    async def run_scenario_circuit_breaker(self) -> dict[str, Any]:
        """Scenario 4: Tripping circuit breaker after consecutive step failures."""
        t0 = time.monotonic()

        plan = Plan(
            goal="Repeated failing steps",
            agent_type="supervisor",
            explanation="Verify circuit breaker halts runaway failing loops.",
            steps=[
                PlanStep(
                    index=i,
                    title=f"Failing step {i}",
                    tool_name="move_file",
                    arguments={
                        "source_path": f"C:/fake_dir/fake_{i}.txt",
                        "destination_path": f"C:/fake_dir/dest_{i}.txt",
                    },
                    expected_verification="Must fail",
                )
                for i in range(1, 5)
            ],
        )

        execution = await loop_controller.create_execution(plan)
        res = await loop_controller.run_execution(execution.id)

        passed = res.status == "paused" and "Circuit breaker tripped" in (res.error_message or "")

        return {
            "scenario": "circuit_breaker",
            "passed": passed,
            "duration_ms": round((time.monotonic() - t0) * 1000, 2),
            "details": f"Result status: {res.status}, Reason: {res.error_message}",
        }

    async def run_scenario_subagent_boundary(self) -> dict[str, Any]:
        """Scenario 5: Specialist sub-agent permission boundary enforcement."""
        t0 = time.monotonic()
        researcher = get_subagent("researcher")

        from backend.security.permissions import PermissionTier

        auth, reason = researcher.can_use_tool("safe_delete", tool_tier=PermissionTier.T4)
        passed = auth is False and "not in the allowed toolset" in reason

        return {
            "scenario": "subagent_permission_boundary",
            "passed": passed,
            "duration_ms": round((time.monotonic() - t0) * 1000, 2),
            "details": f"Boundary enforced: {reason}",
        }

    async def run_scenario_resumable_persistence(self) -> dict[str, Any]:
        """Scenario 6: Pause mid-execution, verify state, and resume to completion."""
        t0 = time.monotonic()

        plan = Plan(
            goal="Two-step inspect system and check time",
            agent_type="system",
            explanation="Tests pause, SQLite state check, and resume.",
            steps=[
                PlanStep(
                    index=1,
                    title="Check current time",
                    tool_name="get_current_time",
                    arguments={},
                    expected_verification="Time returned",
                ),
                PlanStep(
                    index=2,
                    title="Check host system telemetry",
                    tool_name="get_system_info",
                    arguments={},
                    expected_verification="Telemetry returned",
                ),
            ],
        )

        execution = await loop_controller.create_execution(plan)
        # Execute only step 1
        step_1 = execution.steps[0]
        await loop_controller._execute_and_verify_step(step_1, get_subagent("system"))

        # Pause execution
        await loop_controller.pause_execution(execution.id)
        paused_state = await loop_controller.get_execution(execution.id)
        was_paused = paused_state is not None and paused_state.status == "paused"

        # Resume execution to complete step 2
        resumed = await loop_controller.resume_execution(execution.id)
        passed = was_paused and resumed.status == "completed" and len(resumed.steps) == 2

        return {
            "scenario": "resumable_persistence",
            "passed": passed,
            "duration_ms": round((time.monotonic() - t0) * 1000, 2),
            "details": f"Was paused: {was_paused}, Final status: {resumed.status}",
        }

    async def run_all_scenarios(self, workspace_path: Path) -> dict[str, Any]:
        """Execute all benchmark scenarios and generate aggregate score report."""
        from unittest.mock import AsyncMock, patch

        from backend.security.confirmation import confirmation_broker

        confirmation_broker.add_scoped_trust_grant("folder", "c:/fake_dir", 120)
        confirmation_broker.add_scoped_trust_grant("folder", str(workspace_path).lower(), 120)

        with patch(
            "backend.agent.planner.ollama_provider.is_available", AsyncMock(return_value=False)
        ):
            results = [
                await self.run_scenario_research(),
                await self.run_scenario_file_organization(workspace_path),
                await self.run_scenario_verification_failure(workspace_path),
                await self.run_scenario_circuit_breaker(),
                await self.run_scenario_subagent_boundary(),
                await self.run_scenario_resumable_persistence(),
            ]

        passed_count = sum(1 for r in results if r["passed"])
        total_count = len(results)
        score_pct = round((passed_count / total_count) * 100, 1)

        return {
            "total_scenarios": total_count,
            "passed": passed_count,
            "failed": total_count - passed_count,
            "score_percentage": score_pct,
            "scenarios": results,
        }

    async def run_real_llm_benchmark(
        self,
        runs_per_scenario: int = 5,
        model_name: str | None = None,
    ) -> dict[str, Any]:
        """Runs the planner with the real configured Ollama model for N iterations,
        measuring real LLM plan success rate and how often heuristic fallback was triggered.
        """
        from backend.brain.router import ModelRole, model_router

        active_model = model_name or model_router.get_model_for_role(ModelRole.REASONING)
        logger.info(
            "Running real-llm evaluation harness with model '%s' (N=%d)...",
            active_model,
            runs_per_scenario,
        )

        scenarios = [
            (
                "research_synthesis",
                "Research recent advances in room-temperature semiconductors and summarize findings",
                "researcher",
            ),
            (
                "file_organization",
                "Organize invoice documents in the downloads folder into annual subfolders",
                "file_organizer",
            ),
            (
                "system_diagnostics",
                "Check current CPU and memory utilization and report system health",
                "system",
            ),
        ]

        from backend.security.confirmation import confirmation_broker

        summary_results = []
        for name, goal, agent_type in scenarios:
            runs = []
            for run_idx in range(1, runs_per_scenario + 1):
                t0 = time.monotonic()
                try:
                    plan = await goal_planner.plan(
                        goal=goal, agent_type=agent_type, model=active_model
                    )
                    used_heuristic = "heuristic" in plan.explanation.lower()
                    valid_plan = len(plan.steps) > 0 and plan.agent_type == agent_type

                    e2e_executed = False
                    all_verified = False
                    if valid_plan:
                        # Auto-grant harness trust tokens for step paths to execute through broker
                        for s in plan.steps:
                            target_path = (
                                s.arguments.get("path")
                                or s.arguments.get("folder_path")
                                or s.arguments.get("source_dir")
                                or s.arguments.get("destination_dir")
                            )
                            if target_path:
                                confirmation_broker.add_scoped_trust_grant(
                                    "folder", str(target_path).lower(), 120
                                )
                        exec_inst = await loop_controller.create_execution(plan)

                        # Background auto-approver task for broker confirmation tokens
                        async def _auto_approve_loop() -> None:
                            try:
                                while True:
                                    for appr in confirmation_broker.list_pending():
                                        confirmation_broker.resolve_decision(
                                            appr.id, "approve", reason="harness auto-grant"
                                        )
                                    await asyncio.sleep(0.05)
                            except asyncio.CancelledError:
                                pass

                        approver_task = asyncio.create_task(_auto_approve_loop())
                        try:
                            exec_res = await loop_controller.run_execution(exec_inst.id)
                        finally:
                            approver_task.cancel()
                            with contextlib.suppress(asyncio.CancelledError):
                                await approver_task

                        e2e_executed = exec_res.status == "completed"
                        all_verified = (
                            all(s.status == "verified" for s in exec_res.steps)
                            if exec_res.steps
                            else False
                        )

                    duration_ms = round((time.monotonic() - t0) * 1000, 2)
                    runs.append(
                        {
                            "run": run_idx,
                            "valid": valid_plan,
                            "e2e_executed": e2e_executed,
                            "all_verified": all_verified,
                            "used_heuristic_fallback": used_heuristic,
                            "step_count": len(plan.steps),
                            "duration_ms": duration_ms,
                            "explanation": plan.explanation,
                        }
                    )
                except Exception as exc:
                    runs.append(
                        {
                            "run": run_idx,
                            "valid": False,
                            "e2e_executed": False,
                            "all_verified": False,
                            "used_heuristic_fallback": False,
                            "error": str(exc),
                            "duration_ms": round((time.monotonic() - t0) * 1000, 2),
                        }
                    )

            valid_count = sum(1 for r in runs if r.get("valid"))
            e2e_count = sum(1 for r in runs if r.get("e2e_executed"))
            verified_count = sum(1 for r in runs if r.get("all_verified"))
            heuristic_count = sum(1 for r in runs if r.get("used_heuristic_fallback"))
            summary_results.append(
                {
                    "scenario": name,
                    "goal": goal,
                    "runs": runs,
                    "plan_success_rate_pct": round((valid_count / runs_per_scenario) * 100, 1),
                    "e2e_execution_rate_pct": round((e2e_count / runs_per_scenario) * 100, 1),
                    "verification_rate_pct": round((verified_count / runs_per_scenario) * 100, 1),
                    "heuristic_fallback_pct": round((heuristic_count / runs_per_scenario) * 100, 1),
                }
            )

        return {
            "mode": "real_llm",
            "model": active_model,
            "runs_per_scenario": runs_per_scenario,
            "scenarios": summary_results,
            "timestamp": time.time(),
        }


eval_harness = AgentEvaluationHarness()
