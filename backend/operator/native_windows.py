"""Small Win32 observation helpers shared by launcher and UI automation."""

import ctypes
import sys
from ctypes import wintypes


def process_image_path(pid: int) -> str | None:
    """Read the OS's full Win32 image identity with limited query rights only.

    psutil's device-path conversion can lose the drive letter in a restricted
    user token. Never reconstruct a drive or accept a basename as identity.
    """
    if sys.platform != "win32":
        return None
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    ]
    kernel.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        length = wintypes.DWORD(len(buffer))
        if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(length)):
            return buffer.value
        return None
    finally:
        kernel.CloseHandle(handle)


def visible_windows(process_ids: list[int]) -> list[int]:
    if sys.platform != "win32":
        return []
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    handles: list[int] = []

    def visit(handle: int, _: int) -> bool:
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        if pid.value in process_ids and user.IsWindowVisible(handle) and user.GetWindowTextLengthW(handle):
            handles.append(int(handle))
        return True

    callback = callback_type(visit)
    user.EnumWindows(callback, 0)
    return handles
