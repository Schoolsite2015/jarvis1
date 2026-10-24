"""Browser automation adapter for JARVIS Desktop Operator.

Provides secure argument-vector browser launching for allowlisted system browsers (Chrome/Edge/Brave)
and an isolated headed Chromium instance ('JARVIS Browser') with automated YouTube playback
and strict safety boundaries (halting immediately on login, captcha, or payment).
"""

import asyncio
import contextlib
import os
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any

from backend.core.logging import get_logger
from backend.tools.allowlist import SecurityValidationError, allowlist_manager

logger = get_logger("operator.browser")

# Safety keywords and selectors indicating authentication, verification, or financial barriers
SENSITIVE_URL_KEYWORDS = [
    "accounts.google.com",
    "login",
    "signin",
    "sign-in",
    "log-in",
    "auth",
    "checkpoint",
    "challenge",
    "captcha",
    "recaptcha",
    "hcaptcha",
    "checkout",
    "payment",
    "pay.",
    "stripe.com",
    "paypal.com",
    "billing",
]

SENSITIVE_SELECTORS = [
    'input[type="password"]',
    'iframe[src*="recaptcha"]',
    'iframe[src*="hcaptcha"]',
    'iframe[src*="turnstile"]',
    ".g-recaptcha",
    "#captcha",
    "#recaptcha",
    'form[action*="login"]',
    'form[action*="signin"]',
    '[data-testid="stripe-payment-element"]',
]


class BrowserSafetyError(RuntimeError):
    """Raised when automation encounters a sensitive boundary (login, captcha, payment)."""

    pass


