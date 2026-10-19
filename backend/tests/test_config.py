"""Tests for configuration system, typing, validation, and layering."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.core.config import ServerSettings, Settings


def test_server_settings_loopback_enforcement():
    """Verify that ServerSettings strictly enforces loopback binding."""
    # Valid loopback addresses
    s1 = ServerSettings(host="127.0.0.1")
    assert s1.host == "127.0.0.1"
    s2 = ServerSettings(host="localhost")
    assert s2.host == "localhost"

    # Invalid non-loopback addresses must fail validation
    with pytest.raises(ValidationError):
        ServerSettings(host="0.0.0.0")

    with pytest.raises(ValidationError):
        ServerSettings(host="192.168.1.50")


def test_settings_layered_loading(tmp_path: Path):
    """Verify that settings layer correctly from file to model."""
    custom_cfg = tmp_path / "custom_config.json"
    custom_cfg.write_text(
        json.dumps(
            {
                "server": {"port": 9090},
                "security": {"autonomy_level": "Ask-Everything"},
            }
        ),
        encoding="utf-8",
    )

    settings = Settings.load_layered(config_path=custom_cfg, env_file=None)
    assert settings.server.port == 9090
    assert settings.security.autonomy_level == "Ask-Everything"
    # Unchanged defaults persist
    assert settings.server.host == "127.0.0.1"
    assert settings.brain.provider == "ollama"
