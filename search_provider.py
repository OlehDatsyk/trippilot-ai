"""
TripPilot AI - Web/Travel Search Provider Abstraction
=========================================================
Defines a small abstraction so real external search APIs (Tavily, SerpAPI,
Brave Search, Google Places, ...) can be plugged in later without touching
any calling code. Every result item is tagged with `source` so the UI can
clearly distinguish real search results from demo/local data - the
application never presents demo data as if it were a live search result.

Currently implemented:
  - DemoSearchProvider  (default, zero configuration, clearly labeled demo)
  - TavilySearchProvider (real integration, used when SEARCH_PROVIDER=tavily
    and SEARCH_API_KEY is set - https://docs.tavily.com/)

Adding SerpAPI/Brave/Google Places later means implementing one more class
with the same `search()` signature and registering it in `get_search_provider()`.
"""
from __future__ import annotations

import abc
import logging
from typing import Any

import httpx

from config import get_settings

logger = logging.getLogger("trippilot.search_provider")


class SearchProviderError(Exception):
    """Raised when a real external search call fails."""


class SearchProvider(abc.ABC):
    name: str = "base"
    data_mode: str = "demo"  # "demo" or "live" - surfaced directly to the frontend

    @abc.abstractmethod
    def is_configured(self) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def search(self, query: str, *, max_results: int = 5) -> list[dict[str, Any]]:
        """Return a list of {title, snippet, url} dicts."""
        raise NotImplementedError


class DemoSearchProvider(SearchProvider):
    """
    Zero-configuration fallback. Returns clearly-labeled placeholder search
    results so the UI and agent can be exercised end-to-end without any
    external API key. Never presented as live data.
    """

    name = "demo"
    data_mode = "demo"

    def is_configured(self) -> bool:
        return True

    def search(self, query: str, *, max_results: int = 5) -> list[dict[str, Any]]:
        results = []
        for i in range(min(max_results, 3)):
            results.append({
                "title": f"[Demo result {i + 1}] {query}",
                "snippet": (
                    "This is placeholder demo search data because no live search provider "
                    "(SEARCH_API_KEY / SEARCH_PROVIDER) is configured. Configure a real "
                    "provider in .env to replace this with live web results."
                ),
                "url": "",
                "source": "demo",
            })
        return results


class TavilySearchProvider(SearchProvider):
    """Real integration with the Tavily Search API (https://docs.tavily.com/)."""

    name = "tavily"
    data_mode = "live"

    def __init__(self, api_key: str | None):
        self.api_key = api_key

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def search(self, query: str, *, max_results: int = 5) -> list[dict[str, Any]]:
        if not self.is_configured():
            raise SearchProviderError("Tavily search is not configured")
        try:
            response = httpx.post(
                "https://api.tavily.com/search",
                json={"api_key": self.api_key, "query": query, "max_results": max_results},
                timeout=15.0,
            )
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError as exc:
            logger.error("Tavily search failed: %s", exc)
            raise SearchProviderError("Live search is temporarily unavailable.") from exc

        results = []
        for item in data.get("results", [])[:max_results]:
            results.append({
                "title": item.get("title", ""),
                "snippet": item.get("content", ""),
                "url": item.get("url", ""),
                "source": "live",
            })
        return results


def get_search_provider() -> SearchProvider:
    settings = get_settings()
    if settings.search_provider == "tavily" and settings.search_api_key:
        return TavilySearchProvider(settings.search_api_key)
    # SerpAPI / Brave / Google Places can be added here following the same
    # pattern once implemented; until then any other configured value still
    # safely falls back to the demo provider rather than crashing.
    return DemoSearchProvider()
