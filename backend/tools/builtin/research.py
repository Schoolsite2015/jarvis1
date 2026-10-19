"""Phase 7 Tools: Web search with citations, page fetching, deep research, and change monitors."""

from typing import Any

from backend.core.logging import get_logger
from backend.research.fetcher import web_fetcher
from backend.research.monitors import page_monitor_manager
from backend.research.pipeline import research_pipeline
from backend.security.permissions import PermissionTier
from backend.tools.base import BaseTool

logger = get_logger("tools.research")


class WebSearchTool(BaseTool):
    """Searches the public web with numbered citations."""

    name = "web_search"
    description = (
        "Search the public web for real-time information, returning ranked results with citations."
    )
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search query terms.",
            },
            "max_results": {
                "type": "integer",
                "description": "Number of results to retrieve (default: 5, max: 10).",
                "default": 5,
            },
        },
        "required": ["query"],
    }

    async def execute(
        self,
        query: str = "",
        max_results: int = 5,
        **kwargs: Any,
    ) -> dict[str, Any]:
        if not query.strip():
            return {"error": "Search query cannot be empty."}

        clamped = max(1, min(10, max_results))
        return await research_pipeline.quick_answer(query.strip(), max_results=clamped)


class FetchWebPageTool(BaseTool):
    """Fetches public webpage with SSRF and robots.txt defenses."""

    name = "fetch_web_page"
    description = (
        "Fetch and extract readable text from a public web page with SSRF and robots.txt defenses."
    )
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "Full URL to fetch (must be http:// or https://).",
            },
            "max_chars": {
                "type": "integer",
                "description": "Maximum characters of text to extract (default: 5000).",
                "default": 5000,
            },
        },
        "required": ["url"],
    }

    async def execute(
        self,
        url: str = "",
        max_chars: int = 5000,
        **kwargs: Any,
    ) -> dict[str, Any]:
        if not url.strip():
            return {"error": "URL cannot be empty."}

        return await web_fetcher.fetch_page(url.strip(), max_chars=max_chars)


class SummarizePageTool(BaseTool):
    """Summarizes a public web page with key takeaways."""

    name = "summarize_web_page"
    description = "Fetch and generate an executive summary with key takeaways from a public URL."
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "Web page URL to summarize.",
            },
        },
        "required": ["url"],
    }

    async def execute(self, url: str = "", **kwargs: Any) -> dict[str, Any]:
        if not url.strip():
            return {"error": "URL cannot be empty."}

        return await research_pipeline.summarize_page(url.strip())


class YouTubeTranscriptTool(BaseTool):
    """Fetches and summarizes public YouTube video transcripts."""

    name = "summarize_youtube_video"
    description = (
        "Extract public transcript captions from a YouTube video and summarize discussion topics."
    )
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "video_url": {
                "type": "string",
                "description": "YouTube video URL (e.g. https://www.youtube.com/watch?v=...).",
            },
        },
        "required": ["video_url"],
    }

    async def execute(self, video_url: str = "", **kwargs: Any) -> dict[str, Any]:
        if not video_url.strip():
            return {"error": "video_url cannot be empty."}

        return await research_pipeline.summarize_youtube_transcript(video_url.strip())


class DeepResearchTool(BaseTool):
    """Performs multi-step iterative research compiling a structured dossier."""

    name = "deep_research"
    description = "Execute multi-query research and compile a structured Markdown report."
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "topic": {
                "type": "string",
                "description": "Research topic or question.",
            },
            "max_pages": {
                "type": "integer",
                "description": "Maximum web pages to consult (default: 3, max: 6).",
                "default": 3,
            },
            "save_to_folder": {
                "type": "string",
                "description": "Optional allowlisted folder to save report (e.g. user workspace).",
            },
        },
        "required": ["topic"],
    }

    async def execute(
        self,
        topic: str = "",
        max_pages: int = 3,
        save_to_folder: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        if not topic.strip():
            return {"error": "Research topic cannot be empty."}

        clamped = max(1, min(6, max_pages))
        return await research_pipeline.deep_research(
            topic=topic.strip(),
            max_pages=clamped,
            save_to_folder=save_to_folder,
        )


class PageMonitorTool(BaseTool):
    """Monitors web pages for changes ('Watch this page')."""

    name = "page_monitor"
    description = "Manage and check 'watch this page for changes' monitors."
    tier = PermissionTier.T2
    parameters_schema = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["add", "list", "check", "delete"],
                "description": "Action to perform: 'add', 'list', 'check', or 'delete'.",
            },
            "url": {
                "type": "string",
                "description": "Web page URL (for 'add').",
            },
            "title": {
                "type": "string",
                "description": "Friendly label for the monitored page.",
                "default": "",
            },
            "monitor_id": {
                "type": "string",
                "description": "Monitor ID (for 'check' or 'delete').",
            },
            "interval_minutes": {
                "type": "integer",
                "description": "Check frequency in minutes (default: 60).",
                "default": 60,
            },
        },
        "required": ["action"],
    }

    async def dry_run(
        self,
        action: str = "list",
        url: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        return {
            "action": f"page_monitor_{action}",
            "target_url": url,
            "simulated": True,
        }

    async def execute(
        self,
        action: str = "list",
        url: str | None = None,
        title: str = "",
        monitor_id: str | None = None,
        interval_minutes: int = 60,
        **kwargs: Any,
    ) -> dict[str, Any]:
        if action == "add":
            if not url:
                return {"error": "URL is required to add a page monitor."}
            return await page_monitor_manager.add_monitor(
                url=url.strip(),
                title=title.strip(),
                interval_minutes=interval_minutes,
            )

        if action == "list":
            monitors = await page_monitor_manager.list_monitors()
            return {"total_monitors": len(monitors), "monitors": monitors}

        if action == "check":
            if monitor_id:
                return await page_monitor_manager.check_monitor(monitor_id)
            # Check all
            results = await page_monitor_manager.check_all_monitors()
            return {"checked_count": len(results), "results": results}

        if action == "delete":
            if not monitor_id:
                return {"error": "monitor_id is required to delete a monitor."}
            deleted = await page_monitor_manager.delete_monitor(monitor_id)
            return {"monitor_id": monitor_id, "deleted": deleted}

        return {"error": f"Unknown action '{action}'. Valid: add, list, check, delete."}
