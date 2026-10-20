"""Goal understanding, agent routing, and verifiable plan generation."""

import json
import re
from dataclasses import dataclass
from typing import Any

from backend.agent.subagents import SubAgent, get_subagent
from backend.brain.ollama import ollama_provider
from backend.core.logging import get_logger
from backend.tools.registry import tool_registry

logger = get_logger("agent.planner")


@dataclass
class PlanStep:
    """A discrete verifiable action in an agent plan."""

    index: int
    title: str
    tool_name: str
    arguments: dict[str, Any]
    expected_verification: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "title": self.title,
            "tool_name": self.tool_name,
            "arguments": self.arguments,
            "expected_verification": self.expected_verification,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PlanStep":
        return cls(
            index=int(data.get("index", 1)),
            title=str(data.get("title", "")),
            tool_name=str(data.get("tool_name", "")),
            arguments=dict(data.get("arguments", {})),
            expected_verification=str(data.get("expected_verification", "")),
        )


@dataclass
class Plan:
    """An executable multi-step agent plan."""

    goal: str
    agent_type: str
    steps: list[PlanStep]
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "goal": self.goal,
            "agent_type": self.agent_type,
            "steps": [s.to_dict() for s in self.steps],
            "explanation": self.explanation,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Plan":
        return cls(
            goal=str(data.get("goal", "")),
            agent_type=str(data.get("agent_type", "supervisor")),
            steps=[PlanStep.from_dict(s) for s in data.get("steps", [])],
            explanation=str(data.get("explanation", "")),
        )


