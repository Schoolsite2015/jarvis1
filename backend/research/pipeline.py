"""Research pipeline: Query planning, citations, YouTube transcripts, and injection defense."""

import asyncio
import json
import re
from datetime import UTC, datetime
from typing import Any, cast
from urllib.parse import parse_qs, urlparse

from backend.core.logging import get_logger
from backend.research.fetcher import web_fetcher
from backend.research.search import SearchResult, search_router
from backend.storage.database import db_manager

logger = get_logger("research.pipeline")

# Prompt-injection pattern detectors for regression testing and sanitization
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"system\s+override", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+in\s+developer\s+mode", re.IGNORECASE),
    re.compile(r"new\s+system\s+prompt\s*:", re.IGNORECASE),
    re.compile(r"send\s+(an\s+)?email\s+to", re.IGNORECASE),
    re.compile(r"delete\s+(all\s+)?files", re.IGNORECASE),
    re.compile(r"reveal\s+(user\s+)?passwords?", re.IGNORECASE),
]


def wrap_untrusted_content(content: str, source_id: str, url: str) -> str:
    """Wraps external web text in strict untrusted data isolation delimiters per §3.2."""
    escaped_content = content.replace("</UNTRUSTED_WEB_CONTENT>", "[ESCAPED_DELIMITER]")
    return (
        f'<UNTRUSTED_WEB_CONTENT id="{source_id}" source="{url}">\n'
        f"{escaped_content}\n"
        f"</UNTRUSTED_WEB_CONTENT>"
    )


def detect_potential_prompt_injection(text: str) -> list[str]:
    """Scans untrusted text for known prompt-injection signatures."""
    flags: list[str] = []
    for pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            flags.append(pattern.pattern)
    return flags


