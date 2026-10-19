"""Specialist sub-agents with scoped tool permissions and role definitions."""

from dataclasses import dataclass
from typing import Any

from backend.security.permissions import PermissionTier


@dataclass(frozen=True)
class SubAgentProfile:
    """Immutable metadata profile for a specialist sub-agent."""

    name: str
    role: str
    description: str
    allowed_tools: frozenset[str]
    max_tier: PermissionTier


class SubAgent:
    """Base class for specialist sub-agents with strict tool boundary enforcement."""

    def __init__(self, profile: SubAgentProfile) -> None:
        self.profile = profile

    @property
    def name(self) -> str:
        return self.profile.name

    @property
    def role(self) -> str:
        return self.profile.role

    @property
    def description(self) -> str:
        return self.profile.description

    @property
    def allowed_tools(self) -> frozenset[str]:
        return self.profile.allowed_tools

    @property
    def max_tier(self) -> PermissionTier:
        return self.profile.max_tier

    def can_use_tool(self, tool_name: str, tool_tier: PermissionTier) -> tuple[bool, str]:
        """Check whether this sub-agent is authorized to execute the requested tool."""
        if "*" not in self.allowed_tools and tool_name not in self.allowed_tools:
            return (
                False,
                f"Tool '{tool_name}' is not in the allowed toolset for {self.name} "
                f"(allowed: {sorted(list(self.allowed_tools))}).",
            )

        # Enforce max tier ceiling (T0 < T1 < T2 < T3 < T4 < FORBIDDEN)
        tier_hierarchy = {
            PermissionTier.T0: 0,
            PermissionTier.T1: 1,
            PermissionTier.T2: 2,
            PermissionTier.T3: 3,
            PermissionTier.T4: 4,
            PermissionTier.FORBIDDEN: 99,
        }
        if tier_hierarchy.get(tool_tier, 99) > tier_hierarchy.get(self.max_tier, 0):
            return (
                False,
                f"Tool '{tool_name}' requires tier {tool_tier.value}, which exceeds "
                f"{self.name}'s maximum tier ceiling of {self.max_tier.value}.",
            )

        return True, "Authorized"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "role": self.role,
            "description": self.description,
            "allowed_tools": sorted(list(self.allowed_tools)),
            "max_tier": self.max_tier.value,
        }


class SupervisorAgent(SubAgent):
    """Coordinates high-level goals, decomposes tasks, and delegates to specialists."""

    def __init__(self) -> None:
        super().__init__(
            SubAgentProfile(
                name="supervisor",
                role="Tactical Supervisor & Orchestrator",
                description=(
                    "General-purpose planner and orchestrator capable of full system coordination."
                ),
                allowed_tools=frozenset(["*"]),
                max_tier=PermissionTier.T4,
            )
        )


class ResearcherAgent(SubAgent):
    """Specialist sub-agent strictly restricted to read-only web and local knowledge research."""

    def __init__(self) -> None:
        super().__init__(
            SubAgentProfile(
                name="researcher",
                role="Web & Knowledge Intelligence Specialist",
                description=(
                    "Performs web searches, article fetches, transcript summaries, "
                    "and knowledge queries."
                ),
                allowed_tools=frozenset(
                    [
                        "web_search",
                        "fetch_web_page",
                        "summarize_web_page",
                        "summarize_page",
                        "summarize_youtube_video",
                        "youtube_transcript",
                        "deep_research",
                        "search_knowledge",
                        "get_current_time",
                        "current_time",
                    ]
                ),
                max_tier=PermissionTier.T0,
            )
        )


class FileOrganizerAgent(SubAgent):
    """Specialist sub-agent for local file organization, indexing, and cleanup."""

    def __init__(self) -> None:
        super().__init__(
            SubAgentProfile(
                name="file_organizer",
                role="File & Directory Workspace Manager",
                description=(
                    "Finds, inspects, organizes, moves, copies, and safely deletes user documents."
                ),
                allowed_tools=frozenset(
                    [
                        "search_files",
                        "read_document",
                        "create_folder",
                        "move_file",
                        "copy_file",
                        "bulk_rename",
                        "find_duplicates",
                        "safe_delete",
                        "get_current_time",
                        "current_time",
                    ]
                ),
                max_tier=PermissionTier.T4,
            )
        )


class CoderAgent(SubAgent):
    """Specialist sub-agent for code exploration, document generation, and syntax assistance."""

    def __init__(self) -> None:
        super().__init__(
            SubAgentProfile(
                name="coder",
                role="Coding & Technical Author",
                description="Reads codebases, generates documentation, and inspects files.",
                allowed_tools=frozenset(
                    [
                        "search_files",
                        "read_document",
                        "generate_document",
                        "get_current_time",
                        "current_time",
                        "get_system_info",
                        "system_info",
                    ]
                ),
                max_tier=PermissionTier.T2,
            )
        )


class SchedulerAgent(SubAgent):
    """Specialist sub-agent for task management and web change monitors."""

    def __init__(self) -> None:
        super().__init__(
            SubAgentProfile(
                name="scheduler",
                role="Routine, Tasks & Monitors Manager",
                description="Creates and tracks tasks, routines, and webpage monitors.",
                allowed_tools=frozenset(
                    [
                        "create_task",
                        "list_tasks",
                        "update_task",
                        "get_current_time",
                        "current_time",
                        "page_monitor",
                    ]
                ),
                max_tier=PermissionTier.T2,
            )
        )


class SystemAgent(SubAgent):
    """Specialist sub-agent for local system telemetry, audio, and environment checks."""

    def __init__(self) -> None:
        super().__init__(
            SubAgentProfile(
                name="system",
                role="System Telemetry & Controls Operator",
                description=(
                    "Queries CPU, RAM, active processes, volume levels, and clipboard contents."
                ),
                allowed_tools=frozenset(
                    [
                        "get_system_info",
                        "system_info",
                        "list_running_processes",
                        "list_processes",
                        "system_volume",
                        "clipboard",
                        "get_weather",
                        "weather",
                        "get_current_time",
                        "current_time",
                        "get_capabilities",
                    ]
                ),
                max_tier=PermissionTier.T1,
            )
        )


# Global registry of sub-agents
_SUBAGENTS: dict[str, SubAgent] = {
    "supervisor": SupervisorAgent(),
    "researcher": ResearcherAgent(),
    "file_organizer": FileOrganizerAgent(),
    "coder": CoderAgent(),
    "scheduler": SchedulerAgent(),
    "system": SystemAgent(),
}


def get_subagent(name: str) -> SubAgent:
    """Retrieve sub-agent by name, defaulting to supervisor."""
    return _SUBAGENTS.get(name.lower(), _SUBAGENTS["supervisor"])


def list_subagents() -> list[SubAgent]:
    """Return all registered specialist sub-agents."""
    return list(_SUBAGENTS.values())
