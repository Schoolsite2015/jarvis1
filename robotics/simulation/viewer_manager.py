"""Interactive native 3D desktop simulation viewer manager."""

from __future__ import annotations

import logging
import threading
from typing import Any

import mujoco
import mujoco.viewer

logger = logging.getLogger("robotics.simulation.viewer_manager")


class ViewerManager:
    """Manages an interactive desktop 3D MuJoCo viewer session."""

    def __init__(self) -> None:
        self._viewer: Any | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._is_paused = False
        self._stop_event = threading.Event()
        self._last_sync_time = 0.0

    @property
    def is_running(self) -> bool:
        """Check if the native viewer window is active and rendering."""
        with self._lock:
            if self._viewer is None:
                return False
            try:
                return bool(self._viewer.is_running())
            except (RuntimeError, ValueError) as exc:
                logger.debug("Failed querying viewer is_running status: %s", exc)
                return False

    @property
    def is_paused(self) -> bool:
        """Check if simulation stepping is paused by viewer controls."""
        return self._is_paused

    def set_paused(self, paused: bool) -> None:
        """Explicitly pause or resume physics progression."""
        self._is_paused = paused

    def toggle_pause(self) -> bool:
        """Toggle paused state and return new state."""
        self._is_paused = not self._is_paused
        return self._is_paused

    def launch(self, model: mujoco.MjModel, data: mujoco.MjData) -> bool:
        """Launch passive viewer window for the given model and data."""
        with self._lock:
            if self.is_running:
                return True

            try:
                self._viewer = mujoco.viewer.launch_passive(model, data)
                self._stop_event.clear()
                return True
            except (RuntimeError, ValueError, OSError) as exc:
                logger.warning("Could not launch passive MuJoCo viewer window: %s", exc)
                self._viewer = None
                return False

    def sync(self) -> None:
        """Synchronize the viewer with current physics state."""
        with self._lock:
            if self._viewer is not None:
                try:
                    if self._viewer.is_running():
                        self._viewer.sync()
                except (RuntimeError, ValueError) as exc:
                    logger.debug("MuJoCo viewer sync dropped: %s", exc)

    def close(self) -> None:
        """Close the active viewer window cleanly."""
        with self._lock:
            if self._viewer is not None:
                try:
                    self._viewer.close()
                except (RuntimeError, ValueError, OSError) as exc:
                    logger.debug("MuJoCo viewer close error: %s", exc)
                finally:
                    self._viewer = None
