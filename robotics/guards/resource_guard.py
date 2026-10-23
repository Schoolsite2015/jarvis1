"""Hardware-aware resource guard rails for local humanoid robotics training."""

from __future__ import annotations

import ctypes
import logging
import os
import shutil
import sys
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger("robotics.guards.resource_guard")

BELOW_NORMAL_PRIORITY_CLASS = 0x00004000


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("sullAvailExtendedVirtual", ctypes.c_uint64),
    ]


def get_system_free_ram_gb() -> float:
    """Retrieve available physical memory in GB without external dependencies."""
    if sys.platform == "win32":
        stat = _MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return float(stat.ullAvailPhys / (1024**3))
    # Fallback via psutil if available
    try:
        import psutil

        return float(psutil.virtual_memory().available / (1024**3))
    except (ImportError, AttributeError, OSError):
        return 4.0  # Conservative fallback


@dataclass
class ResourceLimits:
    """Configurable safety thresholds for CPU, RAM, and disk."""

    min_reserved_cores: int = 2
    min_free_ram_gb: float = 1.5
    max_data_dir_gb: float = 5.0
    min_free_disk_gb: float = 10.0
    data_dir: Path = Path(r"C:\Users\pc\JARVIS\robotics\data")


class ResourceGuard:
    """Enforces host resource constraints, worker priorities, and storage quotas."""

    def __init__(self, limits: ResourceLimits | None = None) -> None:
        self.limits = limits or ResourceLimits()
        self.limits.data_dir.mkdir(parents=True, exist_ok=True)
        self.verify_storage_location()

    def verify_storage_location(self) -> None:
        """Enforce permanent rule: no runtime data inside cloud-synced folders (OneDrive)."""
        resolved_str = str(self.limits.data_dir.resolve()).lower()
        if "onedrive" in resolved_str:
            raise PermissionError(
                f"Security violation: Robotics runtime data directory '{self.limits.data_dir}' "
                "is located inside a cloud-synced OneDrive directory. "
                "Runtime data must reside in a local non-synced path (e.g. C:\\Users\\pc\\JARVIS\\robotics\\data)."
            )

    def get_max_allowed_workers(self) -> int:
        """Calculate maximum CPU workers reserving min_reserved_cores for OS and HUD."""
        logical_cores = os.cpu_count() or 4
        return max(1, logical_cores - self.limits.min_reserved_cores)

    def validate_ram_budget(
        self,
        requested_workers: int,
        est_ram_per_worker_mb: float = 120.0,
        mock_free_ram_gb: float | None = None,
    ) -> tuple[bool, int, str]:
        """Verify whether free RAM safely permits requested workers; auto-reduces if tight."""
        free_ram_gb = mock_free_ram_gb if mock_free_ram_gb is not None else get_system_free_ram_gb()

        if free_ram_gb < self.limits.min_free_ram_gb:
            return (
                False,
                0,
                (
                    f"Refusal: Available RAM ({free_ram_gb:.2f} GB) is below the minimum safety threshold "
                    f"({self.limits.min_free_ram_gb:.2f} GB)."
                ),
            )

        # Usable memory after reserving min_free_ram_gb
        usable_ram_mb = (free_ram_gb - self.limits.min_free_ram_gb) * 1024.0
        max_ram_workers = max(1, int(usable_ram_mb // est_ram_per_worker_mb))
        core_cap = self.get_max_allowed_workers()
        safe_workers = min(requested_workers, max_ram_workers, core_cap)

        if safe_workers < requested_workers:
            reason = (
                f"Requested {requested_workers} workers auto-reduced to {safe_workers} "
                f"(RAM allows {max_ram_workers}, CPU cores allow {core_cap}, available RAM {free_ram_gb:.2f} GB)."
            )
            return True, safe_workers, reason

        return (
            True,
            safe_workers,
            f"Approved: {safe_workers} workers fit within {free_ram_gb:.2f} GB available RAM.",
        )

    @staticmethod
    def set_worker_priority() -> bool:
        """Demote calling worker process to BELOW_NORMAL priority to keep desktop responsive."""
        if sys.platform == "win32":
            try:
                kernel32 = ctypes.windll.kernel32
                kernel32.GetCurrentProcess.restype = wintypes.HANDLE
                kernel32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
                kernel32.SetPriorityClass.restype = wintypes.BOOL

                handle = kernel32.GetCurrentProcess()
                res = kernel32.SetPriorityClass(handle, BELOW_NORMAL_PRIORITY_CLASS)
                return bool(res)
            except (OSError, AttributeError) as exc:
                logger.warning("Failed setting worker priority via win32: %s", exc)
                return False
        else:
            try:
                os.nice(10)
                return True
            except (OSError, AttributeError):
                return False

    def check_disk_space(self) -> tuple[bool, float, str]:
        """Check available disk space on the drive hosting the data directory."""
        anchor = self.limits.data_dir.anchor or str(self.limits.data_dir)
        usage = shutil.disk_usage(anchor)
        free_gb = usage.free / (1024**3)
        if free_gb < self.limits.min_free_disk_gb:
            return (
                False,
                free_gb,
                (
                    f"Low disk warning: Only {free_gb:.2f} GB free on {anchor} "
                    f"(safety threshold is {self.limits.min_free_disk_gb:.2f} GB)."
                ),
            )
        return True, free_gb, f"Disk space healthy: {free_gb:.2f} GB free."

    def enforce_data_retention(self, max_checkpoints_to_keep: int = 5) -> dict[str, Any]:
        """Enforce data directory size cap and prune oldest non-critical checkpoints."""
        if not self.limits.data_dir.exists():
            return {"total_size_mb": 0.0, "deleted_count": 0, "status": "empty"}

        # Calculate directory size
        files: list[Path] = [p for p in self.limits.data_dir.rglob("*") if p.is_file()]
        total_size_bytes = sum(p.stat().st_size for p in files)
        total_size_gb = total_size_bytes / (1024**3)

        deleted_count = 0
        deleted_bytes = 0

        if total_size_gb > self.limits.max_data_dir_gb or len(files) > (max_checkpoints_to_keep * 2):
            # Sort candidate files by mtime ascending (oldest first)
            # Never delete files marked with 'best' or 'pinned'
            candidates = [
                f
                for f in files
                if "best" not in f.name.lower() and "pinned" not in f.name.lower()
            ]
            candidates.sort(key=lambda x: x.stat().st_mtime)

            for cand in candidates:
                if total_size_gb <= (self.limits.max_data_dir_gb * 0.8):
                    break
                try:
                    sz = cand.stat().st_size
                    cand.unlink()
                    deleted_count += 1
                    deleted_bytes += sz
                    total_size_bytes -= sz
                    total_size_gb = total_size_bytes / (1024**3)
                except (OSError, PermissionError) as exc:
                    logger.warning("Could not delete candidate file '%s': %s", cand, exc)

        return {
            "total_size_mb": round(total_size_bytes / (1024**2), 2),
            "deleted_count": deleted_count,
            "deleted_mb": round(deleted_bytes / (1024**2), 2),
            "cap_gb": self.limits.max_data_dir_gb,
        }
