"""Model router for assigning candidate models to specialized roles."""

from enum import StrEnum

from pydantic import BaseModel, Field

from backend.core.config import get_settings


class ModelRole(StrEnum):
    """Specialized roles for local and hosted model routing."""

    FAST_CHAT = "fast_chat"
    REASONING = "reasoning"
    TOOL_CALLING = "tool_calling"
    EMBEDDINGS = "embeddings"
    VISION = "vision"


class ModelRoleConfig(BaseModel):
    """Configuration mapping model roles to specific model names."""

    fast_chat: str = Field(default="qwen3:0.6b", description="Fast model for conversation")
    reasoning: str = Field(default="dolphin3:8b", description="Model for deep reasoning/planning")
    tool_calling: str = Field(default="qwen3:0.6b", description="Model for structured tool calls")
    embeddings: str = Field(default="nomic-embed-text", description="Model for vector embeddings")
    vision: str = Field(default="llava:7b", description="Optional vision model")


class ModelRouter:
    """Selects and resolves the model to use for any given task."""

    def __init__(self, config: ModelRoleConfig | None = None) -> None:
        self.settings = get_settings()
        self.config = config or ModelRoleConfig(
            fast_chat=self.settings.brain.default_model,
            reasoning=self.settings.brain.default_model,
            tool_calling=self.settings.brain.default_model,
        )

    def get_model_for_role(self, role: ModelRole) -> str:
        """Resolve model identifier for a given role."""
        return getattr(self.config, role.value, self.settings.brain.default_model)

    def update_role_model(self, role: ModelRole, model_name: str) -> None:
        """Update model mapped to a role."""
        setattr(self.config, role.value, model_name)

    def auto_assign_from_installed(self, installed_model_names: list[str]) -> None:
        """Intelligently assign installed models to appropriate roles."""
        if not installed_model_names:
            return

        # Prefer smaller/faster models for fast_chat
        for name in installed_model_names:
            lower = name.lower()
            if any(k in lower for k in ("0.5b", "0.6b", "1.5b", "3b", "qwen")):
                self.config.fast_chat = name
                self.config.tool_calling = name
                break
        else:
            self.config.fast_chat = installed_model_names[0]
            self.config.tool_calling = installed_model_names[0]

        # Prefer larger models for reasoning
        for name in installed_model_names:
            lower = name.lower()
            if any(k in lower for k in ("7b", "8b", "14b", "dolphin", "llama")):
                self.config.reasoning = name
                break
        else:
            self.config.reasoning = installed_model_names[0]
