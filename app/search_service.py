from __future__ import annotations

import asyncio
from datetime import datetime
from urllib.parse import quote_plus

import httpx

from app.analyzer import analyze_skills, analyze_trend
from app.models import ProviderOutcome, SearchResult
from app.providers import PROVIDER_CLASSES


class SearchService:
    def __init__(self) -> None:
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(12.0),
            follow_redirects=True,
            headers={"User-Agent": "KeywordFind/1.0 (research prototype)"},
        )

    async def close(self) -> None:
        await self.client.aclose()

    async def search(
        self,
        query: str,
        sources: list[str],
        limit_per_source: int,
    ) -> dict[str, object]:
        related_searches = await self.fetch_related_ai_searches(query)
        selected = [source for source in sources if source in PROVIDER_CLASSES]
        if not selected:
            selected = list(PROVIDER_CLASSES)

        tasks = [
            PROVIDER_CLASSES[source](self.client).fetch(query, limit_per_source)
            for source in selected
        ]
        outcomes: list[ProviderOutcome] = await asyncio.gather(*tasks)

        items: list[SearchResult] = []
        statuses = []
        for outcome in outcomes:
            items.extend(outcome.items)
            statuses.append(
                {
                    "source": outcome.source,
                    "status": outcome.status,
                    "count": len(outcome.items),
                    "error": outcome.error,
                }
            )

        items.sort(
            key=lambda item: item.published_at.timestamp()
            if item.published_at
            else float("-inf"),
            reverse=True,
        )
        return {
            "query": query,
            "generated_at": datetime.now().astimezone().isoformat(),
            "items": [item.to_dict() for item in items],
            "sources": statuses,
            "trend": analyze_trend(items),
            "skills": analyze_skills(items),
            "related_ai_searches": related_searches,
            "summary": {
                "total": len(items),
                "sources_ok": sum(s["status"] == "ok" for s in statuses),
                "sources_unavailable": sum(
                    s["status"] != "ok" for s in statuses
                ),
            },
        }

    async def fetch_related_ai_searches(self, query: str) -> list[dict[str, str]]:
        prefixes = ("", "AI ", "人工智慧 ")
        seen: set[str] = set()
        suggestions: list[dict[str, str]] = []
        ai_terms = ("ai", "人工智慧", "生成式", "機器學習", "deep learning", "llm", "chatgpt")

        for prefix in prefixes:
            suggestion_query = f"{prefix}{query}".strip()
            try:
                response = await self.client.get(
                    "https://suggestqueries.google.com/complete/search",
                    params={
                        "client": "firefox",
                        "hl": "zh-TW",
                        "gl": "tw",
                        "q": suggestion_query,
                    },
                )
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError):
                continue

            values = payload[1] if isinstance(payload, list) and len(payload) > 1 else []
            for value in values:
                if not isinstance(value, str):
                    continue
                normalized = value.strip()
                key = normalized.casefold()
                if not normalized or key in seen:
                    continue
                if any(term in key for term in ai_terms) or prefix:
                    seen.add(key)
                    suggestions.append(
                        {
                            "term": normalized,
                            "url": f"https://www.google.com/search?q={quote_plus(normalized)}",
                        }
                    )
                if len(suggestions) >= 5:
                    return suggestions
        return suggestions

