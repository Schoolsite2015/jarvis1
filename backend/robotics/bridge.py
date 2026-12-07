"""Asynchronous bridge connecting JARVIS Core to the isolated Robotics runtime.

Features:
- Persistent worker subprocess running robotics.runner.
- Correlated request-ID protocol over JSONL.
- Concurrent client requests with individual futures and zero cross-talk.
- Asynchronous stdout reading loop dispatched thread-safely without blocking the event loop.
- Non-blocking stderr background draining with bounded circular buffer.
- Per-request timeouts and client cancellation resilience (no desynchronization).
- Process crash detection, clean pending future termination, and auto-restart on demand.
- Bounded backpressure queue.
"""

from __future__ import annotations

import asyncio
import collections
import json
import logging
import os
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Any

from backend.robotics.models import (
    RoboticsStatusResponse,
    RobotModelSummary,
    SimulationStateResponse,
)

logger = logging.getLogger("backend.robotics.bridge")


class RoboticsBridge:
    """Manages robust communication with the isolated MuJoCo robotics worker process."""

    def __init__(self) -> None:
        self.robotics_python = Path(r"C:\Users\pc\JARVIS\robotics\.venv\Scripts\python.exe")
        self.robotics_root = Path(r"C:\Users\pc\JARVIS\robotics")
        self.repo_root = Path(__file__).resolve().parent.parent.parent
        self._proc: subprocess.Popen[str] | None = None
        self._write_lock: asyncio.Lock | None = None
        self._write_lock_loop: asyncio.AbstractEventLoop | None = None
        self._pending_futures: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._stderr_buffer: collections.deque[str] = collections.deque(maxlen=200)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._max_pending = 100

    @property
    def is_configured(self) -> bool:
        """Check if the robotics Python virtual environment exists on disk."""
        return self.robotics_python.is_file()

    def _ensure_worker(self) -> subprocess.Popen[str]:
        """Ensure the background worker process is running and its reader threads active."""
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
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            cwd=str(self.repo_root),
            env=env,
        )
        self._proc = proc

        # Start background reader threads
        t_out = threading.Thread(target=self._stdout_reader_loop, args=(proc,), daemon=True)
        t_err = threading.Thread(target=self._stderr_drainer_loop, args=(proc,), daemon=True)
        t_out.start()
        t_err.start()

        return proc

    def _stdout_reader_loop(self, proc: subprocess.Popen[str]) -> None:
        """Read worker stdout lines continually and dispatch them by request ID without C-buffer read-ahead."""
        try:
            assert proc.stdout is not None
            while True:
                raw_line = proc.stdout.readline()
                if not raw_line:
                    break
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    msg: dict[str, Any] = json.loads(line)
                except Exception as parse_err:
                    logger.warning("Worker stdout json parse error: %s (raw: %s)", parse_err, line[:100])
                    continue

                req_id = msg.get("id")
                if req_id:
                    fut = self._pending_futures.get(req_id)
                    if fut and not fut.done():
                        fut_loop = fut.get_loop()
                        if not fut_loop.is_closed():
                            fut_loop.call_soon_threadsafe(self._resolve_pending, req_id, msg)
        except Exception as exc:
            logger.debug("Robotics stdout reader stopped: %s", exc)
        finally:
            if self._proc is proc:
                logger.warning("Robotics worker stdout closed; marking worker terminated")
                if self._loop and not self._loop.is_closed():
                    self._loop.call_soon_threadsafe(self._on_worker_exit)

    def _stderr_drainer_loop(self, proc: subprocess.Popen[str]) -> None:
        """Continually drain worker stderr into bounded deque to prevent pipe stalls."""
        try:
            assert proc.stderr is not None
            while True:
                err_line = proc.stderr.readline()
                if not err_line:
                    break
                stripped = err_line.strip()
                if stripped:
                    self._stderr_buffer.append(stripped)
                    logger.debug("[RoboticsWorker STDERR] %s", stripped)
        except Exception:
            pass

    def _resolve_pending(self, req_id: str, msg: dict[str, Any]) -> None:
        """Resolve pending future with response payload."""
        fut = self._pending_futures.pop(req_id, None)
        if fut and not fut.done():
            if msg.get("status") == "error":
                fut.set_exception(RuntimeError(msg.get("message", "Robotics worker error")))
            else:
                fut.set_result(msg)

    def _on_worker_exit(self) -> None:
        """Fail all currently outstanding futures on unexpected process death."""
        exc = RuntimeError("Robotics worker terminated unexpectedly.")
        for fut in list(self._pending_futures.values()):
            if not fut.done():
                fut.set_exception(exc)
        self._pending_futures.clear()
        self._proc = None

    async def _send_command(self, payload: dict[str, Any], timeout: float = 10.0) -> dict[str, Any]:
        """Send a JSON command correlated with a unique request ID and await its response."""
        loop = asyncio.get_running_loop()
        self._loop = loop

        if len(self._pending_futures) >= self._max_pending:
            raise RuntimeError(
                f"Robotics worker bridge queue full ({len(self._pending_futures)} pending). Backpressure limit reached."
            )

        proc = self._ensure_worker()

        req_id = f"req-{uuid.uuid4().hex[:12]}"
        payload_with_id = dict(payload)
        payload_with_id["id"] = req_id

        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending_futures[req_id] = fut

        line_out = json.dumps(payload_with_id) + "\n"

        if self._write_lock is None or self._write_lock_loop is not loop:
            self._write_lock = asyncio.Lock()
            self._write_lock_loop = loop

        async with self._write_lock:
            try:
                assert proc.stdin is not None
                proc.stdin.write(line_out)
                proc.stdin.flush()
            except Exception as write_err:
                self._pending_futures.pop(req_id, None)
                self._on_worker_exit()
                raise RuntimeError(f"Failed writing to robotics worker: {write_err}") from write_err

        try:
            return await asyncio.wait_for(fut, timeout=timeout)
        except TimeoutError:
            self._pending_futures.pop(req_id, None)
            raise TimeoutError(
                f"Robotics command '{payload.get('cmd')}' timed out after {timeout:.1f}s."
            ) from None
        except asyncio.CancelledError:
            self._pending_futures.pop(req_id, None)
            raise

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
            res = await self._send_command({"cmd": "status"}, timeout=15.0)
            return RoboticsStatusResponse(
                is_available=True,
                python_path=str(self.robotics_python),
                robotics_root=str(self.robotics_root),
                mujoco_version=res.get("mujoco_version"),
                gymnasium_version=res.get("gymnasium_version"),
                sb3_version=res.get("sb3_version"),
                torch_version=res.get("torch_version"),
                current_model=res.get("current_model", "unitree_g1"),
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
        res = await self._send_command({"cmd": "list_models"}, timeout=15.0)
        return [RobotModelSummary(**m) for m in res.get("models", [])]

    async def inspect_model(self, model_name: str = "unitree_g1") -> dict[str, Any]:
        """Retrieve full kinematic, limit, and sensor inspection for a model."""
        res = await self._send_command({"cmd": "inspect", "name": model_name}, timeout=10.0)
        report: dict[str, Any] = res.get("report", {})
        return report

    async def reset_simulation(
        self, model_name: str = "unitree_g1", seed: int | None = None
    ) -> SimulationStateResponse:
        """Reset simulation state with specified model and seed."""
        res = await self._send_command({"cmd": "reset", "model_name": model_name, "seed": seed}, timeout=15.0)
        state = res.get("state", {})
        return SimulationStateResponse(**state)

    async def step_simulation(
        self, action: list[float] | None = None, steps: int = 1
    ) -> SimulationStateResponse:
        """Advance physics simulation by N steps."""
        res = await self._send_command({"cmd": "step", "action": action, "steps": steps}, timeout=15.0)
        state = res.get("state", {})
        return SimulationStateResponse(**state)

    async def apply_perturbation(
        self, force_vector: list[float], duration_steps: int = 10, body_id: int | str | None = None
    ) -> dict[str, Any]:
        """Apply a physical force/torque perturbation impulse to the robot body."""
        return await self._send_command(
            {
                "cmd": "perturb",
                "force_vector": force_vector,
                "duration_steps": duration_steps,
                "body_id": body_id,
            },
            timeout=10.0,
        )

    async def get_state(self) -> SimulationStateResponse:
        """Get latest physical simulation telemetry."""
        res = await self._send_command({"cmd": "state"}, timeout=15.0)
        state = res.get("state", {})
        return SimulationStateResponse(**state)

    async def render_frame(self, camera: str | None = None) -> str:
        """Capture offscreen frame and return base64 data URL."""
        res = await self._send_command({"cmd": "render_frame", "camera": camera}, timeout=10.0)
        data_url: str = res.get("frame_base64", "")
        return data_url

    async def launch_viewer(self) -> bool:
        """Launch interactive 3D desktop viewer window."""
        res = await self._send_command({"cmd": "launch_viewer"}, timeout=5.0)
        return bool(res.get("launched", False))

    async def close_viewer(self) -> bool:
        """Close interactive desktop viewer window."""
        res = await self._send_command({"cmd": "close_viewer"}, timeout=5.0)
        return not bool(res.get("is_running", True))

    def shutdown(self) -> None:
        """Terminate the background worker process cleanly."""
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
        self._pending_futures.clear()


robotics_bridge = RoboticsBridge()
