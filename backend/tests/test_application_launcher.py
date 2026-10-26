"""Mocked integration checks for launch selection, argument safety, and verification."""

from unittest.mock import AsyncMock, patch

import pytest

from backend.core.config import get_settings
from backend.tools.allowlist import SecurityValidationError
from backend.tools.application_index import ApplicationEntry, application_index
from backend.tools.application_launcher import (
    launch_application,
    wait_for_running_application,
)


def test_registered_store_app_requires_the_allowlisted_package_identity():
    entry = ApplicationEntry("test", "WhatsApp", "WhatsApp", "aumid", "unapproved_family!App", "packaged")
    assert application_index.enabled_names(entry) == []
    entry.target = "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"
    assert application_index.enabled_names(entry) == ["whatsapp"]


@pytest.mark.asyncio
async def test_classic_app_is_verified_independently_of_popen_success():
    entry = ApplicationEntry("test", "Notepad", "Notepad", "executable", r"C:\Windows\System32\notepad.exe", "win32")
    with patch.object(application_index, "resolve", return_value=entry), patch.object(application_index, "record_launch"), patch("backend.tools.application_launcher.validated_executable", return_value=entry.target), patch("backend.tools.application_launcher.subprocess.Popen") as popen, patch("backend.tools.application_launcher.observe_application", AsyncMock(side_effect=[([], []), ([4321], [123])])):
        result = await launch_application("notepad")
        assert result["verified"] and result["process_ids"] == [4321]
        assert isinstance(popen.call_args.args[0], list)
        assert popen.call_args.kwargs["shell"] is False


@pytest.mark.asyncio
async def test_missing_classic_exe_uses_approved_store_registration():
    identity = "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"
    entry = ApplicationEntry("test", "WhatsApp", "WhatsApp", "aumid", identity, "packaged")
    with patch.object(application_index, "resolve", return_value=entry), patch.object(application_index, "record_launch"), patch("backend.tools.application_launcher.subprocess.Popen") as popen, patch("backend.tools.application_launcher.observe_application", AsyncMock(side_effect=[([], []), ([654], [123])])):
        result = await launch_application("whatsapp")
        assert result["verified"] and result["app_id"] == identity
        assert popen.call_args.args[0][1] == "shell:AppsFolder\\" + identity
        popen.assert_called_once()


@pytest.mark.asyncio
async def test_launch_request_alone_never_counts_as_running():
    with patch("backend.tools.application_launcher.running_app_processes", return_value=[]), pytest.raises(RuntimeError, match="could not be verified"):
        await wait_for_running_application("calculator", "calc.exe", timeout=0)


@pytest.mark.asyncio
async def test_unapproved_names_and_non_browser_url_arguments_are_rejected():
    entry = ApplicationEntry("test", "WhatsApp", "WhatsApp", "aumid", "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App", "packaged")
    with patch.object(application_index, "resolve", side_effect=[SecurityValidationError("not enabled"), entry]), patch("backend.tools.application_launcher.subprocess.Popen") as popen:
        with pytest.raises(SecurityValidationError):
            await launch_application("powershell.exe -Command anything")
        with pytest.raises(SecurityValidationError):
            await launch_application("whatsapp", "https://python.org")
        popen.assert_not_called()


@pytest.mark.asyncio
async def test_emergency_stop_blocks_launch_even_outside_tool_executor(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(get_settings().security, "kill_switch_active", True)
    with patch("backend.tools.application_launcher.subprocess.Popen") as popen:
        with pytest.raises(RuntimeError, match="emergency stop"):
            await launch_application("calculator")
        popen.assert_not_called()
