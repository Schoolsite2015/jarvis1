"""Asynchronous bridge connecting JARVIS Core to the isolated Robotics runtime."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from backend.robotics.models import (
    RoboticsStatusResponse,
    RobotModelSummary,
    SimulationStateResponse,
)

logger = logging.getLogger("backend.robotics.bridge")


class RoboticsBridge:
    """Manages communication with the isolated MuJoCo robotics worker process."""

    def __init__(self) -> None:
        self.robotics_python = Path(r"C:\Users\pc\JARVIS\robotics\.venv\Scripts\python.exe")
        self.robotics_root = Path(r"C:\Users\pc\JARVIS\robotics")
        self.repo_root = Path(__file__).resolve().parent.parent.parent
        self._proc: subprocess.Popen[str] | None = None
        self._lock = asyncio.Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="robotics_io")

    @property
    def is_configured(self) -> bool:
        """Check if the robotics Python virtual environment exists on disk."""
        return self.robotics_python.is_file()

    def _ensure_worker(self) -> subprocess.Popen[str]:
        """Ensure the background worker process is running and responsive."""
        if self._proc is not None and self._proc.poll() is None:
            return self._proc

        if not self.is_configured:
            raise RuntimeError(
                f"Robotics virtual environment not found at {self.robotics_python}. "
                "Ensure robotics .venv is provisioned."
            )

        env = os.environ.copy()
        env["PYTHONPATH"] = str(self.repo_root)

        cmd = [
            str(self.robotics_python),
            "-u",
            "-m",
            "robotics.runner",
        ]

        logger.info("Spawning Robotics worker process: %s", cmd)
        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            cwd=str(self.repo_root),
            env=env,
        )

        # Continually drain stderr to prevent Windows OS pipe buffer deadlock
        def _drain_stderr(proc: subprocess.Popen[str]) -> None:
            if proc.stderr:
                for err_line in proc.stderr:
                    logger.info("[RoboticsWorker STDERR] %s", err_line.strip())

        threading.Thread(target=_drain_stderr, args=(self._proc,), daemon=True).start()
        return self._proc

    async def _send_command(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Send a JSON command to the worker and await JSON response shielded from client aborts."""
        cmd_name = payload.get("cmd")
        async def _do_send() -> dict[str, Any]:
            logger.debug("[Bridge] Waiting for lock: cmd=%s", cmd_name)
            async with self._lock:
                logger.debug("[Bridge] Acquired lock: cmd=%s", cmd_name)
                loop = asyncio.get_running_loop()
                proc = await loop.run_in_executor(self._executor, self._ensure_worker)

                line_out = json.dumps(payload) + "\n"

                def _write_and_read() -> str:
                    assert proc.stdin is not None
                    assert proc.stdout is not None
                    logger.debug("[Bridge] Writing to worker stdin: cmd=%s", cmd_name)
                    proc.stdin.write(line_out)
                    proc.stdin.flush()
                    logger.debug("[Bridge] Waiting for worker stdout readline: cmd=%s", cmd_name)
                    resp_line = proc.stdout.readline()
                    logger.debug("[Bridge] Read worker stdout: cmd=%s, len=%d", cmd_name, len(resp_line))
                    if not resp_line:
                        raise RuntimeError("Robotics worker terminated unexpectedly (stdout closed).")
                    return resp_line

                raw_resp = await loop.run_in_executor(self._executor, _write_and_read)
                data: dict[str, Any] = json.loads(raw_resp)

                if data.get("status") == "error":
                    raise RuntimeError(f"Robotics error: {data.get('message')}")

                logger.debug("[Bridge] Finished cmd=%s successfully", cmd_name)
                return data

        return await asyncio.shield(_do_send())

    async def get_status(self) -> RoboticsStatusResponse:
        """Query robotics runtime status and installed package versions."""
        if not self.is_configured:
            return RoboticsStatusResponse(
                is_available=False,
                python_path=str(self.robotics_python),
                robotics_root=str(self.robotics_root),
                sim_running=False,
                viewer_active=False,
            )

        try:
            res = await self._send_command({"cmd": "status"})
            return RoboticsStatusResponse(
                is_available=True,
                python_path=str(self.robotics_python),
                robotics_root=str(self.robotics_root),
                mujoco_version=res.get("mujoco_version"),
                gymnasium_version=res.get("gymnasium_version"),
                sb3_version=res.get("sb3_version"),
                torch_version=res.get("torch_version"),
                current_model=res.get("current_model", "humanoid"),
                sim_running=res.get("sim_running", False),
                viewer_active=res.get("viewer_active", False),
            )
        except Exception as exc:
            logger.error("Failed querying robotics worker status: %s", exc)
            return RoboticsStatusResponse(
                is_available=False,
                python_path=str(self.robotics_python),
                robotics_root=str(self.robotics_root),
                sim_running=False,
                viewer_active=False,
            )

    async def list_models(self) -> list[RobotModelSummary]:
        """List registered robot models and presets."""
        res = await self._send_command({"cmd": "list_models"})
        return [RobotModelSummary(**m) for m in res.get("models", [])]

    async def inspect_model(self, model_name: str = "unitree_g1") -> dict[str, Any]:
        """Retrieve full kinematic, limit, and sensor inspection for a model."""
        res = await self._send_command({"cmd": "inspect", "name": model_name})
        report: dict[str, Any] = res.get("report", {})
        return report

    async def reset_simulation(
        self, model_name: str = "unitree_g1", seed: int | None = None
    ) -> SimulationStateResponse:
        """Reset simulation state with specified model and seed."""
        res = await self._send_command({"cmd": "reset", "model_name": model_name, "seed": seed})
        state = res.get("state", {})
        return SimulationStateResponse(**state)

    async def step_simulation(
        self, action: list[float] | None = None, steps: int = 1
    ) -> SimulationStateResponse:
        """Advance physics simulation by N steps."""
        res = await self._send_command({"cmd": "step", "action": action, "steps": steps})
        state = res.get("state", {})
        return SimulationStateResponse(**state)

    async def get_state(self) -> SimulationStateResponse:
        """Get latest physical simulation telemetry."""
        res = await self._send_command({"cmd": "state"})
        state = res.get("state", {})
        return SimulationStateResponse(**state)

    async def render_frame(self, camera: str | None = None) -> str:
        """Capture offscreen frame and return base64 data URL."""
        res = await self._send_command({"cmd": "render_frame", "camera": camera})
        data_url: str = res.get("frame_base64", "")
        return data_url

    async def launch_viewer(self) -> bool:
        """Launch interactive 3D desktop viewer window."""
        res = await self._send_command({"cmd": "launch_viewer"})
        return bool(res.get("launched", False))

    async def close_viewer(self) -> bool:
        """Close interactive desktop viewer window."""
        res = await self._send_command({"cmd": "close_viewer"})
        return not bool(res.get("is_running", True))

    def shutdown(self) -> None:
        """Terminate the background worker process."""
        if self._proc is not None:
            try:
                if self._proc.stdin:
                    self._proc.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
                    self._proc.stdin.flush()
                self._proc.terminate()
            except Exception:
                pass
            finally:
                self._proc = None
        with contextlib.suppress(Exception):
            self._executor.shutdown(wait=False)
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="robotics_io")


robotics_bridge = RoboticsBridge()
