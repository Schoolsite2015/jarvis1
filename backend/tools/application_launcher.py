"""Allowlisted classic/Store app launches with independent process verification."""

import asyncio
import ctypes
import json
import os
import re
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any

import psutil

from backend.security.kill_switch import kill_switch
from backend.tools.allowlist import SecurityValidationError, allowlist_manager

# Package identity is an allowlist, not a display-name search supplied by a model.
STORE_FAMILIES = {"whatsapp": "5319275A.WhatsAppDesktop_cv1g1gvanyjgm"}
PROCESS_NAMES = {
    "calculator": {"calc.exe", "calculator.exe", "calculatorapp.exe"},
    "calc": {"calc.exe", "calculator.exe", "calculatorapp.exe"},
    "whatsapp": {"whatsapp.exe", "whatsapp.root.exe"},
}


def registered_store_app(app_name: str) -> str | None:
    family = STORE_FAMILIES.get(app_name.lower().strip())
    if not family or sys.platform != "win32":
        return None
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
         "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=8, check=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    entries = json.loads(result.stdout or "[]")
    if isinstance(entries, dict):
        entries = [entries]
    for entry in entries:
        app_id = str(entry.get("AppID", ""))
        if re.fullmatch(r"[A-Za-z0-9._-]+![A-Za-z0-9._-]+", app_id) and app_id.split("!", 1)[0] == family:
            return app_id
    return None


def process_package_family(pid: int) -> str | None:
    """Read OS package identity with limited query access; no process memory access."""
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
        if kernel.GetPackageFamilyName(handle, ctypes.byref(length), buffer) == 0:
            return buffer.value
        return None
    finally:
        kernel.CloseHandle(handle)


def running_app_processes(app_name: str, executable: str, package_family: str | None = None) -> list[int]:
    names = PROCESS_NAMES.get(app_name.lower().strip(), {Path(executable).name.lower()})
    matches: list[int] = []
    for process in psutil.process_iter(["name"]):
        try:
            if (process.info["name"] or "").lower() not in names:
                continue
            if package_family and process_package_family(process.pid) != package_family:
                continue
            matches.append(process.pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return matches


async def wait_for_running_application(app_name: str, executable: str, package_family: str | None = None, timeout: float = 8) -> list[int]:
    deadline = time.monotonic() + timeout
    while True:
        if kill_switch.is_halted:
            raise RuntimeError("Application verification cancelled by emergency stop")
        pids = running_app_processes(app_name, executable, package_family)
        if pids:
            return pids
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Launch was requested, but '{app_name}' could not be verified running within {timeout:g} seconds")
        await asyncio.sleep(0.2)


async def launch_application(app_name: str, url: str | None = None) -> dict[str, Any]:
    executable = allowlist_manager.validate_executable(app_name)
    normalized = app_name.lower().strip()
    arguments = [executable]
    if url:
        if normalized not in {"chrome", "edge", "brave"}:
            raise SecurityValidationError("Only allowlisted browsers accept URL launch arguments")
        arguments.append(allowlist_manager.validate_url(url))
    if kill_switch.is_halted:
        raise RuntimeError("Application launch cancelled by emergency stop")
    app_id: str | None = None
    try:
        process = subprocess.Popen(arguments, shell=False, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        app_id = await asyncio.to_thread(registered_store_app, normalized)
        if not app_id:
            raise FileNotFoundError(f"Allowlisted application '{app_name}' is unavailable: no executable or approved Store registration") from None
        if kill_switch.is_halted:
            raise RuntimeError("Application launch cancelled by emergency stop") from None
        explorer = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "explorer.exe"
        process = subprocess.Popen([str(explorer), "shell:AppsFolder\\" + app_id], shell=False,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    family = STORE_FAMILIES[normalized] if app_id else None
    pids = await wait_for_running_application(normalized, executable, family)
    return {"launched": True, "verified": True, "status": "launched", "app": app_name,
            "app_name": app_name, "executable": executable, "exe": executable, "pid": process.pid,
            "process_ids": pids, "app_id": app_id, "url": url}
