"""Launch our own child with fewer Windows privileges, never request elevation."""

import ctypes
import os
import subprocess
import sys
from pathlib import Path


def is_administrator() -> bool:
    return sys.platform == "win32" and bool(ctypes.windll.shell32.IsUserAnAdmin())


def launch_standard_user(
    executable: Path, arguments: list[str], directory: Path, *, wait: bool = False
) -> int:
    """Drop admin group authority/privileges and apply medium integrity to our child.

    Only the current process's own token is restricted. No other user's token,
    credentials, OS policy or security controls are read or changed.
    """
    command = [str(executable), *arguments]
    if not is_administrator():
        process = subprocess.Popen(
            command,
            cwd=directory,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        return process.wait() if wait else process.pid
    import win32api
    import win32con
    import win32event  # type: ignore[import-untyped]
    import win32process
    import win32security  # type: ignore[import-untyped]

    original = win32security.OpenProcessToken(
        win32api.GetCurrentProcess(), win32con.TOKEN_ALL_ACCESS
    )
    restricted = None
    descriptors: list[int] = []
    try:
        admins = win32security.CreateWellKnownSid(win32security.WinBuiltinAdministratorsSid, None)
        restricted = win32security.CreateRestrictedToken(original, 1, [(admins, 0)], [], [])
        # Full-admin sessions can default new objects to an Administrators-only ACL.
        # Give only this same user and SYSTEM access to objects made by the child.
        owner = win32security.GetTokenInformation(original, win32security.TokenUser)[0]
        default_acl = win32security.ACL()
        default_acl.AddAccessAllowedAce(win32security.ACL_REVISION, win32con.GENERIC_ALL, owner)
        system = win32security.CreateWellKnownSid(win32security.WinLocalSystemSid, None)
        default_acl.AddAccessAllowedAce(win32security.ACL_REVISION, win32con.GENERIC_ALL, system)
        win32security.SetTokenInformation(restricted, win32security.TokenOwner, owner)
        win32security.SetTokenInformation(restricted, win32security.TokenDefaultDacl, default_acl)
        medium = win32security.ConvertStringSidToSid("S-1-16-8192")
        win32security.SetTokenInformation(
            restricted, win32security.TokenIntegrityLevel, (medium, 0x20)
        )
        startup = win32process.STARTUPINFO()
        startup.dwFlags = win32con.STARTF_USESHOWWINDOW
        startup.wShowWindow = win32con.SW_HIDE
        if wait:
            import msvcrt

            descriptors = [os.open(os.devnull, os.O_RDONLY), os.dup(1)]
            for descriptor in descriptors:
                os.set_inheritable(descriptor, True)
            startup.dwFlags |= win32con.STARTF_USESTDHANDLES
            startup.hStdInput = msvcrt.get_osfhandle(descriptors[0])
            startup.hStdOutput = startup.hStdError = msvcrt.get_osfhandle(descriptors[1])
        process_handle, thread_handle, pid, _ = win32process.CreateProcessAsUser(
            restricted,
            str(executable),
            subprocess.list2cmdline(command),
            None,
            None,
            wait,
            win32con.CREATE_NO_WINDOW,
            None,
            str(directory),
            startup,
        )
        try:
            if wait:
                win32event.WaitForSingleObject(process_handle, win32event.INFINITE)
                return int(win32process.GetExitCodeProcess(process_handle))
            return int(pid)
        finally:
            process_handle.Close()
            thread_handle.Close()
    finally:
        if restricted is not None:
            restricted.Close()
        original.Close()
        for descriptor in descriptors:
            os.close(descriptor)
