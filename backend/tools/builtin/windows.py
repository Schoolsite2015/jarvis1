import asyncio
import ctypes
import subprocess
import webbrowser
from typing import Any

from backend.security.permissions import PermissionTier
from backend.tools.allowlist import allowlist_manager
from backend.tools.base import BaseTool


class OpenApplicationTool(BaseTool):
    """Launches an approved, allowlisted local desktop application."""

    name = "open_application"
    description = (
        "Launch an allowlisted local desktop application (e.g. 'notepad', 'calculator', 'paint')."
    )
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "app_name": {
                "type": "string",
                "description": "Name of allowlisted app (e.g. 'notepad', 'calculator', 'paint').",
            }
        },
        "required": ["app_name"],
    }

    async def execute(self, app_name: str = "", **kwargs: Any) -> dict[str, Any]:
        # Validate against strict allowlist (rejects arbitrary binaries)
        canonical_exe = allowlist_manager.validate_executable(app_name)

        # Execute ONLY as an explicit argument list, NEVER through a shell string (Rule 2.2)
        proc = subprocess.Popen(
            [canonical_exe],
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )

        return {
            "app_name": app_name,
            "executable": canonical_exe,
            "pid": proc.pid,
            "status": "launched",
        }


class OpenFolderTool(BaseTool):
    """Opens an authorized local folder in Windows File Explorer."""

    name = "open_folder"
    description = (
        "Open allowlisted folder (e.g. 'Desktop', 'Documents', 'Downloads') in Explorer."
    )
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "folder_path": {
                "type": "string",
                "description": "Path to the directory to open.",
            }
        },
        "required": ["folder_path"],
    }

    async def execute(self, folder_path: str = "", **kwargs: Any) -> dict[str, Any]:
        # Strict canonical path validation: rejects traversal, junctions, and UNC paths
        canonical_dir = allowlist_manager.validate_folder_path(folder_path)

        subprocess.Popen(
            ["explorer.exe", str(canonical_dir)],
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        return {
            "folder_path": str(canonical_dir),
            "status": "opened",
        }


class OpenUrlTool(BaseTool):
    """Opens a validated http/https web page in the default web browser."""

    name = "open_url"
    description = "Open an authorized http or https web address in the user's default browser."
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "The http or https web address to open.",
            }
        },
        "required": ["url"],
    }

    async def execute(self, url: str = "", **kwargs: Any) -> dict[str, Any]:
        validated_url = allowlist_manager.validate_url(url)
        # Open URL in default browser
        opened = await asyncio.to_thread(webbrowser.open, validated_url)
        return {
            "url": validated_url,
            "opened": opened,
            "status": "dispatched",
        }


class SystemVolumeTool(BaseTool):
    """Inspects or adjusts system master audio volume (0-100) and mute status."""

    name = "system_volume"
    description = "Get or set the system master volume level (0 to 100) or toggle mute."
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["get", "set", "mute", "unmute"],
                "description": "Action to perform: 'get', 'set', 'mute', or 'unmute'.",
                "default": "get",
            },
            "level": {
                "type": "integer",
                "description": "Volume percentage from 0 to 100 (required when action is 'set').",
                "minimum": 0,
                "maximum": 100,
            },
        },
        "required": ["action"],
    }

    async def execute(
        self, action: str = "get", level: int | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self._sync_volume, action, level)

    def _sync_volume(self, action: str, level: int | None) -> dict[str, Any]:
        try:
            from pycaw.pycaw import AudioUtilities  # type: ignore[import-untyped]

            speakers = AudioUtilities.GetSpeakers()
            volume_endpoint = speakers.EndpointVolume

            if action == "get":
                current_level = int(round(volume_endpoint.GetMasterVolumeLevelScalar() * 100))
                is_muted = bool(volume_endpoint.GetMute())
                return {
                    "level": current_level,
                    "is_muted": is_muted,
                    "status": "success",
                }

            if action == "set":
                if level is None:
                    level = 50
                target_scalar = max(0.0, min(1.0, level / 100.0))
                volume_endpoint.SetMasterVolumeLevelScalar(target_scalar, None)
                return {
                    "level": level,
                    "is_muted": bool(volume_endpoint.GetMute()),
                    "status": "volume_adjusted",
                }

            if action == "mute":
                volume_endpoint.SetMute(1, None)
                return {"is_muted": True, "status": "muted"}

            if action == "unmute":
                volume_endpoint.SetMute(0, None)
                return {"is_muted": False, "status": "unmuted"}

        except Exception as exc:
            return {"status": "error", "message": f"Volume control fallback: {exc}"}

        return {"status": "unrecognized_action"}


