"""Model router for assigning candidate models to specialized roles with safety gating."""

import asyncio
import re
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from backend.core.config import get_settings
from backend.core.logging import get_logger
from backend.storage.settings_store import SettingsStore

logger = get_logger("brain.router")


class ModelRole(StrEnum):
    """Specialized roles for local and hosted model routing."""

    FAST_CHAT = "fast_chat"
    REASONING = "reasoning"
    TOOL_CALLING = "tool_calling"
    EMBEDDINGS = "embeddings"
    VISION = "vision"


class ModelSafetyViolationError(ValueError):
    """Raised when an uncensored/low-refusal model is assigned to an agent or tool-calling role."""

    pass


class ModelRoleConfig(BaseModel):
    """Configuration mapping model roles to specific model names."""

    fast_chat: str = Field(default="llama3.2:3b", description="Fast model for conversation")
    reasoning: str = Field(default="llama3.2:3b", description="Model for deep reasoning/planning")
    tool_calling: str = Field(default="llama3.2:3b", description="Model for structured tool calls")
    embeddings: str = Field(default="nomic-embed-text", description="Model for vector embeddings")
    vision: str = Field(default="llava:7b", description="Optional vision model")


class ModelRouter:
    """Selects and resolves the model to use for any given task with safety enforcement."""

    def __init__(self, config: ModelRoleConfig | None = None) -> None:
        self._manual_roles: set[ModelRole] = set()
        self._preferences_lock = asyncio.Lock()
        self.settings = get_settings()
        self.config = config or ModelRoleConfig(
            fast_chat=self.settings.brain.default_model,
            reasoning=self.settings.brain.default_model,
            tool_calling=self.settings.brain.default_model,
        )

    def is_model_blocked_for_agent_roles(self, model_name: str) -> tuple[bool, str | None]:
        """Check if model name matches any blocked uncensored/low-refusal pattern."""
        lower_name = model_name.lower().strip()
        patterns = self.settings.security.blocked_model_patterns
        for pat in patterns:
            if pat.lower() in lower_name:
                return True, pat
        return False, None

    def get_model_for_role(self, role: ModelRole) -> str:
        """Resolve model identifier for a given role."""
        return getattr(self.config, role.value, self.settings.brain.default_model)

    def _validate_assignment(self, role: ModelRole, model_name: str) -> tuple[str, str | None]:
        if not isinstance(model_name, str):
            raise ValueError("Model name must be a string")
        model_name = model_name.strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:@-]{0,255}", model_name):
            raise ValueError("Model name is empty or contains unsupported characters")
        is_blocked, pattern = self.is_model_blocked_for_agent_roles(model_name)

        # Enforce Section A10 model policy:
        # tool_calling and reasoning/planning roles MUST NOT be uncensored/low-refusal fine-tunes
        if role in (ModelRole.TOOL_CALLING, ModelRole.REASONING) and is_blocked:
            raise ModelSafetyViolationError(
                f"Model policy refusal: Model '{model_name}' matches low-refusal pattern '{pattern}'. "
                f"Uncensored/low-refusal models are prohibited from tool-calling and reasoning roles."
            )

        warning = None
        if role == ModelRole.FAST_CHAT and is_blocked:
            warning = (
                f"Model '{model_name}' is an uncensored/low-refusal fine-tune. "
                "Tool-calling and agent capabilities are strictly prohibited with this model."
            )
        return model_name, warning

    def update_role_model(self, role: ModelRole, model_name: str) -> dict[str, Any]:
        """Apply an already-authorized assignment in memory with policy validation."""
        model_name, warning = self._validate_assignment(role, model_name)
        if warning:
            logger.warning("Safety policy warning for fast_chat: %s", warning)

        setattr(self.config, role.value, model_name)
        self._manual_roles.add(role)
        logger.info("Updated role %s -> %s", role.value, model_name)
        return {"role": role.value, "model": model_name, "warning": warning}

    async def save_role_models(self, updates: dict[ModelRole, str], store: SettingsStore | None = None) -> dict[str, Any]:
        """Validate every role, persist atomically, then publish the in-memory choice."""
        async with self._preferences_lock:
            assignments = {role: self._validate_assignment(role, name) for role, name in updates.items()}
            if assignments:
                await (store or SettingsStore()).set_many({"model_" + role.value: value[0] for role, value in assignments.items()})
                for role, (name, _) in assignments.items():
                    self.update_role_model(role, name)
            return {"status": "success", "config": self.config.model_dump(),
                    "warnings": [warning for _, warning in assignments.values() if warning]}

    async def restore_saved_roles(self, store: SettingsStore | None = None) -> dict[str, str]:
        """Restore explicit choices before discovery, including unavailable local models.

        Missing models stay selected so an unavailable preference is never silently
        replaced or downloaded. Invalid/blocked privileged assignments are ignored.
        """
        async with self._preferences_lock:
            saved = await (store or SettingsStore()).get_many(["model_" + role.value for role in ModelRole])
            restored: dict[str, str] = {}
            for role in ModelRole:
                name = saved.get("model_" + role.value)
                if name is None:
                    continue
                try:
                    result = self.update_role_model(role, name)
                except ValueError:
                    logger.warning("Ignored invalid or policy-blocked saved model for role %s", role.value)
                    continue
                restored[role.value] = result["model"]
            return restored

    def auto_assign_from_installed(self, installed_model_names: list[str]) -> None:
        """Intelligently assign installed models to appropriate roles respecting safety policy."""
        if not installed_model_names:
            return
        manual_models = {role: self.get_model_for_role(role) for role in self._manual_roles}

        # Filter safe models for tool calling and reasoning
        safe_models = [
            m for m in installed_model_names if not self.is_model_blocked_for_agent_roles(m)[0]
        ]

        # Fast Chat: prefer llama3.2:3b, then lightweight models
        for name in installed_model_names:
            if "llama3.2" in name.lower():
                self.config.fast_chat = name
                break
        else:
            for name in installed_model_names:
                lower = name.lower()
                if any(k in lower for k in ("0.5b", "0.6b", "1.5b", "3b", "qwen")):
                    self.config.fast_chat = name
                    break
            else:
                self.config.fast_chat = installed_model_names[0]

        # Tool Calling: MUST be a safe model (prefer llama3.2:3b, then safe models)
        if safe_models:
            for name in safe_models:
                if "llama3.2" in name.lower():
                    self.config.tool_calling = name
                    break
            else:
                for name in safe_models:
                    lower = name.lower()
                    if any(k in lower for k in ("qwen", "llama", "3b", "7b", "8b")):
                        self.config.tool_calling = name
                        break
                else:
                    self.config.tool_calling = safe_models[0]
        else:
            logger.warning("No safe models installed for tool-calling role!")
            self.config.tool_calling = self.settings.brain.default_model

        # Reasoning: MUST be a safe model (prefer llama3.2:3b, then larger safe models)
        if safe_models:
            for name in safe_models:
                if "llama3.2" in name.lower():
                    self.config.reasoning = name
                    break
            else:
                for name in safe_models:
                    lower = name.lower()
                    if any(k in lower for k in ("8b", "7b", "14b", "32b", "70b", "llama", "qwen")):
                        self.config.reasoning = name
                        break
                else:
                    self.config.reasoning = safe_models[0]

        else:
            logger.warning("No safe models installed for reasoning role!")
            self.config.reasoning = self.settings.brain.default_model

        # Use the installed sub-billion model for the everyday desktop session.
        # Larger models remain selectable; never download or load them implicitly.
        lightweight = next((name for name in safe_models if name == "qwen3:0.6b"), None)
        if lightweight:
            self.config.fast_chat = lightweight
            self.config.tool_calling = lightweight
            self.config.reasoning = lightweight
        for role, model in manual_models.items():
            setattr(self.config, role.value, model)


model_router = ModelRouter()