class JarvisBrowserAdapter:
    """Manages system browser URLs and isolated JARVIS Browser Chromium sessions."""

    def __init__(self) -> None:
        self.profile_dir = Path.home() / ".jarvis" / "browser_profile"
        self.profile_dir.mkdir(parents=True, exist_ok=True)

    def open_system_browser_url(self, url: str, browser: str = "chrome") -> dict[str, Any]:
        """Launch a validated URL in an allowlisted system browser using explicit argument vectors."""
        # 1. Validate URL scheme and format
        clean_url = allowlist_manager.validate_url(url.strip())

        # 2. Validate domain against security allowlist
        parsed = urllib.parse.urlparse(clean_url)
        domain = parsed.hostname or ""
        allowed_domains = allowlist_manager.allowlisted_domains

        # Check domain allowlist (e.g. youtube.com, google.com, github.com)
        matched = False
        for allowed in allowed_domains:
            if domain == allowed or domain.endswith("." + allowed):
                matched = True
                break
        if not matched:
            raise SecurityValidationError(
                f"Domain '{domain}' is not in the approved domain allowlist. "
                f"Allowed domains: {', '.join(sorted(allowed_domains))}"
            )

        # 3. Validate executable binary (Chrome, Edge, Brave)
        canonical_browser = browser.lower().strip()
        if canonical_browser in ("default", "web"):
            canonical_browser = "chrome"
        exe_path = allowlist_manager.validate_executable(canonical_browser)

        # 4. Launch strictly using argument vectors (NO shell=True)
        cmd = [exe_path, clean_url]
        logger.info("Launching browser with argument vector: %s", cmd)
        proc = subprocess.Popen(cmd)

        return {
            "launched": True,
            "browser": canonical_browser,
            "url": clean_url,
            "executable": exe_path,
            "pid": proc.pid,
        }

    def web_search(
        self,
        query: str,
        search_engine: str = "google",
        browser: str = "chrome",
    ) -> dict[str, Any]:
        """Construct a validated search engine query URL and launch in system browser."""
        clean_query = query.strip()
        encoded = urllib.parse.quote(clean_query)

        engine = search_engine.lower().strip()
        if engine == "duckduckgo":
            url = f"https://duckduckgo.com/?q={encoded}"
        elif engine == "bing":
            url = f"https://www.bing.com/search?q={encoded}"
        else:
            url = f"https://www.google.com/search?q={encoded}"

        return self.open_system_browser_url(url, browser=browser)

    def check_safety_boundaries(self, page: Any) -> str | None:
        """Inspect active page URL, title, and DOM for login, captcha, or payment barriers."""
        current_url = (page.url or "").lower()
        for kw in SENSITIVE_URL_KEYWORDS:
            if kw in current_url:
                return f"URL matched sensitive keyword '{kw}': {current_url}"

        title = (page.title() or "").lower()
        for kw in ("sign in", "log in", "captcha", "security check", "checkout", "payment"):
            if kw in title:
                return f"Page title indicates sensitive screen: '{title}'"

        for sel in SENSITIVE_SELECTORS:
            try:
                el = page.query_selector(sel)
                if el and el.is_visible():
                    return f"DOM element matching sensitive barrier selector found: '{sel}'"
            except Exception:
                continue

        return None

    def open_jarvis_browser_url(
        self,
        url: str,
        headless: bool = False,
        screenshot_path: Path | None = None,
    ) -> dict[str, Any]:
        """Launch a validated URL inside the isolated sandboxed JARVIS Browser profile."""
        from playwright.sync_api import sync_playwright

        clean_url = allowlist_manager.validate_url(url.strip())
        parsed = urllib.parse.urlparse(clean_url)
        domain = parsed.hostname or ""
        allowed_domains = allowlist_manager.allowlisted_domains

        matched = False
        for allowed in allowed_domains:
            if domain == allowed or domain.endswith("." + allowed):
                matched = True
                break
        if not matched:
            raise SecurityValidationError(
                f"Domain '{domain}' is not in the approved domain allowlist. "
                f"Allowed domains: {', '.join(sorted(allowed_domains))}"
            )

        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir),
                headless=headless,
                args=[
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--disable-blink-features=AutomationControlled",
                ],
            )
            page = context.pages[0] if context.pages else context.new_page()
            try:
                page.goto(clean_url, wait_until="domcontentloaded", timeout=30000)
                violation = self.check_safety_boundaries(page)
                if screenshot_path:
                    screenshot_path.parent.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(screenshot_path))

                if violation:
                    logger.warning("JARVIS Browser safety boundary halted navigation: %s", violation)
                    return {
                        "status": "safety_stopped",
                        "reason": violation,
                        "url": page.url,
                        "browser": "JARVIS Browser (Sandboxed Profile)",
                    }

                return {
                    "status": "opened",
                    "url": page.url,
                    "title": page.title(),
                    "browser": "JARVIS Browser (Sandboxed Profile)",
                }
            finally:
                context.close()

    def search_and_play_youtube_sync(
        self,
        query: str,
        open_first: bool = True,
        headless: bool = False,
        screenshot_path: Path | None = None,
    ) -> dict[str, Any]:
        """Execute YouTube search and play first video in isolated headed JARVIS Browser."""
        from playwright.sync_api import sync_playwright

        clean_query = query.strip()
        encoded = urllib.parse.quote(clean_query)
        search_url = f"https://www.youtube.com/results?search_query={encoded}"

        # Allow test overrides via environment
        if os.environ.get("JARVIS_TEST_MODE") == "1":
            headless = True

        logger.info(
            "Opening JARVIS Browser for YouTube: query='%s', headless=%s", clean_query, headless
        )

        with sync_playwright() as p:
            # Separate isolated profile: never touches user's personal browser data
            launch_args = [
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-blink-features=AutomationControlled",
            ]
            if not headless:
                launch_args.append("--app=about:blank")

            context = p.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir),
                headless=headless,
                args=launch_args,
            )
            page = context.pages[0] if context.pages else context.new_page()

            try:
                # 1. Navigate to YouTube search
                page.goto(search_url, wait_until="domcontentloaded", timeout=30000)

                # 2. Safety boundary check
                violation = self.check_safety_boundaries(page)
                if violation:
                    logger.warning("JARVIS Browser safety stop: %s", violation)
                    if screenshot_path:
                        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=str(screenshot_path))
                    return {
                        "status": "safety_stopped",
                        "reason": f"Protected boundary detected: {violation}",
                        "url": page.url,
                    }

                # 3. Dismiss cookie dialogs if present
                for btn_text in ["Accept all", "Reject all", "I agree", "Accept"]:
                    with contextlib.suppress(Exception):
                        btn = page.query_selector(f'button:has-text("{btn_text}")')
                        if btn and btn.is_visible():
                            btn.click(timeout=2000)
                            page.wait_for_timeout(1000)
                            break

                # 4. Find first video result
                # YouTube video link selector: a#video-title
                video_el = page.wait_for_selector(
                    "ytd-video-renderer a#video-title, a#video-title",
                    timeout=15000,
                    state="visible",
                )

                if not video_el:
                    if screenshot_path:
                        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=str(screenshot_path))
                    return {
                        "status": "no_results_found",
                        "query": clean_query,
                        "url": page.url,
                    }

                video_title = video_el.text_content() or "YouTube Video"
                video_href = video_el.get_attribute("href") or ""

                if open_first and video_href:
                    # Navigate to the video page
                    video_url = urllib.parse.urljoin("https://www.youtube.com", video_href)
                    page.goto(video_url, wait_until="domcontentloaded", timeout=30000)

                    # Post-navigation safety boundary check
                    post_violation = self.check_safety_boundaries(page)
                    if post_violation:
                        if screenshot_path:
                            screenshot_path.parent.mkdir(parents=True, exist_ok=True)
                            page.screenshot(path=str(screenshot_path))
                        return {
                            "status": "safety_stopped",
                            "reason": f"Protected boundary on video page: {post_violation}",
                            "url": page.url,
                        }

                    # Wait for video player
                    with contextlib.suppress(Exception):
                        page.wait_for_selector(".html5-video-player, #movie_player", timeout=8000)

                    if screenshot_path:
                        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=str(screenshot_path))

                    return {
                        "status": "playing",
                        "query": clean_query,
                        "video_title": video_title.strip(),
                        "video_url": page.url,
                        "browser": "JARVIS Browser (Chromium)",
                    }

                if screenshot_path:
                    screenshot_path.parent.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(screenshot_path))

                return {
                    "status": "search_results_ready",
                    "query": clean_query,
                    "first_video_title": video_title.strip(),
                    "first_video_url": urllib.parse.urljoin("https://www.youtube.com", video_href),
                }

            finally:
                # In headless test mode close context; in live mode, leave the player open unless configured
                if headless:
                    context.close()

    async def open_jarvis_browser_url_async(
        self,
        url: str,
        headless: bool = False,
        screenshot_path: Path | None = None,
    ) -> dict[str, Any]:
        """Asynchronous wrapper for open_jarvis_browser_url."""
        return await asyncio.to_thread(
            self.open_jarvis_browser_url,
            url,
            headless,
            screenshot_path,
        )

    async def search_and_play_youtube(
        self,
        query: str,
        open_first: bool = True,
        headless: bool = False,
        screenshot_path: Path | None = None,
    ) -> dict[str, Any]:
        """Asynchronous wrapper for search_and_play_youtube_sync."""
        return await asyncio.to_thread(
            self.search_and_play_youtube_sync,
            query,
            open_first,
            headless,
            screenshot_path,
        )


jarvis_browser_adapter = JarvisBrowserAdapter()
