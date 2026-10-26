from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel

from backend.security.permissions import PermissionTier


class ToolResult(BaseModel):
    """Result of a tool execution or preview."""

    tool_name: str
    tier: PermissionTier
    success: bool
    output: Any = None
    error: str | None = None
    requires_confirmation: bool = False
    approval_id: str | None = None
    preview: dict[str, Any] | None = None
    execution_time_ms: float = 0.0
    untrusted_output: bool = False


class BaseTool(ABC):
    """Abstract base class for all JARVIS tools."""

    name: str
    description: str
    tier: PermissionTier
    parameters_schema: dict[str, Any]
    is_enabled: bool = True
    timeout_seconds: float = 10.0
    redacted_parameters: frozenset[str] = frozenset()
    untrusted_output: bool = False
    require_exact_approval: bool = False

    @abstractmethod
    async def execute(self, **kwargs: Any) -> Any:
        """Execute the tool action."""
        raise NotImplementedError

    async def dry_run(self, **kwargs: Any) -> dict[str, Any]:
        """Preview the action consequences without executing it."""
        return {
            "tool": self.name,
            "tier": self.tier.value,
            "parameters": kwargs,
            "simulated": True,
        }
