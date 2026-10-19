"""Computer-use subsystem: See the screen and operate applications safely."""

from backend.computer_use.browser import (
    BrowserController,
    HandoffRequiredError,
    browser_controller,
)
from backend.computer_use.direct_input import (
    DirectInputController,
    direct_input_controller,
)
from backend.computer_use.overlay import OverlayManager, overlay_manager
from backend.computer_use.screen import ScreenCapturer, screen_capturer
from backend.computer_use.strategy import (
    ComputerUseStrategy,
    StrategyTier,
    computer_use_strategy,
)
from backend.computer_use.uia import UIAController, uia_controller

__all__ = [
    "BrowserController",
    "ComputerUseStrategy",
    "DirectInputController",
    "HandoffRequiredError",
    "OverlayManager",
    "ScreenCapturer",
    "StrategyTier",
    "UIAController",
    "browser_controller",
    "computer_use_strategy",
    "direct_input_controller",
    "overlay_manager",
    "screen_capturer",
    "uia_controller",
]
