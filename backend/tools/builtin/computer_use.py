"""Phase 9 Computer-Use tools registered in ToolRegistry with permission tiers."""

from typing import Any

from backend.computer_use.browser import browser_controller
from backend.computer_use.screen import screen_capturer
from backend.computer_use.strategy import StrategyTier, computer_use_strategy
from backend.computer_use.uia import uia_controller
from backend.security.permissions import PermissionTier
from backend.tools.base import BaseTool


class CaptureScreenTool(BaseTool):
    """Captures a screenshot of the entire desktop or a specific window."""

    name = "screenshot"
    description = "Captures an image of the full desktop screen or a specific window."
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "window_title": {
                "type": "string",
                "description": "Optional substring of window title to capture.",
            }
        },
    }

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        arguments = kwargs
        win_title = arguments.get("window_title")
        if win_title:
            path, info = screen_capturer.capture_window(win_title)
            return {
                "success": path is not None,
                "screenshot_path": str(path) if path else None,
                "window_info": info,
            }
        path, w, h = screen_capturer.capture_full_screen()
        return {
            "success": True,
            "screenshot_path": str(path),
            "width": w,
            "height": h,
        }


class InspectUIElementsTool(BaseTool):
    """Discovers and inspects interactive controls in a desktop window."""

    name = "inspect_ui_elements"
    description = "Inspects visible UI elements, control types, and bounds of a target window."
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "window_title": {
                "type": "string",
                "description": "Optional substring of window title to inspect.",
            },
            "max_elements": {
                "type": "integer",
                "description": "Maximum number of elements to return (default 50).",
            },
        },
    }

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        arguments = kwargs
        win_title = arguments.get("window_title")
        max_elem = arguments.get("max_elements", 50)
        elements = screen_capturer.detect_elements(win_title, max_elements=max_elem)
        return {
            "success": True,
            "window": win_title,
            "element_count": len(elements),
            "elements": elements,
        }


class FocusWindowTool(BaseTool):
    """Brings an application window to the foreground."""

    name = "focus_window"
    description = "Brings a desktop application window to the foreground by title."
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "title_substr": {
                "type": "string",
                "description": "Substring of window title to focus.",
            }
        },
        "required": ["title_substr"],
    }

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        arguments = kwargs
        title = arguments.get("title_substr", "")
        ok = uia_controller.focus_window(title)
        return {"success": ok, "target_window": title}


class BrowserNavigateTool(BaseTool):
    """Navigates to an allowlisted web domain using an isolated browser profile."""

    name = "browser_navigate"
    description = "Navigates to an allowlisted URL using an isolated Playwright browser profile."
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "URL to navigate to (must be an allowlisted domain).",
            }
        },
        "required": ["url"],
    }

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        arguments = kwargs
        url = arguments.get("url", "")
        return await browser_controller.navigate(url)


class BrowserExtractDataTool(BaseTool):
    """Extracts text or element data from the current browser page."""

    name = "browser_extract"
    description = "Extracts visible text or selector matches from the active browser page."
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "selector": {
                "type": "string",
                "description": "Optional CSS selector to extract matching elements.",
            }
        },
    }

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        arguments = kwargs
        return await browser_controller.extract_data(arguments.get("selector"))


class BrowserInteractTool(BaseTool):
    """Interacts with a web element (clicks or fills form inputs on allowlisted sites)."""

    name = "browser_interact"
    description = (
        "Interacts with an element on an allowlisted webpage. Stops and hands off if "
        "passwords or payment fields are present."
    )
    tier = PermissionTier.T2
    parameters_schema = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["click", "fill"],
                "description": "Interaction action: 'click' or 'fill'.",
            },
            "selector": {
                "type": "string",
                "description": "CSS selector for target element.",
            },
            "text": {
                "type": "string",
                "description": "Text to enter (if action is 'fill').",
            },
        },
        "required": ["action", "selector"],
    }

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        arguments = kwargs
        action = arguments.get("action", "click")
        selector = arguments.get("selector", "")
        text = arguments.get("text", "")

        if action == "click":
            ok = await browser_controller.click(selector)
            return {"success": ok, "action": "click", "selector": selector}
        elif action == "fill":
            ok = await browser_controller.fill(selector, text)
            return {"success": ok, "action": "fill", "selector": selector}
        return {"success": False, "error": f"Unknown action '{action}'"}


class ClickElementTool(BaseTool):
    """Clicks a UI element using the highest-reliability strategy tier."""

    name = "click_element"
    description = "Clicks a button or control via structured UIA or coordinate fallback."
    tier = PermissionTier.T2
    parameters_schema = {
        "type": "object",
        "properties": {
            "target_window": {
                "type": "string",
                "description": "Target window title for UIA control lookup.",
            },
            "name": {
                "type": "string",
                "description": "Name or text of control to click.",
            },
            "auto_id": {
                "type": "string",
                "description": "AutomationId of control to click.",
            },
            "x": {
                "type": "integer",
                "description": "X coordinate for direct mouse click (last resort).",
            },
            "y": {
                "type": "integer",
                "description": "Y coordinate for direct mouse click (last resort).",
            },
        },
    }

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        arguments = kwargs
        win = arguments.get("target_window")
        if win:
            return await computer_use_strategy.execute_action(
                intent="Click UI control",
                target=win,
                action_type="click",
                parameters=arguments,
                preferred_tier=StrategyTier.TIER_2_UIA,
            )
        # Direct input fallback
        x = arguments.get("x", 0)
        y = arguments.get("y", 0)
        return await computer_use_strategy.execute_action(
            intent=f"Click coordinate ({x}, {y})",
            target=None,
            action_type="mouse_click",
            parameters={"x": x, "y": y},
            preferred_tier=StrategyTier.TIER_4_DIRECT_INPUT,
        )


class TypeTextTool(BaseTool):
    """Enters text into an application input field using structured UIA or direct typing."""

    name = "type_text"
    description = "Types text into a focused window, specific control, or active input."
    tier = PermissionTier.T2
    parameters_schema = {
        "type": "object",
        "properties": {
            "text": {
                "type": "string",
                "description": "Text string to enter.",
            },
            "target_window": {
                "type": "string",
                "description": "Optional target window to focus and enter text into.",
            },
            "auto_id": {
                "type": "string",
                "description": "Optional AutomationId of input control.",
            },
        },
        "required": ["text"],
    }

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        arguments = kwargs
        text = arguments.get("text", "")
        win = arguments.get("target_window")
        if win:
            return await computer_use_strategy.execute_action(
                intent="Set text in UI control",
                target=win,
                action_type="set_text",
                parameters=arguments,
                preferred_tier=StrategyTier.TIER_2_UIA,
            )
        return await computer_use_strategy.execute_action(
            intent="Type text",
            target=None,
            action_type="type_text",
            parameters={"text": text},
            preferred_tier=StrategyTier.TIER_4_DIRECT_INPUT,
        )


class CloseWindowTool(BaseTool):
    """Gracefully closes a desktop application window."""

    name = "close_window"
    description = "Closes a desktop application window by title substring."
    tier = PermissionTier.T4
    parameters_schema = {
        "type": "object",
        "properties": {
            "title_substr": {
                "type": "string",
                "description": "Substring of window title to close.",
            }
        },
        "required": ["title_substr"],
    }

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        arguments = kwargs
        title = arguments.get("title_substr", "")
        ok = uia_controller.close_window(title)
        return {"success": ok, "target_window": title}
