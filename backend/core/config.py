"""Typed, validated, layered configuration system for JARVIS.

Layering precedence (lowest to highest):
1. Default model values (hardcoded defaults in Pydantic schema)
2. User/system config file (e.g. config/default.json or custom path)
3. Environment variables / .env file
"""

import json
import os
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


def get_default_data_dir() -> Path:
    """Return default runtime data directory outside cloud-synced folders."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "JARVIS" / "data"
    return Path.home() / ".jarvis" / "data"


def get_default_secrets_dir() -> Path:
    """Return default runtime secrets directory outside cloud-synced folders."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "JARVIS" / "secrets"
    return Path.home() / ".jarvis" / "secrets"


def is_onedrive_path(path: Path | str) -> bool:
    """Check if the given path is located inside OneDrive."""
    p_str = str(Path(path).resolve()).lower()
    if "onedrive" in p_str:
        return True
    for env_var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        val = os.environ.get(env_var)
        if val and str(Path(val).resolve()).lower() in p_str:
            return True
    return False


class ScreenshotSettings(BaseModel):
    """Screenshot audit and privacy settings."""

    enabled: bool = Field(default=True, description="Enable before/after UI action screenshots")
    retention_days: int = Field(
        default=3, ge=1, le=30, description="Audit screenshot retention in days"
    )
    max_files: int = Field(
        default=50, ge=5, le=500, description="Maximum stored audit screenshot count"
    )
    skip_sensitive: bool = Field(
        default=True, description="Skip capture when sensitive input detected"
    )


class SecuritySettings(BaseModel):
    """Security and autonomy settings."""

    autonomy_level: Literal["Ask-Everything", "Balanced", "Turbo"] = "Balanced"
    session_token: str = Field(
        default="",
        description="Session token for API / WebSocket authentication",
    )
    rate_limit_per_minute: int = Field(default=60, ge=1, le=600)
    kill_switch_active: bool = Field(default=False)
    blocked_model_patterns: list[str] = Field(
        default_factory=lambda: [
            "dolphin",
            "hermes",
            "abliterated",
            "uncensored",
            "dan",
            "evil",
            "wizard-vicuna-uncensored",
        ]
    )


class BrainSettings(BaseModel):
    """Local LLM and model router settings."""

    provider: Literal["ollama"] = "ollama"
    ollama_url: str = Field(default="http://127.0.0.1:11434")
    default_model: str = Field(default="llama3.2:3b")


class PathSettings(BaseModel):
    """File and directory paths."""

    data_dir: Path = Field(default_factory=get_default_data_dir)
    secrets_dir: Path = Field(default_factory=get_default_secrets_dir)
    config_dir: Path = Field(default=Path("config"))
    logs_dir: Path = Field(default_factory=lambda: get_default_data_dir() / "logs")
    models_dir: Path = Field(default_factory=lambda: get_default_data_dir() / "models")


class Settings(BaseSettings):
    """Top-level unified settings with layered overrides."""

    server: ServerSettings = Field(default_factory=ServerSettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    brain: BrainSettings = Field(default_factory=BrainSettings)
    paths: PathSettings = Field(default_factory=PathSettings)
    screenshots: ScreenshotSettings = Field(default_factory=ScreenshotSettings)

    # Convenience direct env overrides
    jarvis_env: Literal["development", "production", "test"] = "development"
    jarvis_host: str | None = None
    jarvis_port: int | None = None
    jarvis_frontend_port: int | None = None
    jarvis_log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] | None = None
    jarvis_session_token: str | None = None
    jarvis_autonomy_level: Literal["Ask-Everything", "Balanced", "Turbo"] | None = None
    jarvis_data_dir: Path | None = None
    jarvis_secrets_dir: Path | None = None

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
        if settings.jarvis_autonomy_level:
            settings.security.autonomy_level = settings.jarvis_autonomy_level
        if settings.jarvis_session_token:
            settings.security.session_token = settings.jarvis_session_token

        if settings.jarvis_data_dir:
            settings.paths.data_dir = Path(settings.jarvis_data_dir)
            settings.paths.logs_dir = settings.paths.data_dir / "logs"
        if settings.jarvis_secrets_dir:
            settings.paths.secrets_dir = Path(settings.jarvis_secrets_dir)

        # Ensure session token is present and valid
        if not settings.security.session_token:
            from backend.security.auth import get_or_create_session_token

            settings.security.session_token = get_or_create_session_token(
                settings.paths.secrets_dir / "session_token.txt"
            )
        else:
            from backend.security.auth import validate_token_strength

            validate_token_strength(settings.security.session_token)

        return settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached global settings accessor."""
    return Settings.load_layered()
