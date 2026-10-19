"""Typed, validated, layered configuration system for JARVIS.

Layering precedence (lowest to highest):
1. Default model values (hardcoded defaults in Pydantic schema)
2. User/system config file (e.g. config/default.json or custom path)
3. Environment variables / .env file
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ServerSettings(BaseModel):
    """Server network and runtime settings."""

    host: str = Field(default="127.0.0.1", description="Backend bind host (must be loopback)")
    port: int = Field(default=8000, ge=1024, le=65535, description="Backend port")
    frontend_port: int = Field(default=5173, ge=1024, le=65535, description="Frontend port")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("host")
    @classmethod
    def validate_loopback(cls, v: str) -> str:
        """Enforce localhost/loopback binding for local-first security."""
        if v not in ("127.0.0.1", "localhost"):
            raise ValueError(f"Security violation: Backend must bind to loopback, got {v}")
        return v


class SecuritySettings(BaseModel):
    """Security and autonomy settings."""

    autonomy_level: Literal["Ask-Everything", "Balanced", "Turbo"] = "Balanced"
    session_token: str = Field(
        default="local-dev-session-token",
        description="Session token for API / WebSocket authentication",
    )
    rate_limit_per_minute: int = Field(default=60, ge=1, le=600)
    kill_switch_active: bool = Field(default=False)


class BrainSettings(BaseModel):
    """Local LLM and model router settings."""

    provider: Literal["ollama"] = "ollama"
    ollama_url: str = Field(default="http://127.0.0.1:11434")
    default_model: str = Field(default="qwen2.5:3b")


class PathSettings(BaseModel):
    """File and directory paths."""

    data_dir: Path = Field(default=Path("data"))
    config_dir: Path = Field(default=Path("config"))
    logs_dir: Path = Field(default=Path("logs"))


class Settings(BaseSettings):
    """Top-level unified settings with layered overrides."""

    server: ServerSettings = Field(default_factory=ServerSettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    brain: BrainSettings = Field(default_factory=BrainSettings)
    paths: PathSettings = Field(default_factory=PathSettings)

    # Convenience direct env overrides
    jarvis_env: Literal["development", "production", "test"] = "development"
    jarvis_host: str | None = None
    jarvis_port: int | None = None
    jarvis_frontend_port: int | None = None
    jarvis_log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] | None = None
    jarvis_session_token: str | None = None
    jarvis_autonomy_level: Literal["Ask-Everything", "Balanced", "Turbo"] | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def load_layered(
        cls,
        config_path: Path | str | None = None,
        env_file: Path | str | None = ".env",
    ) -> "Settings":
        """Load settings by layering default schema -> config file -> env vars."""
        file_data: dict[str, Any] = {}

        # Resolve config file path
        cfg_file: Path | None = None
        if config_path:
            cfg_file = Path(config_path)
        else:
            default_path = Path("config/default.json")
            if default_path.is_file():
                cfg_file = default_path

        if cfg_file and cfg_file.is_file():
            try:
                with open(cfg_file, encoding="utf-8") as f:
                    file_data = json.load(f)
            except Exception as e:
                # Log or warn on bad json
                raise ValueError(f"Failed to read config file at {cfg_file}: {e}") from e

        init_kwargs: dict[str, Any] = dict(file_data)
        if env_file and Path(env_file).is_file():
            init_kwargs["_env_file"] = env_file
        else:
            init_kwargs["_env_file"] = None
        settings = cls(**init_kwargs)

        # Apply direct top-level env overrides if provided
        if settings.jarvis_host:
            settings.server.host = settings.jarvis_host
        if settings.jarvis_port:
            settings.server.port = settings.jarvis_port
        if settings.jarvis_frontend_port:
            settings.server.frontend_port = settings.jarvis_frontend_port
        if settings.jarvis_log_level:
            settings.server.log_level = settings.jarvis_log_level
        if settings.jarvis_session_token:
            settings.security.session_token = settings.jarvis_session_token
        if settings.jarvis_autonomy_level:
            settings.security.autonomy_level = settings.jarvis_autonomy_level

        return settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached global settings accessor."""
    return Settings.load_layered()