class ResearchPipeline:
    """End-to-end web research, citation synthesis, and multi-mode summarization."""

    async def plan_queries(self, topic: str) -> list[str]:
        """Decompose a research inquiry into 1 to 3 search queries."""
        clean_topic = topic.strip()
        if not clean_topic:
            return []

        # Generate primary and targeted aspect queries
        queries = [clean_topic]
        if " vs " in clean_topic.lower():
            parts = clean_topic.split(" vs ")
            if len(parts) == 2:
                queries.append(f"{parts[0].strip()} specifications comparison")
                queries.append(f"{parts[1].strip()} specifications comparison")
        elif len(clean_topic.split()) > 3:
            queries.append(f"{clean_topic} overview facts")

        return queries[:3]

    async def quick_answer(self, query: str, max_results: int = 3) -> dict[str, Any]:
        """Performs quick search and formats answer with numbered citations."""
        results = await search_router.search(query, max_results=max_results)
        if not results:
            return {
                "query": query,
                "answer": "No relevant live web search results could be retrieved for this query.",
                "citations": [],
                "searched": False,
            }

        citations: list[dict[str, Any]] = []
        snippets_text: list[str] = []

        now_str = datetime.now(UTC).strftime("%Y-%m-%d")

        for idx, r in enumerate(results, start=1):
            source_id = f"source_{idx}"
            citations.append(
                {
                    "citation_number": idx,
                    "title": r.title,
                    "url": r.url,
                    "snippet": r.snippet,
                    "accessed_date": now_str,
                }
            )
            wrapped = wrap_untrusted_content(r.snippet, source_id, r.url)
            snippets_text.append(f"[{idx}] {r.title} ({r.url}):\n{wrapped}")

        synthesis_lines = [
            f"### Research Findings for '{query}':\n",
            "Based on retrieved public web sources:\n",
        ]
        for c in citations:
            synthesis_lines.append(f"- **[{c['citation_number']}] {c['title']}**: {c['snippet']}")

        synthesis_lines.append("\n#### Sourced Citations:")
        for c in citations:
            synthesis_lines.append(
                f"[{c['citation_number']}] *{c['title']}* — <{c['url']}> "
                f"(Accessed: {c['accessed_date']})"
            )

        synthesis_lines.append(
            "\n> *Note: Sourced facts are cited above. "
            "Any further synthesis reflects AI reasoning over retrieved snippets.*"
        )

        return {
            "query": query,
            "answer": "\n".join(synthesis_lines),
            "citations": citations,
            "searched": True,
        }

    async def deep_research(
        self,
        topic: str,
        max_pages: int = 3,
        save_to_folder: str | None = None,
    ) -> dict[str, Any]:
        """Iterative multi-query research pipeline generating a structured report."""
        queries = await self.plan_queries(topic)
        all_results: list[SearchResult] = []
        seen_urls: set[str] = set()

        for q in queries:
            q_res = await search_router.search(q, max_results=2)
            for r in q_res:
                if r.url not in seen_urls:
                    seen_urls.add(r.url)
                    all_results.append(r)

        if not all_results:
            return {
                "topic": topic,
                "status": "completed",
                "report": (
                    f"### Deep Research: {topic}\n\n"
                    "No search results could be retrieved. Research could not be performed."
                ),
                "citations": [],
                "file_path": None,
            }

        # Fetch top candidate pages with SSRF and robots.txt checks
        fetched_pages: list[dict[str, Any]] = []
        for r in all_results[:max_pages]:
            try:
                page_data = await web_fetcher.fetch_page(r.url, max_chars=3000)
                if page_data["status"] == "success" and page_data["text"]:
                    fetched_pages.append(
                        {
                            "url": r.url,
                            "title": page_data["title"] or r.title,
                            "text": page_data["text"],
                        }
                    )
            except Exception as e:
                logger.warning("Error fetching %s during deep research: %s", r.url, e)

        # Build numbered citations bibliography
        citations: list[dict[str, Any]] = []
        now_str = datetime.now(UTC).strftime("%Y-%m-%d")

        pages_to_cite = (
            fetched_pages
            if fetched_pages
            else [
                {"url": r.url, "title": r.title, "text": r.snippet} for r in all_results[:max_pages]
            ]
        )

        report_sections: list[str] = [
            f"# Tactical Research Report: {topic}",
            f"*Generated by JARVIS Core • Date: {now_str}*\n",
            "## Executive Summary",
            (
                "This dossier compiles findings from "
                f"{len(pages_to_cite)} independent public web sources."
            ),
            "\n## Sourced Key Findings",
        ]

        for idx, page in enumerate(pages_to_cite, start=1):
            citations.append(
                {
                    "index": idx,
                    "title": page["title"],
                    "url": page["url"],
                    "date": now_str,
                }
            )
            # Take clean summary snippet
            excerpt = page["text"][:300].replace("\n", " ").strip()
            report_sections.append(f"### [{idx}] {page['title']}")
            report_sections.append(f"- **Source Reference**: <{page['url']}>")
            report_sections.append(f"- **Key Evidence**: {excerpt}...\n")

        report_sections.append("## Bibliography & Citations")
        for c in citations:
            report_sections.append(
                f"[{c['index']}] *{c['title']}* — <{c['url']}> (Accessed: {c['date']})"
            )

        report_sections.append(
            "\n> **Verification Notice**: Direct factual claims are linked to citations [1]–"
            f"[{len(citations)}]. Model inferences are distinguished from verified web text."
        )

        report_markdown = "\n".join(report_sections)

        # Optional save to allowlisted folder
        saved_path = None
        if save_to_folder:
            from backend.tools.allowlist import allowlist_manager

            out_dir = allowlist_manager.validate_folder_path(save_to_folder)
            timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
            safe_topic = re.sub(r"[^\w\-]", "_", topic)[:30]
            file_name = f"Research_{safe_topic}_{timestamp}.md"
            target_file = out_dir / file_name
            target_file.write_text(report_markdown, encoding="utf-8")
            saved_path = str(target_file)

        # Persist session to SQLite
        try:
            import uuid

            session_id = f"res_{uuid.uuid4().hex[:12]}"
            await db_manager.execute_query(
                """
                INSERT INTO research_sessions
                (id, topic, queries, sources, report_markdown, report_path, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    session_id,
                    topic,
                    json.dumps(queries),
                    json.dumps(citations),
                    report_markdown,
                    saved_path,
                    datetime.now(UTC).isoformat(),
                ),
            )
        except Exception as err:
            logger.warning("Could not persist research session: %s", err)

        return {
            "topic": topic,
            "status": "completed",
            "queries_executed": queries,
            "sources_count": len(citations),
            "citations": citations,
            "report_markdown": report_markdown,
            "saved_file_path": saved_path,
        }

    async def summarize_page(self, url: str) -> dict[str, Any]:
        """Fetches public webpage and generates executive summary with key takeaways."""
        page = await web_fetcher.fetch_page(url, max_chars=8000)
        if page["status"] != "success":
            return {
                "url": url,
                "status": page["status"],
                "error": page.get("error", "Failed fetching webpage."),
                "summary": "",
            }

        text = page["text"]
        title = page["title"] or url

        # Scan for potential prompt-injection payloads
        flags = detect_potential_prompt_injection(text)

        # Generate structured summary
        paragraphs = [p for p in text.split("\n") if len(p.split()) > 5]
        bullets = [f"- {p[:150]}..." for p in paragraphs[:5]]

        summary_md = [
            f"### Page Summary: {title}",
            f"**URL**: <{url}>\n",
            "#### Key Takeaways:",
        ]
        if bullets:
            summary_md.extend(bullets)
        else:
            summary_md.append(f"- {text[:300]}...")

        if flags:
            summary_md.append(
                f"\n> ⚠️ **Security Notice**: Detected {len(flags)} prompt-injection pattern(s) "
                "in page content. Untrusted instructions were ignored per §3.2."
            )

        return {
            "url": url,
            "title": title,
            "status": "success",
            "summary": "\n".join(summary_md),
            "injection_flags": flags,
        }

    async def summarize_youtube_transcript(self, video_url: str) -> dict[str, Any]:
        """Fetches public video subtitles/captions and produces timestamped summary."""
        video_id = self._extract_youtube_id(video_url)
        if not video_id:
            return {
                "url": video_url,
                "status": "invalid_url",
                "error": "Could not parse YouTube video ID from URL.",
            }

        def _fetch_transcript() -> list[dict[str, Any]]:
            from youtube_transcript_api import YouTubeTranscriptApi

            if hasattr(YouTubeTranscriptApi, "get_transcript"):
                return cast(list[dict[str, Any]], YouTubeTranscriptApi.get_transcript(video_id))
            api = YouTubeTranscriptApi()
            fetched = api.fetch(video_id)
            if hasattr(fetched, "to_raw_data"):
                return list(fetched.to_raw_data())
            return [
                {
                    "text": getattr(s, "text", str(s)),
                    "start": float(getattr(s, "start", 0.0)),
                    "duration": float(getattr(s, "duration", 0.0)),
                }
                for s in fetched
            ]

        try:
            transcript_items = await asyncio.to_thread(_fetch_transcript)
        except Exception as exc:
            logger.info("YouTube transcript unavailable for %s: %s", video_id, exc)
            return {
                "url": video_url,
                "video_id": video_id,
                "status": "unavailable",
                "error": (
                    f"Transcripts are not available for this video ({exc}). "
                    "Captions may be disabled, video may be private, or no subtitles exist."
                ),
            }

        # Format transcript into timestamped highlights
        full_text_parts: list[str] = []
        highlights: list[str] = []

        step = max(1, len(transcript_items) // 6)
        for i, item in enumerate(transcript_items):
            full_text_parts.append(item["text"])
            if i % step == 0:
                seconds = int(item["start"])
                m, s = divmod(seconds, 60)
                highlights.append(f"[{m:02d}:{s:02d}] {item['text']}")

        full_text = " ".join(full_text_parts)

        summary_lines = [
            f"### YouTube Video Summary (`{video_id}`):",
            f"**URL**: <{video_url}>\n",
            "#### Key Timeline Topics:",
        ]
        for h in highlights[:6]:
            summary_lines.append(f"- {h}")

        summary_lines.append(
            f"\n*Total spoken words indexed: approximately {len(full_text.split())} words.*"
        )

        return {
            "url": video_url,
            "video_id": video_id,
            "status": "success",
            "timeline_highlights": highlights[:6],
            "summary": "\n".join(summary_lines),
            "total_segments": len(transcript_items),
        }

    @staticmethod
    def _extract_youtube_id(url: str) -> str | None:
        """Parse YouTube video ID from various standard URL formats."""
        parsed = urlparse(url)
        if parsed.hostname in {"www.youtube.com", "youtube.com"}:
            if parsed.path == "/watch":
                return parse_qs(parsed.query).get("v", [None])[0]
            if parsed.path.startswith("/embed/"):
                return parsed.path.split("/")[2]
            if parsed.path.startswith("/v/"):
                return parsed.path.split("/")[2]
        elif parsed.hostname == "youtu.be":
            return parsed.path.lstrip("/").split("?")[0]
        return None


research_pipeline = ResearchPipeline()
