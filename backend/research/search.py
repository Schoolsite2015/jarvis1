"""Pluggable search provider architecture for Phase 7 web research."""

import asyncio
from abc import ABC, abstractmethod

from backend.core.logging import get_logger
from pydantic import BaseModel

logger = get_logger("research.search")


class SearchResult(BaseModel):
    """Normalized search result across all providers."""

    title: str
    url: str
    snippet: str
    source_provider: str = "web"
    position: int = 1


class BaseSearchProvider(ABC):
    """Abstract search provider interface."""

    name: str

    @abstractmethod
    async def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        """Perform search query and return normalized results."""
        pass


class DuckDuckGoSearchProvider(BaseSearchProvider):
    """Keyless, public search provider using DuckDuckGo."""

    name = "duckduckgo"

    async def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        if not query.strip():
            return []

        def _do_search() -> list[SearchResult]:
            from duckduckgo_search import DDGS

            res_list: list[SearchResult] = []
            try:
                with DDGS() as ddgs:
                    raw_results = list(ddgs.text(query, max_results=max_results))
                    for idx, item in enumerate(raw_results):
                        title = item.get("title") or "Untitled"
                        url = item.get("href") or ""
                        snippet = item.get("body") or ""
                        if url:
                            res_list.append(
                                SearchResult(
                                    title=title,
                                    url=url,
                                    snippet=snippet,
                                    source_provider="duckduckgo",
                                    position=idx + 1,
                                )
                            )
            except Exception as e:
                logger.warning("DuckDuckGo search error for query '%s': %s", query, e)
            return res_list

        return await asyncio.to_thread(_do_search)


class SearXNGSearchProvider(BaseSearchProvider):
    """Self-hosted or public SearXNG instance search provider."""

    name = "searxng"

    def __init__(self, base_url: str = "http://127.0.0.1:8888") -> None:
        self.base_url = base_url.rstrip("/")

    async def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        import httpx

        results: list[SearchResult] = []
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                res = await client.get(
                    f"{self.base_url}/search",
                    params={"q": query, "format": "json"},
                )
                if res.status_code == 200:
                    data = res.json()
                    for idx, r in enumerate(data.get("results", [])[:max_results]):
                        results.append(
                            SearchResult(
                                title=r.get("title", "Untitled"),
                                url=r.get("url", ""),
                                snippet=r.get("content", ""),
                                source_provider="searxng",
                                position=idx + 1,
                            )
                        )
        except Exception as e:
            logger.info("SearXNG provider unavailable at %s: %s", self.base_url, e)
        return results


class MonidSearchProvider(BaseSearchProvider):
    """Monid tool discovery provider when Monid credentials are configured."""

    name = "monid"

    async def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        # Monid endpoint check per Monid Protocol:
        # If API key is not configured, gracefully falls back
        logger.info("Monid search requested for '%s' (fallback to standard web search)", query)
        return []


class SearchRouter:
    """Manages search providers with prioritized fallback."""

    def __init__(self) -> None:
        self._providers: dict[str, BaseSearchProvider] = {
            "duckduckgo": DuckDuckGoSearchProvider(),
            "searxng": SearXNGSearchProvider(),
            "monid": MonidSearchProvider(),
        }
        self.primary_provider = "duckduckgo"

    def set_primary(self, provider_name: str) -> None:
        if provider_name in self._providers:
            self.primary_provider = provider_name

    async def search(
        self,
        query: str,
        max_results: int = 5,
        provider: str | None = None,
    ) -> list[SearchResult]:
        """Execute search with fallback across providers."""
        target_name = provider or self.primary_provider
        prov = self._providers.get(target_name)

        if prov:
            results = await prov.search(query, max_results=max_results)
            if results:
                return results

        # Fallback to duckduckgo if primary returned no results
        if target_name != "duckduckgo":
            ddg = self._providers.get("duckduckgo")
            if ddg:
                return await ddg.search(query, max_results=max_results)

        return []


search_router = SearchRouter()
