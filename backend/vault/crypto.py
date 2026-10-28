"""Current-Windows-user DPAPI wrapping; no machine-wide or plaintext fallback."""

import ctypes
import sys
from ctypes import wintypes


class VaultError(RuntimeError):
    """Deliberately input-free error safe for an HTTP response."""


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def dpapi(value: bytes, *, decrypt: bool = False) -> bytes:
    if sys.platform != "win32":
        raise VaultError("Windows DPAPI unavailable")
    source = (ctypes.c_ubyte * len(value)).from_buffer_copy(value)
    input_blob = Blob(len(value), source)
    output = Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    function.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    try:
        if not function(ctypes.byref(input_blob), None, None, None, None, 1, ctypes.byref(output)):
            raise VaultError("Windows account cannot open this vault")
        return ctypes.string_at(output.data, output.size)
    finally:
        ctypes.memset(source, 0, len(value))
        if output.data:
            ctypes.memset(output.data, 0, output.size)
            kernel.LocalFree(output.data)
