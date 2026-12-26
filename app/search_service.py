from __future__ import annotations

import asyncio
from datetime import datetime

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
            "summary": {
                "total": len(items),
                "sources_ok": sum(s["status"] == "ok" for s in statuses),
                "sources_unavailable": sum(
                    s["status"] != "ok" for s in statuses
                ),
            },
        }

