"""Safe, SSRF-hardened, robots.txt-compliant web page fetcher for Phase 7."""

import ipaddress
import socket
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
from backend.core.logging import get_logger
from backend.tools.allowlist import SecurityValidationError
from bs4 import BeautifulSoup

logger = get_logger("research.fetcher")

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 JARVIS-Assistant/1.0"


class WebFetcher:
    """Safe web content extractor with SSRF and robots.txt validation."""

    def __init__(self, timeout_sec: float = 10.0) -> None:
        self.timeout_sec = timeout_sec
        self._robots_cache: dict[str, RobotFileParser] = {}

    @staticmethod
    def validate_public_url(url: str) -> str:
        """Validate URL scheme and ensure IP is public (SSRF protection)."""
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            raise SecurityValidationError(
                f"Invalid URL scheme '{parsed.scheme}'. Only 'http' and 'https' are allowed."
            )

        hostname = parsed.hostname
        if not hostname:
            raise SecurityValidationError("Invalid URL: Missing hostname.")

        # Resolve IP to verify it is not internal or loopback (SSRF protection)
        try:
            addr_info = socket.getaddrinfo(hostname, None)
            ip_str = addr_info[0][4][0]
            ip_obj = ipaddress.ip_address(ip_str)

            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_reserved
                or ip_obj.is_multicast
            ):
                raise SecurityValidationError(
                    f"Access to private/internal IP address '{ip_str}' is strictly blocked."
                )
        except socket.gaierror as e:
            raise SecurityValidationError(f"Could not resolve hostname '{hostname}': {e}") from e

        return url

    async def _check_robots_txt(self, url: str) -> bool:
        """Check if target URL is allowed by robots.txt."""
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        robots_url = f"{base}/robots.txt"

        rp = self._robots_cache.get(base)
        if rp is None:
            rp = RobotFileParser()
            try:
                async with httpx.AsyncClient(timeout=4.0, verify=True) as client:
                    resp = await client.get(robots_url, headers={"User-Agent": USER_AGENT})
                    if resp.status_code == 200:
                        rp.parse(resp.text.splitlines())
                    else:
                        rp.parse(["User-agent: *", "Allow: /"])
            except Exception:
                rp.parse(["User-agent: *", "Allow: /"])
            self._robots_cache[base] = rp

        return rp.can_fetch(USER_AGENT, url)

    async def fetch_page(self, url: str, max_chars: int = 6000) -> dict[str, Any]:
        """Fetch and extract readable text from a public web page."""
        # 1. SSRF validation
        self.validate_public_url(url)

        # 2. robots.txt adherence
        allowed = await self._check_robots_txt(url)
        if not allowed:
            logger.info("Access disallowed by robots.txt: %s", url)
            return {
                "status": "disallowed",
                "url": url,
                "error": "Access disallowed by website robots.txt policy.",
                "title": "",
                "text": "",
            }

        # 3. Safe HTTP request
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_sec,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT},
            ) as client:
                resp = await client.get(url)

                if resp.status_code in {401, 403}:
                    return {
                        "status": "blocked",
                        "url": url,
                        "error": (
                            f"HTTP {resp.status_code}: Access denied or paywall/login required."
                        ),
                        "title": "",
                        "text": "",
                    }

                if resp.status_code == 404:
                    return {
                        "status": "not_found",
                        "url": url,
                        "error": "HTTP 404: Web page not found.",
                        "title": "",
                        "text": "",
                    }

                if resp.status_code >= 400:
                    return {
                        "status": "error",
                        "url": url,
                        "error": f"HTTP {resp.status_code} error response from server.",
                        "title": "",
                        "text": "",
                    }

                html_content = resp.text

        except httpx.TimeoutException:
            return {
                "status": "timeout",
                "url": url,
                "error": f"Request timed out after {self.timeout_sec}s.",
                "title": "",
                "text": "",
            }
        except Exception as e:
            return {
                "status": "failed",
                "url": url,
                "error": f"Network request failed: {e}",
                "title": "",
                "text": "",
            }

        # 4. Clean extraction
        soup = BeautifulSoup(html_content, "html.parser")

        # Strip clutter tags
        for element in soup(["script", "style", "nav", "footer", "header", "noscript", "svg"]):
            element.decompose()

        title = soup.title.string.strip() if soup.title and soup.title.string else ""

        # Extract text blocks
        text = soup.get_text(separator="\n", strip=True)
        # Collapse multiple blank lines
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        clean_text = "\n".join(lines)

        was_truncated = len(clean_text) > max_chars
        bounded_text = clean_text[:max_chars] if was_truncated else clean_text

        return {
            "status": "success",
            "url": str(resp.url),
            "title": title,
            "text": bounded_text,
            "total_chars": len(clean_text),
            "was_truncated": was_truncated,
        }


web_fetcher = WebFetcher()
