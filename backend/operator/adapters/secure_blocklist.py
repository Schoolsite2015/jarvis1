"""Security blocklist and safety interceptor for Windows Desktop Operator.

Enforces strict refusal against typing into password managers, credential dialogs,
UAC prompts, banking software, or masked password fields.
"""

from typing import Any

from backend.core.logging import get_logger
from backend.security.private_mode import protected

logger = get_logger("operator.security_blocklist")

BLOCKED_WINDOW_TITLES = [
    "user account control",
    "windows security",
    "credential manager",
    "bitwarden",
    "1password",
    "keepass",
    "lastpass",
    "dashlane",
    "authenticator",
    "security prompt",
    "task manager",
    "registry editor",
]

BLOCKED_PROCESS_NAMES = [
    "keepass.exe",
    "1password.exe",
    "bitwarden.exe",
    "lastpass.exe",
    "taskmgr.exe",
    "regedit.exe",
    "cmd.exe",
    "powershell.exe",
    "conhost.exe",
]


class SecurityBlocklistError(RuntimeError):
    """Raised when an operation targets a protected or sensitive window/control."""

    pass


def is_window_blocked(window_title: str, process_name: str = "") -> bool:
    """Check if target window title or process belongs to blocked/sensitive list."""
    if protected():
        return True
    title_lower = window_title.strip().lower()
    proc_lower = process_name.strip().lower()

    for blocked in BLOCKED_WINDOW_TITLES:
        if blocked in title_lower:
            logger.warning(
                "Target window title '%s' matched security blocklist '%s'", window_title, blocked
            )
            return True

    for blocked_proc in BLOCKED_PROCESS_NAMES:
        if proc_lower == blocked_proc:
            logger.warning("Target process '%s' matched security blocklist", process_name)
            return True

    return False


def is_control_password_field(control_info: dict[str, Any]) -> bool:
    """Check if UI Automation element represents a masked password field."""
    ctrl_type = str(control_info.get("control_type", "")).lower()
    name = str(control_info.get("name", "")).lower()
    auto_id = str(control_info.get("auto_id", "")).lower()

    if "password" in ctrl_type or "password" in name or "password" in auto_id:
        return True
    return bool("pin" in name or "otp" in name or "secret" in auto_id)


def assert_safe_target(
    window_title: str, process_name: str = "", control_info: dict[str, Any] | None = None
) -> None:
    """Raise SecurityBlocklistError if target is prohibited."""
    if is_window_blocked(window_title, process_name):
        raise SecurityBlocklistError(
            f"Operation rejected: Window '{window_title}' is classified as protected/sensitive."
        )
    if control_info and is_control_password_field(control_info):
        raise SecurityBlocklistError(
            f"Operation rejected: Target control '{control_info.get('name')}' is a password or secret field."
        )
