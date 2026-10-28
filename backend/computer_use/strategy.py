"""Computer-use strategy dispatcher and tiered execution orchestrator.

Enforces strict strategy order:
1. APIs & CLI tools via allowlisted adapters
2. Windows UI Automation (pywinauto / UIA) for structured desktop apps
3. Browser automation via Playwright with dedicated isolated profile
4. Direct OS Input (screenshot + vision + mouse/keyboard) as LAST RESORT

Wraps all UI interactions with before/after audit screenshots and overlay safety.
"""

import uuid
from enum import StrEnum
from typing import Any

from backend.computer_use.browser import browser_controller
from backend.computer_use.direct_input import direct_input_controller
from backend.computer_use.overlay import overlay_manager
from backend.computer_use.screen import screen_capturer
from backend.computer_use.uia import uia_controller
from backend.core.logging import get_logger
from backend.security.kill_switch import kill_switch_manager
from backend.security.private_mode import browser_shield

logger = get_logger("computer_use.strategy")


class StrategyTier(StrEnum):
    TIER_1_API_CLI = "tier_1_api_cli"
    TIER_2_UIA = "tier_2_windows_uia"
    TIER_3_BROWSER = "tier_3_browser"
    TIER_4_DIRECT_INPUT = "tier_4_direct_input"


