"""Playwright browser automation with isolated profile, domain allowlist, and auth handoff.

Enforces strict security boundaries:
1. Dedicated isolated browser profile in data/browser_profile/
   (zero access to user cookies/passwords).
2. Allowlisted domains only; non-allowlisted domains are rejected.
3. Sensitive field detection: immediately halts and hands control to user when password,
   credit card, CAPTCHA, or 2FA fields appear. Never stores or bypasses authentication.
"""

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.async_api import Browser, BrowserContext, Page, async_playwright

from backend.core.config import get_settings
from backend.core.events import Event, event_bus
from backend.core.logging import get_logger
from backend.security.kill_switch import kill_switch_manager
from backend.security.private_mode import browser_shield

logger = get_logger("computer_use.browser")

DEFAULT_PROFILE_DIR = get_settings().paths.data_dir / "browser_profile"
DEFAULT_ALLOWLIST = {
    "localhost",
    "127.0.0.1",
    "wikipedia.org",
    "python.org",
    "github.com",
    "duckduckgo.com",
    "example.com",
    "news.ycombinator.com",
}


class HandoffRequiredError(Exception):
    """Raised when sensitive fields (passwords, CAPTCHAs, payments) require human handoff."""


class BrowserController:
    """Controls isolated Playwright browser sessions under strict security constraints."""

    def __init__(
        self,
        profile_dir: Path = DEFAULT_PROFILE_DIR,
        allowlist: set[str] | None = None,
        headless: bool = True,
    ) -> None:
        self.profile_dir = profile_dir
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self.allowlist = set(allowlist) if allowlist else set(DEFAULT_ALLOWLIST)
        self.headless = headless
        self._pw: Any = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None

    async def launch_form_browser(self) -> tuple[Browser, BrowserContext]:
        """Owned, nonpersistent live-form context; no inherited profile or stealth flags.

        Called only by the private form service after its exact task approval. The
        caller owns network restrictions, the durable display claim and cleanup.
        Generic decorated browser methods retain their existing private shield.
        """
        if kill_switch_manager.is_halted:
            raise RuntimeError("Emergency stop active")
        if self._pw is None:
            self._pw = await async_playwright().start()
        browser = await self._pw.chromium.launch(headless=self.headless)
        try:
            context = await browser.new_context(accept_downloads=False, service_workers="block", permissions=[], viewport={"width": 1280, "height": 900})
            return browser, context
        except BaseException:
            await browser.close()
            raise

    def is_domain_allowlisted(self, url: str) -> bool:
        """Verify whether target URL domain is in the authorized allowlist."""
        try:
            parsed = urlparse(url)
            hostname = (parsed.hostname or "").lower()
            if not hostname:
                return False
            for allowed in self.allowlist:
                allowed_clean = allowed.lower()
                if hostname == allowed_clean or hostname.endswith(f".{allowed_clean}"):
                    return True
            return False
        except Exception:
            return False

    async def _ensure_browser(self) -> Page:
        """Initialize Playwright with dedicated persistent context."""
        if kill_switch_manager.is_halted:
            raise RuntimeError("Cannot start browser: Kill switch active.")

        if self._page and not self._page.is_closed():
            try:
                _ = self._page.url
                return self._page
            except Exception:
                await self.close()

        if self._pw is None:
            self._pw = await async_playwright().start()

        if self._context is None:
            self._context = await self._pw.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir.resolve()),
                headless=self.headless,
                viewport={"width": 1280, "height": 800},
                args=["--disable-blink-features=AutomationControlled"],
            )

        pages = self._context.pages
        self._page = pages[0] if pages else await self._context.new_page()
        return self._page

    async def check_sensitive_elements(self, page: Page) -> tuple[bool, str]:
        """Scan DOM for password fields, payment forms, 2FA, or CAPTCHA elements."""
        try:
            # 1. Password input detection
            has_password = await page.locator('input[type="password"]').count() > 0
            if has_password:
                return True, "Password input field detected."

            # 2. CAPTCHA detection
            captcha_selectors = [
                'iframe[src*="recaptcha"]',
                'iframe[src*="hcaptcha"]',
                'iframe[src*="turnstile"]',
                ".g-recaptcha",
                ".h-captcha",
                "#cf-turnstile",
            ]
            for sel in captcha_selectors:
                if await page.locator(sel).count() > 0:
                    return True, f"CAPTCHA element detected ({sel})."

            # 3. Credit card / payment detection
            html_sample = (await page.content())[:20000].lower()
            if re.search(r'name=["\'](cvv|cardnumber|cc_number|cvc|exp_date)["\']', html_sample):
                return True, "Payment / credit card form detected."

            # 4. 2FA / OTP keywords in forms
            if re.search(r'name=["\'](otp|totp|2fa_code|two_factor)["\']', html_sample):
                return True, "Two-factor authentication (2FA) prompt detected."

        except Exception as e:
            logger.warning("DOM sensitivity scan encountered error: %s", e)

        return False, ""

    @browser_shield
    async def navigate(self, url: str) -> dict[str, Any]:
        """Navigate to URL after validating against domain allowlist."""
        if kill_switch_manager.is_halted:
            return {"success": False, "error": "Kill switch halted."}

        if not self.is_domain_allowlisted(url):
            logger.warning("Domain access denied for URL: %s", url)
            return {
                "success": False,
                "error": (
                    f"Domain for '{url}' is not in the allowlist. "
                    "Only approved domains can be automated."
                ),
                "allowlisted": False,
            }

        page = await self._ensure_browser()
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)

        # Check for sensitive login/payment fields
        is_sensitive, reason = await self.check_sensitive_elements(page)
        if is_sensitive:
            await event_bus.publish(
                Event(
                    name="computer_use:handoff_required",
                    payload={"url": url, "reason": reason},
                )
            )
            logger.warning("Sensitive input detected on %s: %s. Handing off to user.", url, reason)
            return {
                "success": False,
                "handoff_required": True,
                "reason": reason,
                "url": url,
                "message": (
                    f"Authentication/sensitive element detected: {reason} Handing control to user."
                ),
            }

        title = await page.title()
        return {
            "success": True,
            "url": page.url,
            "title": title,
            "allowlisted": True,
        }

    @browser_shield
    async def extract_data(self, selector: str | None = None) -> dict[str, Any]:
        """Extract visible text content or matching elements from the current page."""
        page = await self._ensure_browser()
        if selector:
            elements = await page.locator(selector).all_inner_texts()
            return {"success": True, "count": len(elements), "data": elements}

        text = await page.locator("body").inner_text()
        return {
            "success": True,
            "title": await page.title(),
            "url": page.url,
            "text_sample": text[:3000],
            "total_chars": len(text),
        }

    @browser_shield
    async def click(self, selector: str) -> bool:
        """Click an element on the page, halting if sensitive inputs are present."""
        if kill_switch_manager.is_halted:
            return False

        page = await self._ensure_browser()
        is_sensitive, reason = await self.check_sensitive_elements(page)
        if is_sensitive:
            raise HandoffRequiredError(f"Cannot click: {reason}")

        await page.click(selector, timeout=10000)
        return True

    @browser_shield
    async def fill(self, selector: str, text: str) -> bool:
        """Fill an input field on the page, halting if sensitive inputs are present."""
        if kill_switch_manager.is_halted:
            return False

        page = await self._ensure_browser()
        is_sensitive, reason = await self.check_sensitive_elements(page)
        if is_sensitive:
            raise HandoffRequiredError(f"Cannot fill input: {reason}")

        await page.fill(selector, text, timeout=10000)
        return True

    @browser_shield
    async def capture_screenshot(self, target_path: Path) -> Path:
        """Capture screenshot of the active browser viewport."""
        page = await self._ensure_browser()
        target_path.parent.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=str(target_path.resolve()))
        return target_path

    async def close(self) -> None:
        """Gracefully terminate Playwright browser session."""
        try:
            if self._page and not self._page.is_closed():
                await self._page.close()
        except Exception:
            pass
        try:
            if self._context:
                await self._context.close()
        except Exception:
            pass
        try:
            if self._pw:
                await self._pw.stop()
        except Exception:
            pass
        self._page = None
        self._context = None
        self._pw = None
        logger.info("Browser session closed cleanly.")


browser_controller = BrowserController()
