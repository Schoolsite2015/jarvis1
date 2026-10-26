"""Resolve redirected Windows known folders without guessing user-profile paths."""

import ctypes
import sys
import uuid
from pathlib import Path

FOLDER_IDS = {
    "desktop": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "downloads": "374DE290-123F-4565-9164-39C4925E467B",
}


def known_folder(name: str) -> Path:
    if sys.platform != "win32":
        raise RuntimeError("Windows known folders unavailable on this platform")
    guid = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(FOLDER_IDS[name]).bytes_le)
    path = ctypes.c_void_p()
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    shell.SHGetKnownFolderPath.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                                         ctypes.POINTER(ctypes.c_void_p)]
    shell.SHGetKnownFolderPath.restype = ctypes.c_long
    result = shell.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(path))
    if result != 0:
        raise OSError(f"Known folder '{name}' unavailable: HRESULT {result:#x}")
    ole = ctypes.WinDLL("ole32")
    ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    try:
        return Path(ctypes.wstring_at(path))
    finally:
        ole.CoTaskMemFree(path)