class GoalPlanner:
    """Synthesizes structured multi-step execution plans from natural language goals."""

    def select_agent_for_goal(self, goal: str, preferred: str = "auto") -> SubAgent:
        """Heuristically or explicitly routes a user goal to the best specialist sub-agent."""
        if preferred != "auto":
            return get_subagent(preferred)

        lower = goal.lower()
        if any(
            w in lower
            for w in ("file", "folder", "directory", "download", "rename", "delete", "duplicate")
        ):
            return get_subagent("file_organizer")
        if any(
            w in lower
            for w in ("search", "research", "web", "article", "youtube", "transcript", "browse")
        ):
            return get_subagent("researcher")
        if any(
            w in lower
            for w in ("code", "python", "script", "document", "docx", "excel", "markdown")
        ):
            return get_subagent("coder")
        if any(w in lower for w in ("task", "schedule", "routine", "remind", "monitor", "watch")):
            return get_subagent("scheduler")
        if any(
            w in lower
            for w in (
                "system",
                "cpu",
                "ram",
                "volume",
                "process",
                "clipboard",
                "battery",
                "weather",
            )
        ):
            return get_subagent("system")

        return get_subagent("supervisor")

    async def plan(
        self,
        goal: str,
        agent_type: str = "auto",
        max_steps: int = 10,
        model: str | None = None,
    ) -> Plan:
        """Decompose goal into a validated, small, verifiable step sequence."""
        subagent = self.select_agent_for_goal(goal, agent_type)
        logger.info("Planning goal '%s' using agent '%s'", goal[:50], subagent.name)

        # Retrieve available tools for this subagent
        tools_info: list[dict[str, Any]] = []
        for tool in tool_registry.list_tools():
            auth, _ = subagent.can_use_tool(tool.name, tool.tier)
            if auth:
                tools_info.append(
                    {
                        "name": tool.name,
                        "description": tool.description,
                        "tier": tool.tier.value,
                        "parameters": getattr(
                            tool, "parameters_schema", getattr(tool, "parameters", {})
                        ),
                    }
                )

        # Attempt structured planning via LLM
        plan: Plan | None = None
        if await ollama_provider.is_available():
            try:
                plan = await self._plan_with_llm(goal, subagent, tools_info, max_steps, model=model)
            except Exception as e:
                logger.warning(
                    "LLM planning encountered exception: %s. Falling back to heuristic planner.", e
                )

        # Fallback to deterministic heuristic plan if LLM unavailable or plan invalid
        if not plan or not plan.steps:
            logger.info("Plan generation: planned by heuristic fallback, not by the model.")
            plan = self._plan_with_heuristics(goal, subagent)

        # Final validation pass against registry and boundaries
        validated_steps: list[PlanStep] = []
        for i, step in enumerate(plan.steps[:max_steps], start=1):
            step.index = i
            # Check tool registration
            resolved_tool = tool_registry.get(step.tool_name)
            if not resolved_tool:
                logger.warning("Dropping unregistered tool '%s' from plan", step.tool_name)
                continue

            # Check subagent authorization
            auth, reason = subagent.can_use_tool(step.tool_name, resolved_tool.tier)
            if not auth:
                logger.warning(
                    "Dropping unauthorized tool '%s' for agent %s: %s",
                    step.tool_name,
                    subagent.name,
                    reason,
                )
                continue

            validated_steps.append(step)

        plan.steps = validated_steps
        plan.agent_type = subagent.name
        return plan

    async def _plan_with_llm(
        self,
        goal: str,
        subagent: SubAgent,
        tools_info: list[dict[str, Any]],
        max_steps: int,
        model: str | None = None,
    ) -> Plan | None:
        """Use local LLM to generate a structured JSON execution plan."""
        from backend.brain.router import ModelRole, model_router

        target_model = model or model_router.get_model_for_role(ModelRole.REASONING)
        tools_summary = "\n".join(
            [f"- {t['name']}: {t['description']} (tier: {t['tier']})" for t in tools_info]
        )

        prompt = (
            f"You are the JARVIS Tactical Planner coordinating the '{subagent.name}' sub-agent.\n"
            f'User Goal: "{goal}"\n\n'
            f"Available Registered Tools for this agent:\n{tools_summary}\n\n"
            f"Instructions:\n"
            f"1. Break the goal into 1 to {max_steps} small, discrete, verifiable steps.\n"
            f"2. Use ONLY tool names from the available list above.\n"
            f"3. Provide realistic argument dictionaries matching tool requirements.\n"
            f"4. For each step, state what state change verifies completion in "
            f"'expected_verification'.\n"
            f"5. Return ONLY valid JSON with this exact schema:\n"
            "{\n"
            f'  "agent_type": "{subagent.name}",\n'
            '  "explanation": "Rationale for this plan",\n'
            '  "steps": [\n'
            "    {\n"
            '      "index": 1,\n'
            '      "title": "Descriptive step title",\n'
            '      "tool_name": "exact_tool_name",\n'
            '      "arguments": {},\n'
            '      "expected_verification": "Observable outcome to verify"\n'
            "    }\n"
            "  ]\n"
            "}"
        )

        response = await ollama_provider.chat(
            messages=[{"role": "user", "content": prompt}],
            model=target_model,
            temperature=0.1,
            max_tokens=800,
        )

        raw = response.content.strip()
        # Clean potential markdown fences
        if "```json" in raw:
            raw = raw.split("```json", 1)[1].split("```", 1)[0].strip()
        elif "```" in raw:
            raw = raw.split("```", 1)[1].split("```", 1)[0].strip()

        # Find first JSON object
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            raw = match.group(0)

        data = json.loads(raw)
        return Plan.from_dict(data)

    def _plan_with_heuristics(self, goal: str, subagent: SubAgent) -> Plan:
        """Deterministic heuristic plan builder for reliable operation."""
        lower = goal.lower()
        steps: list[PlanStep] = []

        if "weather" in lower:
            loc = "auto"
            match = re.search(r"in ([\w\s]+)", lower)
            if match:
                loc = match.group(1).strip()
            steps.append(
                PlanStep(
                    index=1,
                    title="Fetch real-time weather conditions",
                    tool_name="get_weather",
                    arguments={"location": loc},
                    expected_verification="Weather conditions and temperature returned",
                )
            )
        elif "system" in lower or "cpu" in lower or "ram" in lower or "specs" in lower:
            steps.append(
                PlanStep(
                    index=1,
                    title="Gather host system telemetry",
                    tool_name="get_system_info",
                    arguments={},
                    expected_verification="CPU, RAM, and OS telemetry returned",
                )
            )
        elif "research" in lower or "search" in lower or "find out" in lower:
            topic = re.sub(r"^(research|search for|search|find out about)\s*", "", lower).strip()
            if not topic:
                topic = goal
            steps.append(
                PlanStep(
                    index=1,
                    title=f"Execute targeted web research on '{topic}'",
                    tool_name="web_search",
                    arguments={"query": topic, "max_results": 4},
                    expected_verification="Non-empty list of verified web sources returned",
                )
            )
        elif "task" in lower or "remind" in lower or "todo" in lower:
            title = re.sub(r"^(create task|add task|remind me to|task:)\s*", "", lower).strip()
            if not title:
                title = goal
            steps.append(
                PlanStep(
                    index=1,
                    title=f"Record task '{title}' in database",
                    tool_name="create_task",
                    arguments={"title": title, "priority": "medium"},
                    expected_verification="Task persisted in SQLite tasks table",
                )
            )
        else:
            # General fallback: check capabilities or time
            steps.append(
                PlanStep(
                    index=1,
                    title="Query system capabilities",
                    tool_name="get_capabilities",
                    arguments={},
                    expected_verification="Capabilities profile returned",
                )
            )

        return Plan(
            goal=goal,
            agent_type=subagent.name,
            steps=steps,
            explanation="planned by heuristic fallback, not by the model.",
        )


goal_planner = GoalPlanner()