class ComputerUseStrategy:
    """Orchestrates computer automation across the 4 strategy tiers."""

    def select_strategy(self, intent: str, target: str | None = None) -> tuple[StrategyTier, str]:
        """Determine highest-reliability strategy for the given intent and target.

        Priority Order:
        1. CLI / Direct API if tool exists in registry
        2. Windows UIA if target is a known or visible desktop window
        3. Browser automation if target is a web URL or domain
        4. Direct OS input as last resort
        """
        intent_lower = intent.lower()
        target_lower = (target or "").lower()

        from backend.tools.registry import tool_registry

        # 1. Check if tool exists in registry for direct API / CLI execution
        api_keywords = {
            "volume": "system_volume",
            "time": "get_current_time",
            "weather": "get_weather",
            "processes": "list_running_processes",
            "clipboard": "clipboard",
            "file": "search_files",
            "task": "create_task",
        }
        for kw, tool_name in api_keywords.items():
            if kw in intent_lower and tool_registry.get(tool_name):
                return (
                    StrategyTier.TIER_1_API_CLI,
                    f"Selected Tier 1 Direct API adapter: tool '{tool_name}'",
                )

        # 2. Check if target is a Web URL
        if target_lower.startswith(("http://", "https://", "www.")) or any(
            t in target_lower for t in [".com", ".org", ".net", ".io", "localhost"]
        ):
            return (
                StrategyTier.TIER_3_BROWSER,
                "Selected Tier 3 Browser Automation (Playwright with isolated profile)",
            )

        # 3. Check if target window exists for Windows UI Automation
        if target:
            matching_win = uia_controller.find_window(target)
            if matching_win:
                return (
                    StrategyTier.TIER_2_UIA,
                    f"Selected Tier 2 Windows UI Automation: target window '{target}' found",
                )

        # 4. Fallback: Direct Input & Vision as last resort
        return (
            StrategyTier.TIER_4_DIRECT_INPUT,
            "Selected Tier 4 Direct OS Input (simulated mouse/keyboard) as LAST RESORT",
        )

    @browser_shield
    async def execute_action(
        self,
        intent: str,
        target: str | None = None,
        action_type: str = "click",
        parameters: dict[str, Any] | None = None,
        preferred_tier: StrategyTier | None = None,
    ) -> dict[str, Any]:
        """Execute a computer-use action under overlay safety and audit screenshots."""
        if kill_switch_manager.is_halted:
            return {"success": False, "error": "Kill switch halted all execution."}

        params = parameters or {}
        tier, reason = (
            (preferred_tier, "User forced tier")
            if preferred_tier
            else self.select_strategy(intent, target)
        )
        action_id = f"act_{uuid.uuid4().hex[:8]}"

        logger.info(
            "Executing computer-use action '%s' via %s (target='%s', reason='%s')",
            action_id,
            tier.value,
            target,
            reason,
        )

        # Start safety overlay
        await overlay_manager.start_control(action_name=intent, target_desc=target or "")

        # Capture Before Screenshot for UI-altering tiers (Tiers 2, 3, 4)
        before_path, after_path = screen_capturer.get_action_snapshot_paths(action_id)
        if tier != StrategyTier.TIER_1_API_CLI:
            screen_capturer.capture_full_screen(before_path)

        action_result: dict[str, Any] = {"success": False}

        try:
            # Check user intervention before proceeding
            if await overlay_manager.check_user_intervention():
                return {
                    "success": False,
                    "error": "Action halted: Physical user intervention detected.",
                    "interrupted": True,
                }

            # Tier 1: Direct API / CLI execution
            if tier == StrategyTier.TIER_1_API_CLI:
                action_result = {
                    "success": True,
                    "tier": tier.value,
                    "message": f"Action mapped to API adapter: {intent}",
                }

            # Tier 2: Windows UI Automation
            elif tier == StrategyTier.TIER_2_UIA:
                if not target:
                    action_result = {"success": False, "error": "Target window required for UIA."}
                elif action_type == "focus":
                    ok = uia_controller.focus_window(target)
                    action_result = {"success": ok, "tier": tier.value, "action": "focus"}
                elif action_type == "click":
                    ok = uia_controller.click_control(
                        title_substr=target,
                        auto_id=params.get("auto_id"),
                        name=params.get("name"),
                        control_type=params.get("control_type"),
                    )
                    action_result = {"success": ok, "tier": tier.value, "action": "click"}
                elif action_type == "set_text":
                    ok = uia_controller.set_text(
                        title_substr=target,
                        text=params.get("text", ""),
                        auto_id=params.get("auto_id"),
                        name=params.get("name"),
                    )
                    action_result = {"success": ok, "tier": tier.value, "action": "set_text"}
                elif action_type == "close":
                    ok = uia_controller.close_window(target)
                    action_result = {"success": ok, "tier": tier.value, "action": "close"}
                else:
                    action_result = {
                        "success": False,
                        "error": f"Unsupported UIA action '{action_type}'",
                    }

            # Tier 3: Browser Automation
            elif tier == StrategyTier.TIER_3_BROWSER:
                url = target or params.get("url", "")
                if action_type == "navigate":
                    action_result = await browser_controller.navigate(url)
                    action_result["tier"] = tier.value
                elif action_type == "extract":
                    action_result = await browser_controller.extract_data(params.get("selector"))
                    action_result["tier"] = tier.value
                elif action_type == "click":
                    ok = await browser_controller.click(params.get("selector", "button"))
                    action_result = {"success": ok, "tier": tier.value}
                elif action_type == "fill":
                    ok = await browser_controller.fill(
                        params.get("selector", "input"), params.get("text", "")
                    )
                    action_result = {"success": ok, "tier": tier.value}
                else:
                    action_result = {
                        "success": False,
                        "error": f"Unsupported browser action '{action_type}'",
                    }

            # Tier 4: Direct OS Input (Last Resort)
            elif tier == StrategyTier.TIER_4_DIRECT_INPUT:
                if action_type == "mouse_move":
                    ok = await direct_input_controller.mouse_move(
                        x=params.get("x", 0), y=params.get("y", 0)
                    )
                    action_result = {"success": ok, "tier": tier.value}
                elif action_type == "mouse_click":
                    ok = await direct_input_controller.mouse_click(
                        x=params.get("x", 0),
                        y=params.get("y", 0),
                        button=params.get("button", "left"),
                    )
                    action_result = {"success": ok, "tier": tier.value}
                elif action_type == "type_text":
                    ok = await direct_input_controller.type_text(params.get("text", ""))
                    action_result = {"success": ok, "tier": tier.value}
                elif action_type == "press_key":
                    ok = await direct_input_controller.press_key(params.get("key", "enter"))
                    action_result = {"success": ok, "tier": tier.value}
                else:
                    action_result = {
                        "success": False,
                        "error": f"Unsupported direct input action '{action_type}'",
                    }

        except Exception as e:
            logger.error("Computer-use action '%s' failed: %s", action_id, e)
            action_result = {"success": False, "error": str(e), "tier": tier.value}

        finally:
            # Capture After Screenshot for UI-altering tiers
            if tier != StrategyTier.TIER_1_API_CLI:
                screen_capturer.capture_full_screen(after_path)
                screen_capturer.prune_old_screenshots()

            # Stop safety overlay
            await overlay_manager.stop_control()

        action_result["action_id"] = action_id
        action_result["strategy_tier"] = tier.value
        action_result["strategy_reason"] = reason
        action_result["audit_screenshots"] = {
            "before": str(before_path) if before_path.exists() else None,
            "after": str(after_path) if after_path.exists() else None,
        }
        return action_result


computer_use_strategy = ComputerUseStrategy()
