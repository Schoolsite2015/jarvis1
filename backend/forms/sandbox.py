"""Script-disabled, network-denied static local form pages for approved rehearsal."""

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar
from urllib.parse import urlsplit

import httpx
from playwright.async_api import Browser, BrowserContext, ElementHandle, Page, Route

from backend.forms.browser import INSPECT_SCRIPT, schema_hash
from backend.forms.schema import normalize_fields
from backend.security.kill_switch import kill_switch
from backend.storage.memories import detect_sensitive_data

T = TypeVar("T")


def local_target(url: str) -> str:
    parsed = urlsplit(url)
    if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or parsed.username or parsed.password
            or not parsed.port or not 1024 <= parsed.port <= 65535 or parsed.query or parsed.fragment
            or len(url) > 300 or detect_sensitive_data(url)):
        raise ValueError("Sandbox handoff requires a query-free http://127.0.0.1 target on a non-privileged port")
    return url


class FormSandbox:
    def __init__(self, stopped: Callable[[], bool]) -> None:
        self.stopped = stopped
        self.context: BrowserContext | None = None
        self.page: Page | None = None
        self.deadline = time.monotonic() + 50
        self.blocked_requests = 0

    def check(self) -> None:
        if kill_switch.is_halted or self.stopped():
            raise ValueError("Sandbox handoff stopped")
        if time.monotonic() >= self.deadline:
            raise ValueError("Sandbox handoff timed out")

    async def step(self, work: Awaitable[T]) -> T:
        task = asyncio.ensure_future(work)
        try:
            while not task.done():
                self.check()
                await asyncio.wait({task}, timeout=0.05)
            return await task
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def load(self, browser: Browser, url: str) -> None:
        local_target(url)

        async def fetch() -> bytes:
            async with httpx.AsyncClient(timeout=5, trust_env=False, follow_redirects=False) as client, client.stream("GET", url, headers={"Accept": "text/html", "Accept-Encoding": "identity"}) as response:
                if response.status_code != 200 or response.headers.get("content-type", "").split(";")[0].strip().lower() != "text/html":
                    raise ValueError("Local target must return static HTML without redirects")
                if response.headers.get("content-encoding", "identity").strip().lower() != "identity":
                    raise ValueError("Compressed targets require manual handling")
                body = bytearray()
                async for chunk in response.aiter_bytes(16_384):
                    self.check()
                    body.extend(chunk)
                    if len(body) > 262_144:
                        raise ValueError("Static target exceeds the 256 KiB sandbox limit")
                return bytes(body)

        body = await self.step(fetch())
        body.decode("utf-8")  # Other encodings require manual handling.
        self.check()
        self.context = await self.step(browser.new_context(java_script_enabled=False, service_workers="block",
            accept_downloads=False, permissions=[], viewport={"width": 1280, "height": 800}))
        served = False

        async def route(request: Route) -> None:
            nonlocal served
            candidate = request.request
            if not served and self.page and candidate.is_navigation_request() and candidate.frame == self.page.main_frame and candidate.method == "GET" and candidate.url == url:
                served = True
                await request.fulfill(status=200, body=body, headers={
                    "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store",
                    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; sandbox allow-same-origin",
                    "Referrer-Policy": "no-referrer",
                })
            else:
                self.blocked_requests += 1
                await request.abort()

        await self.context.route("**/*", route)
        self.page = await self.step(self.context.new_page())
        await self.step(self.page.goto(url, wait_until="domcontentloaded", timeout=8_000))
        if self.page.url != url:
            raise ValueError("Sandbox target changed")

    async def inspect(self, form_index: int, url: str) -> dict[str, Any]:
        self.check()
        if not self.page or self.page.is_closed() or self.page.url != url:
            raise ValueError("Sandbox page unavailable or changed")
        result = await self.step(self.page.evaluate(INSPECT_SCRIPT, form_index))
        if result.get("error"):
            raise ValueError("Sandbox contains protected or unsupported form controls")
        fields = normalize_fields(result["fields"])
        return {"fields": fields, "schema_hash": schema_hash(fields, url + "#form=" + str(form_index))}

    async def control(self, form_index: int, field_id: str) -> ElementHandle:
        self.check()
        if not self.page or not re.fullmatch(r"f\d{1,2}", field_id):
            raise ValueError("Sandbox field unavailable")
        handle = await self.step(self.page.evaluate_handle("([form,field]) => Array.from(document.forms[form].elements).filter(e => ['INPUT','TEXTAREA','SELECT'].includes(e.tagName))[field]", [form_index, int(field_id[1:])]))
        element = handle.as_element()
        if element is None:
            await handle.dispose()
            raise ValueError("Sandbox field unavailable")
        return element

    async def read(self, form_index: int, field_id: str) -> str:
        handle = await self.control(form_index, field_id)
        try:
            value = await self.step(handle.input_value(timeout=2_000))
            if len(value) > 250 or detect_sensitive_data(value):
                raise ValueError("Sandbox field contains private or oversized data; manual handling required")
            return value
        finally:
            await handle.dispose()

    async def write(self, form_index: int, field: dict[str, Any], value: str) -> None:
        handle = await self.control(form_index, field["field_id"])
        try:
            if field["type"] == "select":
                await self.step(handle.select_option(value=value, timeout=2_000))
            else:
                await self.step(handle.fill(value, timeout=2_000))
        finally:
            await handle.dispose()

    async def close(self) -> bool:
        if self.context:
            try:
                await asyncio.wait_for(self.context.close(), timeout=3)
            except Exception:
                return False
        self.context = None
        self.page = None
        return True
