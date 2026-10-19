"""Web page change monitoring subsystem ('Watch this page for changes') for Phase 7."""

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from backend.core.logging import get_logger
from backend.research.fetcher import web_fetcher
from backend.storage.database import db_manager

logger = get_logger("research.monitors")


class PageMonitorManager:
    """Tracks and evaluates web page change monitors."""

    async def add_monitor(
        self,
        url: str,
        title: str = "",
        interval_minutes: int = 60,
    ) -> dict[str, Any]:
        """Register a new web page change monitor."""
        # Validate URL via SSRF protections
        web_fetcher.validate_public_url(url)

        # Initial fetch to establish baseline hash
        page_res = await web_fetcher.fetch_page(url)
        initial_text = page_res.get("text", "") if page_res["status"] == "success" else ""
        initial_title = title or page_res.get("title", "") or url
        initial_hash = (
            hashlib.sha256(initial_text.encode("utf-8")).hexdigest() if initial_text else ""
        )
        snippet = initial_text[:200]

        monitor_id = f"mon_{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(UTC).isoformat()

        await db_manager.execute_query(
            """
            INSERT INTO page_monitors
            (id, url, title, last_hash, last_content_snippet,
             check_interval_minutes, last_checked_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                title = excluded.title,
                check_interval_minutes = excluded.check_interval_minutes,
                last_checked_at = excluded.last_checked_at;
            """,
            (
                monitor_id,
                url,
                initial_title,
                initial_hash,
                snippet,
                interval_minutes,
                now_iso,
                now_iso,
            ),
        )

        return {
            "id": monitor_id,
            "url": url,
            "title": initial_title,
            "baseline_hash": initial_hash,
            "check_interval_minutes": interval_minutes,
            "status": "active",
        }

    async def list_monitors(self) -> list[dict[str, Any]]:
        """Return all active page monitors."""
        rows = await db_manager.fetch_all("SELECT * FROM page_monitors ORDER BY created_at DESC;")
        return [dict(r) for r in rows]

    async def delete_monitor(self, monitor_id: str) -> bool:
        """Remove a page change monitor by ID."""
        count = await db_manager.execute_query(
            "DELETE FROM page_monitors WHERE id = ?;", (monitor_id,)
        )
        return count > 0

    async def check_monitor(self, monitor_id: str) -> dict[str, Any]:
        """Fetch target page and evaluate if content has changed since baseline."""
        row = await db_manager.fetch_one("SELECT * FROM page_monitors WHERE id = ?;", (monitor_id,))
        if not row:
            return {"error": f"Monitor '{monitor_id}' not found.", "has_changed": False}

        url = row["url"]
        last_hash = row["last_hash"]

        page_res = await web_fetcher.fetch_page(url)
        if page_res["status"] != "success":
            return {
                "id": monitor_id,
                "url": url,
                "status": "error",
                "error": page_res.get("error", "Failed fetching page for change check."),
                "has_changed": False,
            }

        new_text = page_res.get("text", "")
        new_hash = hashlib.sha256(new_text.encode("utf-8")).hexdigest()
        now_iso = datetime.now(UTC).isoformat()
        has_changed = bool(last_hash and new_hash != last_hash)

        # Update monitor status
        await db_manager.execute_query(
            """
            UPDATE page_monitors
            SET last_hash = ?, last_content_snippet = ?, last_checked_at = ?
            WHERE id = ?;
            """,
            (new_hash, new_text[:200], now_iso, monitor_id),
        )

        return {
            "id": monitor_id,
            "url": url,
            "title": row["title"],
            "has_changed": has_changed,
            "previous_hash": last_hash,
            "current_hash": new_hash,
            "last_checked_at": now_iso,
            "status": "success",
        }

    async def check_all_monitors(self) -> list[dict[str, Any]]:
        """Run checks across all configured page monitors."""
        monitors = await self.list_monitors()
        results: list[dict[str, Any]] = []
        for m in monitors:
            res = await self.check_monitor(m["id"])
            results.append(res)
        return results


page_monitor_manager = PageMonitorManager()
