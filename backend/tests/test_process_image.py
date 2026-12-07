"""Exact image identity when a restricted token exposes an incomplete psutil path."""

from unittest.mock import MagicMock, patch

import pytest

from backend.operator.native_windows import process_image_path
from backend.tools.application_launcher import running_app_processes


@pytest.mark.parametrize(("reported", "os_image", "expected"), [
    (r"\Program Files\Browser\app.exe", r"C:\Program Files\Browser\app.exe", [42]),
    (None, r"C:\Program Files\Browser\app.exe", [42]),
    (r"\Program Files\Browser\app.exe", r"D:\Program Files\Browser\app.exe", []),
    (r"\Program Files\Browser\app.exe", None, []),
    (r"C:\Other\app.exe", r"C:\Program Files\Browser\app.exe", []),
])
def test_incomplete_path_requires_exact_os_image(reported, os_image, expected):
    process = MagicMock(pid=42, info={"name": "app.exe", "exe": reported})
    with patch("backend.tools.application_launcher.psutil.process_iter", return_value=[process]), patch(
        "backend.tools.application_launcher.process_image_path", return_value=os_image
    ):
        assert running_app_processes("browser", r"C:\Program Files\Browser\app.exe") == expected


def test_basename_mismatch_does_not_query_unrelated_process():
    process = MagicMock(pid=42, info={"name": "other.exe", "exe": None})
    with patch("backend.tools.application_launcher.psutil.process_iter", return_value=[process]), patch(
        "backend.tools.application_launcher.process_image_path"
    ) as query:
        assert running_app_processes("browser", r"C:\Program Files\Browser\app.exe") == []
        query.assert_not_called()


def test_query_uses_limited_access_and_always_closes_handle():
    kernel = MagicMock()
    kernel.OpenProcess.return_value = 123

    def query(_handle, flags, buffer, _length):
        assert flags == 0
        buffer.value = r"C:\Program Files\Browser\app.exe"
        return True

    kernel.QueryFullProcessImageNameW.side_effect = query
    with patch("backend.operator.native_windows.ctypes.WinDLL", return_value=kernel):
        assert process_image_path(42) == r"C:\Program Files\Browser\app.exe"
    kernel.OpenProcess.assert_called_once_with(0x1000, False, 42)
    kernel.CloseHandle.assert_called_once_with(123)


def test_denied_query_never_guesses_a_drive_and_releases_handle():
    kernel = MagicMock()
    kernel.OpenProcess.return_value = 123
    kernel.QueryFullProcessImageNameW.return_value = False
    with patch("backend.operator.native_windows.ctypes.WinDLL", return_value=kernel):
        assert process_image_path(42) is None
    kernel.CloseHandle.assert_called_once_with(123)
