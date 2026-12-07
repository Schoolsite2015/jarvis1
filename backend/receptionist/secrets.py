"""DPAPI-protected credential storage for Call Center realtime voice providers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.core.config import get_settings, is_onedrive_path
from backend.security.auth import set_user_only_file_permissions
from backend.vault.crypto import VaultError, dpapi

_SECRET_FILENAME = "receptionist_provider_keys.dpapi"
_API_KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_-]{16,}")


def _secrets_file(path: Path | None = None) -> Path:
    target = path or (get_settings().paths.secrets_dir / _SECRET_FILENAME)
    raw = str(target)
    if ".." in target.parts or raw.startswith(("\\\\", "//")) or is_onedrive_path(target):
        raise VaultError("Cloud-synced or non-canonical secret storage is prohibited")
    return target


def scrub_secret(text: str, *secrets_to_hide: str | None) -> str:
    """Strip any known API key or Google API key pattern from logs/errors."""
    clean = str(text or "")
    for secret in secrets_to_hide:
        if secret and len(secret) >= 6:
            clean = clean.replace(secret, "[REDACTED_API_KEY]")
    clean = _API_KEY_PATTERN.sub("[REDACTED_API_KEY]", clean)
    clean = re.sub(r"([?&](?:key|access_token)=)[^&\s]+", r"\1[REDACTED]", clean, flags=re.I)
    return clean


def mask_key_hint(api_key: str | None) -> str | None:
    if not api_key:
        return None
    stripped = api_key.strip()
    if len(stripped) < 8:
        return "Configured"
    return f"••••{stripped[-4:]}"


def _read_map(path: Path | None = None) -> dict[str, str]:
    target = _secrets_file(path)
    if not target.exists():
        return {}
    blob = target.read_bytes()
    if not blob:
        return {}
    raw = dpapi(blob, decrypt=True)
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise VaultError("Provider secret store format is invalid")
    return {str(k): str(v) for k, v in data.items() if isinstance(v, str) and v}


def _write_map(values: dict[str, str], path: Path | None = None) -> None:
    target = _secrets_file(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not values:
        if target.exists():
            target.unlink()
        return
    payload = json.dumps(values, separators=(",", ":")).encode("utf-8")
    wrapped = dpapi(payload, decrypt=False)
    tmp = target.with_suffix(".tmp")
    tmp.write_bytes(wrapped)
    set_user_only_file_permissions(tmp)
    tmp.replace(target)
    set_user_only_file_permissions(target)


class ReceptionistSecretStore:
    """Stores provider API keys encrypted with CurrentUser DPAPI outside Git/OneDrive."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path

    def get_api_key(self, provider: str = "gemini_live") -> str | None:
        try:
            values = _read_map(self._path)
        except Exception:
            return None
        key = values.get(provider, "").strip()
        return key or None

    def set_api_key(self, api_key: str, provider: str = "gemini_live") -> dict[str, Any]:
        clean = api_key.strip()
        if not clean or len(clean) < 12 or len(clean) > 512 or any(ch.isspace() for ch in clean):
            raise ValueError("API key must be 12-512 non-whitespace characters")
        values = {}
        try:
            values = _read_map(self._path)
        except Exception:
            values = {}
        values[provider] = clean
        _write_map(values, self._path)
        return self.status(provider)

    def clear_api_key(self, provider: str = "gemini_live") -> dict[str, Any]:
        try:
            values = _read_map(self._path)
        except Exception:
            values = {}
        values.pop(provider, None)
        _write_map(values, self._path)
        return self.status(provider)

    def status(self, provider: str = "gemini_live") -> dict[str, Any]:
        key = self.get_api_key(provider)
        return {
            "provider": provider,
            "configured": bool(key),
            "masked_hint": mask_key_hint(key),
            "storage": "Windows DPAPI (CurrentUser secrets store)",
        }


receptionist_secrets = ReceptionistSecretStore()


def reception_secrets_lookup(provider: str = "gemini_live") -> str | None:
    """Resolve stored DPAPI API key for the requested realtime voice provider."""
    return receptionist_secrets.get_api_key(provider)
