"""Multi-channel notification dispatcher for HUD, native Windows toast, and voice.

Ensures fault-isolated delivery across channels and records delivery status.
"""

import asyncio
import json
import os
import subprocess
from datetime import UTC, datetime
from typing import Any

from backend.core.logging import get_logger

logger = get_logger("notifications.dispatcher")


class NotificationDispatcher:
    """Dispatches notifications to HUD WebSocket, Windows native toast, and voice."""

    def __init__(self) -> None:
        self.toast_enabled: bool = True
        self.voice_enabled: bool = True

    async def deliver_hud(
        self,
        title: str,
        message: str,
        level: str = "info",
        extra_data: dict[str, Any] | None = None,
    ) -> bool:
        """Broadcast notification to active HUD frontend via WebSocket."""
        try:
            from backend.api.websocket import ws_manager

            notif_payload = {
                "type": "notification",
                "notification": {
                    "id": f"notif-{datetime.now(UTC).timestamp()}",
                    "title": title,
                    "message": message,
                    "level": level,
                    "timestamp": datetime.now(UTC).isoformat(),
                    "extra": extra_data or {},
                },
            }
            await ws_manager.broadcast(notif_payload)
            return True
        except Exception as e:
            logger.debug("HUD notification broadcast failed: %s", e)
            return False

    def deliver_windows_toast(self, title: str, message: str, *, force_send: bool = False) -> bool:
        """Deliver native Windows OS toast notification via PowerShell WinRT.

        Security Hardening: Never interpolates title or message into PowerShell command strings.
        Payload is serialized to JSON and delivered via standard input (stdin), parsed by ConvertFrom-Json.
        """
        if not self.toast_enabled or (os.environ.get("JARVIS_TEST_MODE") == "1" and not force_send):
            return True

        payload = json.dumps({"title": title, "message": message})
        ps_script = (
            "$json = [Console]::In.ReadToEnd(); "
            "if (-not $json) { exit 0 }; "
            "$data = $json | ConvertFrom-Json; "
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
            "ContentType = WindowsRuntime] > $null; "
            "$template = [Windows.UI.Notifications.ToastNotificationManager]"
            "::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
            "$textNodes = $template.GetElementsByTagName('text'); "
            "$textNodes.Item(0).AppendChild($template.CreateTextNode($data.title)) > $null; "
            "$textNodes.Item(1).AppendChild($template.CreateTextNode($data.message)) > $null; "
            "$notifier = [Windows.UI.Notifications.ToastNotificationManager]"
            "::CreateToastNotifier('JARVIS.Assistant'); "
            "$toast = [Windows.UI.Notifications.ToastNotification]::new($template); "
            "$notifier.Show($toast)"
        )
        try:
            proc = subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                shell=False,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
            )
            proc.communicate(input=payload, timeout=5)
            return True
        except Exception as e:
            logger.debug("Windows native toast notification failed: %s", e)
            return False

    async def deliver_voice(self, message: str) -> bool:
        """Deliver spoken notification via local Windows TTS if voice channel is active."""
        if not self.voice_enabled or os.environ.get("JARVIS_TEST_MODE") == "1":
            return True

        try:
            from backend.api.websocket import ws_manager
            from backend.voice.tts import tts_manager

            if tts_manager.is_muted:
                return False

            session_id = tts_manager.new_session()
            wav_bytes, _ = await tts_manager.synthesize_sentence(message, session_id=session_id)
            if wav_bytes and ws_manager.active_connections:
                import base64

                b64_audio = base64.b64encode(wav_bytes).decode("ascii")
                await ws_manager.broadcast(
                    {
                        "type": "tts_audio_chunk",
                        "audio_base64": b64_audio,
                        "session_id": session_id,
                        "sentence_idx": 0,
                        "is_final": True,
                    }
                )
            return True
        except Exception as e:
            logger.debug("Voice notification delivery failed: %s", e)
            return False

    async def dispatch(
        self,
        title: str,
        message: str,
        channels: list[str] | None = None,
        level: str = "info",
        extra_data: dict[str, Any] | None = None,
    ) -> dict[str, bool]:
        """Dispatch notification across specified channels, capturing per-channel results."""
        target_channels = channels or ["hud", "toast"]
        results: dict[str, bool] = {}

        for ch in target_channels:
            ch_clean = ch.lower().strip()
            try:
                if ch_clean == "hud":
                    results["hud"] = await self.deliver_hud(
                        title, message, level=level, extra_data=extra_data
                    )
                elif ch_clean == "toast":
                    # Run toast delivery in thread to avoid blocking loop
                    results["toast"] = await asyncio.to_thread(
                        self.deliver_windows_toast, title, message
                    )
                elif ch_clean == "voice":
                    results["voice"] = await self.deliver_voice(message)
                else:
                    logger.warning("Unknown notification channel requested: '%s'", ch)
                    results[ch_clean] = False
            except Exception as e:
                logger.warning("Notification delivery failed on channel '%s': %s", ch_clean, e)
                results[ch_clean] = False

        return results


notification_dispatcher = NotificationDispatcher()
