"""Global Kill Switch manager for immediate halting of active automations and tools."""

from backend.core.config import get_settings


class KillSwitchManager:
    """Manages immediate UI/hotkey kill switch state across subsystems."""

    @property
    def is_halted(self) -> bool:
        """Return True if the emergency kill switch is currently engaged."""
        return bool(get_settings().security.kill_switch_active)

    def halt(self, reason: str = "") -> None:
        """Engage the global kill switch immediately."""
        get_settings().security.kill_switch_active = True
        from backend.vault.service import vault

        vault.revoke()

    def reset(self) -> None:
        """Disengage the kill switch and restore normal operations."""
        get_settings().security.kill_switch_active = False


kill_switch = KillSwitchManager()
kill_switch_manager = kill_switch
