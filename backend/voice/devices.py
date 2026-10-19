"""Audio device enumeration and hardware capability manager."""

import subprocess
from typing import Any

from backend.core.logging import get_logger

logger = get_logger("voice.devices")


class AudioDeviceManager:
    """Enumerates and manages host audio input and output endpoints."""

    def __init__(self) -> None:
        pass

    def list_devices(self) -> dict[str, Any]:
        """List all available system audio inputs and outputs."""
        inputs: list[dict[str, Any]] = []
        outputs: list[dict[str, Any]] = []
        default_in: str | None = None
        default_out: str | None = None

        # 1. Attempt enumeration via sounddevice (PortAudio)
        try:
            import sounddevice as sd  # type: ignore[import-untyped]

            devices = sd.query_devices()
            default_idxs = sd.default.device  # (input_idx, output_idx)

            for idx, dev in enumerate(devices):
                dev_name = str(dev.get("name", f"Device {idx}"))
                max_in = int(dev.get("max_input_channels", 0))
                max_out = int(dev.get("max_output_channels", 0))
                sr = float(dev.get("default_samplerate", 44100))

                if max_in > 0:
                    is_def = default_idxs[0] == idx
                    if is_def:
                        default_in = dev_name
                    inputs.append(
                        {
                            "id": str(idx),
                            "name": dev_name,
                            "type": "input",
                            "channels": max_in,
                            "sample_rate": sr,
                            "is_default": is_def,
                        }
                    )

                if max_out > 0:
                    is_def = default_idxs[1] == idx
                    if is_def:
                        default_out = dev_name
                    outputs.append(
                        {
                            "id": str(idx),
                            "name": dev_name,
                            "type": "output",
                            "channels": max_out,
                            "sample_rate": sr,
                            "is_default": is_def,
                        }
                    )

            if inputs or outputs:
                return {
                    "provider": "sounddevice",
                    "inputs": inputs,
                    "outputs": outputs,
                    "default_input": default_in,
                    "default_output": default_out,
                }
        except Exception as exc:
            logger.warning("sounddevice query failed, falling back to Windows PnP: %s", exc)

        # 2. Fallback to Windows PnP via PowerShell
        return self._list_devices_windows_fallback()

    def _list_devices_windows_fallback(self) -> dict[str, Any]:
        """Fallback device enumerator using Windows PnP."""
        inputs: list[dict[str, Any]] = []
        outputs: list[dict[str, Any]] = []

        try:
            cmd = [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                (
                    "Get-PnpDevice -Class AudioEndpoint -Status OK | "
                    "Select-Object -Property FriendlyName, InstanceId | ConvertTo-Json"
                ),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            if res.returncode == 0 and res.stdout.strip():
                import json

                parsed = json.loads(res.stdout)
                if isinstance(parsed, dict):
                    parsed = [parsed]

                for item in parsed:
                    name = item.get("FriendlyName", "Unknown Audio Device")
                    dev_id = item.get("InstanceId", name)
                    lower_name = name.lower()
                    if "mic" in lower_name or "input" in lower_name or "line in" in lower_name:
                        inputs.append(
                            {
                                "id": dev_id,
                                "name": name,
                                "type": "input",
                                "channels": 1,
                                "sample_rate": 44100,
                                "is_default": len(inputs) == 0,
                            }
                        )
                    else:
                        outputs.append(
                            {
                                "id": dev_id,
                                "name": name,
                                "type": "output",
                                "channels": 2,
                                "sample_rate": 44100,
                                "is_default": len(outputs) == 0,
                            }
                        )
        except Exception as e:
            logger.error("Windows PnP audio device query failed: %s", e)

        # Always return valid structure
        if not inputs:
            inputs.append(
                {
                    "id": "default-mic",
                    "name": "Default System Microphone",
                    "type": "input",
                    "channels": 1,
                    "sample_rate": 16000,
                    "is_default": True,
                }
            )
        if not outputs:
            outputs.append(
                {
                    "id": "default-speaker",
                    "name": "Default System Speakers",
                    "type": "output",
                    "channels": 2,
                    "sample_rate": 44100,
                    "is_default": True,
                }
            )

        return {
            "provider": "windows_pnp",
            "inputs": inputs,
            "outputs": outputs,
            "default_input": inputs[0]["name"] if inputs else None,
            "default_output": outputs[0]["name"] if outputs else None,
        }


audio_device_manager = AudioDeviceManager()
