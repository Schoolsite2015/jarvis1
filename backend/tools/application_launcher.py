"""General indexed launch with bounded observation, exact identity, and window reuse."""

import asyncio
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any

import psutil

from backend.operator.native_windows import process_image_path, visible_windows
from backend.security.kill_switch import kill_switch
from backend.tools.allowlist import SecurityValidationError, allowlist_manager
from backend.tools.application_index import (
    ApplicationEntry,
    application_index,
    validated_executable,
)


def process_package_family(pid: int) -> str | None:
    if sys.platform != "win32":
        return None
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.GetPackageFamilyName.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.UINT), wintypes.LPWSTR]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        length = wintypes.UINT(0)
        if kernel.GetPackageFamilyName(handle, ctypes.byref(length), None) != 122:
            return None
        buffer = ctypes.create_unicode_buffer(length.value)
        return buffer.value if kernel.GetPackageFamilyName(handle, ctypes.byref(length), buffer) == 0 else None
    finally:
        kernel.CloseHandle(handle)


def running_app_processes(app_name: str, executable: str, package_family: str | None = None) -> list[int]:
    matches: list[int] = []
    for process in psutil.process_iter(["name", "exe"]):
        try:
            if package_family:
                if process_package_family(process.pid) == package_family:
                    matches.append(process.pid)
            elif Path(executable).is_absolute():
                image = process.info["exe"] or ""
                if not Path(image).is_absolute() and (process.info["name"] or "").casefold() == Path(executable).name.casefold():
                    image = process_image_path(process.pid) or ""
                if os.path.normcase(image) == os.path.normcase(executable):
                    matches.append(process.pid)
            elif (process.info["name"] or "").casefold() == executable.casefold():
                matches.append(process.pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
            continue
    return matches


async def wait_for_running_application(app_name: str, executable: str, package_family: str | None = None, timeout: float = 8) -> list[int]:
    deadline = time.monotonic() + timeout
    while True:
        if kill_switch.is_halted:
            raise RuntimeError("Application verification cancelled by emergency stop")
        pids = await asyncio.to_thread(running_app_processes, app_name, executable, package_family)
        if pids:
            return pids
        if time.monotonic() >= deadline:
            raise RuntimeError(f"'{app_name}' could not be verified running within {timeout:g} seconds; launch will not be repeated")
        await asyncio.sleep(0.2)


async def observe_application(entry: ApplicationEntry) -> tuple[list[int], list[int]]:
    family = entry.target.split("!", 1)[0] if entry.launch_method == "aumid" else None
    pids = await asyncio.to_thread(running_app_processes, entry.name, entry.target, family)
    return pids, await asyncio.to_thread(visible_windows, pids)


_launch_lock = asyncio.Lock()


async def launch_application(app_name: str, url: str | None = None, *, reuse: bool = True,
                             timeout: float = 10) -> dict[str, Any]:
    async with _launch_lock:
        if kill_switch.is_halted:
            raise RuntimeError("Application launch cancelled by emergency stop")
        entry = await asyncio.to_thread(application_index.resolve, app_name)
        if url:
            aliases = set(application_index.enabled_names(entry))
            if not aliases & {"chrome", "edge", "brave"}:
                raise SecurityValidationError("Only enabled browsers accept URL launch arguments")
            url = allowlist_manager.validate_url(url)
        if entry.launch_method == "executable":
            validated_executable(entry.target)
        pids, handles = await observe_application(entry)
        reused = bool(reuse and handles and not url)
        previous = set(handles)
        if not reused:
            if kill_switch.is_halted:
                raise RuntimeError("Application launch cancelled by emergency stop")
            arguments = [entry.target]
            if entry.launch_method == "aumid":
                explorer = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "explorer.exe"
                arguments = [str(explorer), "shell:AppsFolder\\" + entry.target]
            elif url:
                arguments.append(url)
            subprocess.Popen(arguments, shell=False, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            deadline = time.monotonic() + timeout
            while True:
                if kill_switch.is_halted:
                    raise RuntimeError("Application verification cancelled by emergency stop")
                pids, handles = await observe_application(entry)
                if handles and (reuse or set(handles) - previous):
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"Launch requested once for '{app_name}', but expected window unavailable; inspect state before retrying")
                await asyncio.sleep(0.15)
        application_index.record_launch(entry)
        return {"launched": not reused, "reused": reused, "verified": True,
                "status": "reused" if reused else "launched", "app": app_name, "app_name": entry.name,
                "executable": entry.target, "process_ids": pids, "window_handles": handles,
                "handle": next((h for h in handles if h not in previous), handles[0]),
                "app_id": entry.target if entry.launch_method == "aumid" else None, "url": url}
