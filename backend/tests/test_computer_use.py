"""Phase 9 Tests: Computer-Use, Strategy Hierarchy, Browser Automation, and Overlay Safety."""

import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.computer_use.browser import browser_controller
from backend.computer_use.direct_input import direct_input_controller
from backend.computer_use.eval_harness import computer_use_eval_harness
from backend.computer_use.overlay import overlay_manager
from backend.computer_use.screen import ScreenCapturer
from backend.computer_use.strategy import StrategyTier, computer_use_strategy
from backend.computer_use.uia import uia_controller
from backend.security.kill_switch import kill_switch_manager
from backend.tools.registry import tool_registry


@pytest.fixture(autouse=True)
def reset_kill_switch():
    kill_switch_manager.reset()
    yield
    kill_switch_manager.reset()


@pytest.fixture(autouse=True)
async def cleanup_browser():
    yield
    await browser_controller.close()


def test_strategy_selection_hierarchy():
    """Verify that computer_use_strategy enforces priority order:
    API > UIA > Browser > Direct Input.
    """
    # Tier 1: Direct API adapter
    tier_vol, reason_vol = computer_use_strategy.select_strategy("Set volume to 30%")
    assert tier_vol == StrategyTier.TIER_1_API_CLI
    assert "system_volume" in reason_vol

    # Tier 3: Browser URL
    tier_web, reason_web = computer_use_strategy.select_strategy(
        "Open website", target="https://python.org"
    )
    assert tier_web == StrategyTier.TIER_3_BROWSER
    assert "Browser" in reason_web

    # Tier 4: Unknown / arbitrary UI canvas
    tier_direct, reason_direct = computer_use_strategy.select_strategy("Click strange blue widget")
    assert tier_direct == StrategyTier.TIER_4_DIRECT_INPUT
    assert "LAST RESORT" in reason_direct


def test_screen_capturer_full_screen():
    """Verify full-screen screenshot capture and valid image dimensions."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        capturer = ScreenCapturer(storage_dir=Path(tmp_dir))
        img_path, width, height = capturer.capture_full_screen()

        if img_path is not None:
            assert img_path.exists()
            assert img_path.stat().st_size > 0
            assert width > 0
            assert height > 0
        else:
            # Headless or locked display: screen capture honestly reports unavailable
            assert width == 0
            assert height == 0


def test_screen_capturer_retention_pruning():
    """Verify old screenshots are pruned to enforce storage retention."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        dir_path = Path(tmp_dir)
        capturer = ScreenCapturer(storage_dir=dir_path)

        # Create 6 fake image files
        for i in range(6):
            p = dir_path / f"test_{i}.png"
            p.write_bytes(b"dummy_png_bytes")

        assert len(list(dir_path.glob("*.png"))) == 6

        # Prune keeping max 3
        deleted = capturer.prune_old_screenshots(max_count=3, max_age_days=30)
        assert deleted == 3
        assert len(list(dir_path.glob("*.png"))) == 3


@pytest.mark.asyncio
async def test_overlay_manager_lifecycle():
    """Verify overlay manager starts, reports status, and stops normally."""
    assert not overlay_manager.is_controlling

    await overlay_manager.start_control(action_name="unit_test_action", target_desc="test_target")
    assert overlay_manager.is_controlling
    assert overlay_manager.active_action == "unit_test_action"

    status = overlay_manager.get_status()
    assert status["is_controlling"] is True
    assert status["active_action"] == "unit_test_action"

    await overlay_manager.stop_control()
    assert not overlay_manager.is_controlling
    assert overlay_manager.active_action is None


@pytest.mark.asyncio
async def test_overlay_user_intervention_detection():
    """Verify physical user mouse movement pauses computer control immediately."""
    await overlay_manager.start_control(action_name="test_intervention", target_desc="none")
    assert overlay_manager.is_controlling

    # Simulate physical mouse movement beyond threshold (e.g. 50px)
    curr_x, curr_y = overlay_manager.get_cursor_pos()
    overlay_manager.last_pos = (curr_x + 80, curr_y + 80)

    intervened = await overlay_manager.check_user_intervention()
    assert intervened is True
    assert overlay_manager.interrupted_by_user is True
    assert overlay_manager.paused is True
    assert not overlay_manager.is_controlling

    # Clean up
    await overlay_manager.stop_control()


@pytest.mark.asyncio
async def test_overlay_emergency_stop():
    """Verify emergency stop halts control and triggers global kill switch."""
    await overlay_manager.start_control(action_name="test_emergency", target_desc="none")
    assert not kill_switch_manager.is_halted

    await overlay_manager.emergency_stop("Manual test emergency stop")
    assert kill_switch_manager.is_halted
    assert not overlay_manager.is_controlling
    assert overlay_manager.paused is True


def test_browser_domain_allowlist():
    """Verify that browser automation rejects non-allowlisted domains."""
    # Allowlisted domains
    assert browser_controller.is_domain_allowlisted("https://python.org")
    assert browser_controller.is_domain_allowlisted("https://docs.python.org/3/")
    assert browser_controller.is_domain_allowlisted("http://localhost:8000")
    assert browser_controller.is_domain_allowlisted("https://example.com/index.html")

    # Non-allowlisted domains
    assert not browser_controller.is_domain_allowlisted("https://phishing-banking-fake.com")
    assert not browser_controller.is_domain_allowlisted("https://unverified-thirdparty.net")


