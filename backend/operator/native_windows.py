"""Small Win32 observation helpers shared by launcher and UI automation."""

import ctypes
import sys
from ctypes import wintypes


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
