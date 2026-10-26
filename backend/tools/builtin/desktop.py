"""Explicit, reversible Windows sign-in startup configuration."""

import json
import os
import time
from pathlib import Path
from typing import Any

from backend.core.config import get_settings
from backend.security.permissions import PermissionTier
from backend.tools.base import BaseTool

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def launcher_path() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "JARVIS/application/JARVIS.exe"


def startup_value() -> str | None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, "JARVIS")
            return str(value)
    except FileNotFoundError:
        return None


class DesktopSettingsTool(BaseTool):
    name = "get_desktop_settings"
    description = "Read JARVIS launch-at-sign-in state and native launcher availability."
    tier = PermissionTier.T0
    parameters_schema = {"type": "object", "properties": {}, "required": []}

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        executable = launcher_path()
        expected = f'"{executable}"'
        value = startup_value()
        return {"launcher_available": executable.is_file(), "launch_at_sign_in": value == expected,
                "conflicting_entry": value is not None and value != expected,
                "registry_target": "HKCU\\" + RUN_KEY + "\\JARVIS"}


class ConfigureStartupTool(BaseTool):
    name = "configure_desktop_startup"
    description = "Enable or disable JARVIS at Windows sign-in. Always requires T4 confirmation."
    tier = PermissionTier.T4
    parameters_schema = {"type": "object", "properties": {"enabled": {"type": "boolean"}}, "required": ["enabled"]}

    async def dry_run(self, **kwargs: Any) -> dict[str, Any]:
        enabled = kwargs.get("enabled")
        if type(enabled) is not bool:
            raise ValueError("enabled must be a boolean")
        return {"description": "Enable JARVIS at Windows sign-in" if enabled else "Disable JARVIS at Windows sign-in",
                "target": "HKCU\\" + RUN_KEY + "\\JARVIS", "previous_value": startup_value(),
                "new_value": f'"{launcher_path()}"' if enabled else None,
                "consequences": "Changes only this user's JARVIS Run entry. No service or elevation. Snapshot saved before modification."}

    async def execute(self, enabled: bool = False, **kwargs: Any) -> dict[str, Any]:
        import winreg

        if type(enabled) is not bool:
            raise ValueError("enabled must be a boolean")
        executable = launcher_path()
        expected = f'"{executable}"'
        previous = startup_value()
        if previous is not None and previous != expected:
            raise ValueError("A different JARVIS startup entry already exists; it has been preserved")
        if enabled and not executable.is_file():
            raise FileNotFoundError("Package the JARVIS desktop launcher before enabling sign-in startup")
        snapshots = get_settings().paths.data_dir / "snapshots/startup"
        snapshots.mkdir(parents=True, exist_ok=True)
        snapshot = snapshots / f"{time.time_ns()}.json"
        snapshot.write_text(json.dumps({"target": RUN_KEY, "value_name": "JARVIS", "previous_value": previous}), encoding="utf-8")
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, "JARVIS", 0, winreg.REG_SZ, expected)
            elif previous is not None:
                winreg.DeleteValue(key, "JARVIS")
        if startup_value() != (expected if enabled else None):
            raise RuntimeError("Startup change could not be verified; use the saved snapshot to recover")
        return {"launch_at_sign_in": enabled, "verified": True, "snapshot": str(snapshot)}
