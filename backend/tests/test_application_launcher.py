"""Mocked integration checks for launch selection, argument safety, and verification."""

from unittest.mock import MagicMock, patch

import pytest

from backend.core.config import get_settings
from backend.tools.allowlist import SecurityValidationError
from backend.tools.application_launcher import (
    STORE_FAMILIES,
    launch_application,
    registered_store_app,
    wait_for_running_application,
)


def test_registered_store_app_requires_the_allowlisted_package_identity():
    identity = STORE_FAMILIES["whatsapp"] + "!App"
    with patch("backend.tools.application_launcher.subprocess.run") as run:
        run.return_value.stdout = '[{"Name":"WhatsApp","AppID":"unapproved_family!App"}]'
        assert registered_store_app("whatsapp") is None
        run.return_value.stdout = '[{"Name":"WhatsApp","AppID":"' + identity + '"}]'
        assert registered_store_app("whatsapp") == identity
        assert run.call_args.args[0][-1] == "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"


@pytest.mark.asyncio
async def test_classic_app_is_verified_independently_of_popen_success():
    with patch("backend.tools.application_launcher.subprocess.Popen") as popen, patch("backend.tools.application_launcher.running_app_processes", return_value=[4321]):
        result = await launch_application("calculator")
        assert result["verified"] and result["process_ids"] == [4321]
        assert isinstance(popen.call_args.args[0], list)
        assert popen.call_args.kwargs["shell"] is False


@pytest.mark.asyncio
async def test_missing_classic_exe_uses_approved_store_registration():
    identity = STORE_FAMILIES["whatsapp"] + "!App"
    with patch("backend.tools.application_launcher.subprocess.Popen", side_effect=[FileNotFoundError(), MagicMock(pid=321)]) as popen, patch("backend.tools.application_launcher.registered_store_app", return_value=identity), patch("backend.tools.application_launcher.running_app_processes", return_value=[654]) as verify:
        result = await launch_application("whatsapp")
        assert result["verified"] and result["app_id"] == identity
        assert popen.call_args.args[0][1] == "shell:AppsFolder\\" + identity
        assert verify.call_args.args[2] == STORE_FAMILIES["whatsapp"]


@pytest.mark.asyncio
async def test_launch_request_alone_never_counts_as_running():
    with patch("backend.tools.application_launcher.running_app_processes", return_value=[]), pytest.raises(RuntimeError, match="could not be verified"):
        await wait_for_running_application("calculator", "calc.exe", timeout=0)


@pytest.mark.asyncio
async def test_unapproved_names_and_non_browser_url_arguments_are_rejected():
    with patch("backend.tools.application_launcher.subprocess.Popen") as popen:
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