class ClipboardTool(BaseTool):
    """Safely reads or writes text from/to the Windows clipboard."""

    name = "clipboard"
    description = (
        "Read or write plain text from the Windows system clipboard with full audit logging."
    )
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["read", "write"],
                "description": "Clipboard action: 'read' or 'write'.",
            },
            "text": {
                "type": "string",
                "description": "Content to write to clipboard (required when action is 'write').",
            },
        },
        "required": ["action"],
    }

    async def execute(
        self, action: str = "read", text: str | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self._sync_clipboard, action, text)

    def _sync_clipboard(self, action: str, text: str | None) -> dict[str, Any]:
        if action == "read":
            res = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command", "Get-Clipboard"],
                capture_output=True,
                text=True,
                timeout=5.0,
                shell=False,
            )
            content = res.stdout.strip()
            # Limit clipboard read size to prevent buffer explosion
            truncated = content[:2000] if len(content) > 2000 else content
            return {
                "action": "read",
                "length": len(content),
                "content": truncated,
                "was_truncated": len(content) > 2000,
            }

        if action == "write":
            if text is None:
                text = ""
            # Set clipboard safely via PowerShell Set-Clipboard
            p = subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-Command", "Set-Clipboard -Value $input"],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                shell=False,
                text=True,
            )
            p.communicate(input=text, timeout=5.0)
            return {
                "action": "write",
                "characters_written": len(text),
                "status": "success",
            }

        return {"status": "invalid_action"}


class ShowNotificationTool(BaseTool):
    """Displays a safe native Windows toast notification."""

    name = "show_notification"
    description = "Display a native Windows notification toast on the user's desktop."
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Notification title.",
            },
            "message": {
                "type": "string",
                "description": "Body message for the notification toast.",
            },
        },
        "required": ["title", "message"],
    }

    async def execute(
        self, title: str = "", message: str = "", **kwargs: Any
    ) -> dict[str, Any]:
        ps_script = (
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
            "ContentType = WindowsRuntime] > $null; "
            "$template = [Windows.UI.Notifications.ToastNotificationManager]"
            "::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
            "$textNodes = $template.GetElementsByTagName('text'); "
            "$textNodes.Item(0).AppendChild($template.CreateTextNode($args[0])) > $null; "
            "$textNodes.Item(1).AppendChild($template.CreateTextNode($args[1])) > $null; "
            "$notifier = [Windows.UI.Notifications.ToastNotificationManager]"
            "::CreateToastNotifier('JARVIS.Assistant'); "
            "$toast = [Windows.UI.Notifications.ToastNotification]::new($template); "
            "$notifier.Show($toast)"
        )

        try:
            subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-Command", ps_script, title, message],
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return {"title": title, "status": "dispatched"}
        except Exception as exc:
            return {"title": title, "status": "failed", "error": str(exc)}


class LockScreenTool(BaseTool):
    """Locks the Windows workstation upon explicit user request."""

    name = "system_lock"
    description = (
        "Lock the Windows workstation immediately (only on explicit user instruction)."
    )
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "confirmation": {
                "type": "boolean",
                "description": "Explicit confirmation to lock screen.",
                "default": True,
            }
        },
        "required": [],
    }

    async def execute(self, confirmation: bool = True, **kwargs: Any) -> dict[str, Any]:
        if not confirmation:
            return {"status": "aborted", "reason": "Confirmation was false"}

        locked = bool(ctypes.windll.user32.LockWorkStation())
        return {
            "status": "workstation_locked" if locked else "failed",
            "locked": locked,
        }