@pytest.mark.asyncio
async def test_browser_sensitive_auth_handoff_detection():
    """Verify that pages with password fields trigger human handoff and halt automation."""
    # Create HTML file with password input
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
        f.write(
            "<html><body>"
            "<h2>User Authentication</h2>"
            '<input type="text" name="user">'
            '<input type="password" name="pass">'
            "</body></html>"
        )
        temp_file = f.name

    clean_file = temp_file.replace("\\", "/")
    file_url = f"file:///{clean_file}"
    browser_controller.allowlist.add("localhost")

    try:
        page = await browser_controller._ensure_browser()
        await page.goto(file_url)
        is_sensitive, reason = await browser_controller.check_sensitive_elements(page)

        assert is_sensitive is True
        assert "Password" in reason
    finally:
        import contextlib
        import os

        with contextlib.suppress(Exception):
            os.unlink(temp_file)


def test_uia_controller_window_listing():
    """Verify UIAController lists visible desktop windows with structured metadata."""
    windows = uia_controller.list_windows()
    assert isinstance(windows, list)
    # Check shape of window items if any visible
    for win in windows[:5]:
        assert "title" in win
        assert "handle" in win
        assert "bounds" in win


@pytest.mark.asyncio
async def test_direct_input_safety_checks():
    """Verify DirectInputController respects kill switch and user intervention."""
    # With kill switch active
    kill_switch_manager.halt("Safety test")
    ok = await direct_input_controller.mouse_move(100, 100)
    assert ok is False

    kill_switch_manager.reset()
    assert direct_input_controller.get_status()["tier"] == "Tier 4 (Last Resort)"


@pytest.mark.asyncio
async def test_strategy_action_execution_with_audit_screenshots():
    """Verify execute_action captures before/after screenshots for UI actions."""
    res = await computer_use_strategy.execute_action(
        intent="Set system volume",
        target="system_volume",
        preferred_tier=StrategyTier.TIER_1_API_CLI,
    )
    assert res["success"] is True
    assert res["strategy_tier"] == StrategyTier.TIER_1_API_CLI.value
    assert "audit_screenshots" in res


def test_computer_use_tools_in_registry():
    """Verify all Phase 9 tools are properly registered with appropriate permission tiers."""
    expected_tools = [
        ("screenshot", "T0"),
        ("inspect_ui_elements", "T0"),
        ("focus_window", "T1"),
        ("browser_navigate", "T1"),
        ("browser_extract", "T1"),
        ("browser_interact", "T2"),
        ("click_element", "T2"),
        ("type_text", "T2"),
        ("close_window", "T4"),
    ]
    for tool_name, expected_tier in expected_tools:
        tool = tool_registry.get(tool_name)
        assert tool is not None, f"Tool '{tool_name}' missing from ToolRegistry"
        assert tool.tier.value == expected_tier, (
            f"Tool '{tool_name}' has tier {tool.tier.value}, expected {expected_tier}"
        )


def test_api_computer_use_endpoints():
    """Verify FastAPI /computer-use/* REST endpoints."""
    from backend.core.config import get_settings

    token = get_settings().security.session_token
    auth_headers = {"Authorization": f"Bearer {token}"}
    client = TestClient(app)

    # GET /computer-use/status
    res_status = client.get("/computer-use/status", headers=auth_headers)
    assert res_status.status_code == 200
    assert "overlay" in res_status.json()

    # GET /computer-use/windows
    res_win = client.get("/computer-use/windows", headers=auth_headers)
    assert res_win.status_code == 200
    assert isinstance(res_win.json(), list)

    # POST /computer-use/screenshot
    res_screen = client.post("/computer-use/screenshot", headers=auth_headers, json={})
    assert res_screen.status_code == 200
    screen_data = res_screen.json()
    assert "success" in screen_data
    if not screen_data["success"]:
        assert screen_data["path"] is None

    # POST /computer-use/browser/navigate with non-allowlisted domain (or requiring approval)
    res_nav = client.post(
        "/computer-use/browser/navigate",
        headers=auth_headers,
        json={"url": "https://untrusted-unknown-site-123.com"},
    )
    assert res_nav.status_code == 200
    assert res_nav.json()["success"] is False
    assert res_nav.json().get("requires_approval") is True or "allowlist" in res_nav.json().get(
        "error", ""
    )

    # POST /computer-use/emergency-stop
    res_stop = client.post("/computer-use/emergency-stop", headers=auth_headers, json={})
    assert res_stop.status_code == 200

    assert res_stop.json()["status"] == "emergency_stop_engaged"
    assert kill_switch_manager.is_halted

    kill_switch_manager.reset()


@pytest.mark.asyncio
async def test_evaluation_harness_computer_use():
    """Execute all 5 benchmark scenarios in the computer-use evaluation harness."""
    results = await computer_use_eval_harness.run_all_scenarios()
    assert results["total_scenarios"] == 5
    assert results["passed"] == 5
    assert results["success_rate"] == 100.0
