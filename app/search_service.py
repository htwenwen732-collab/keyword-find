from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

import httpx

from app.analyzer import analyze_skills, analyze_trend
from app.models import ProviderOutcome, SearchResult
from app.providers import PROVIDER_CLASSES

TOP_AI_KEYWORDS: tuple[str, ...] = (
    "ANTHROPIC",
    "Gemini carbon",
    "Astra model",
    "Claude Code",
    "AI Agent",
)


DEFAULT_STATS_PATH = Path(__file__).resolve().parent.parent / "data" / "keyword_stats.json"
MAX_TRACKED_KEYWORDS = 200
WEB_POPULARITY_TTL_SECONDS = 600.0
WEB_POPULARITY_WINDOW_SECONDS = 30 * 86400
HN_ALGOLIA_SEARCH_URL = "https://hn.algolia.com/api/v1/search"
_WHITESPACE_RE = re.compile(r"\s+")
_SEED_KEYS = {term.casefold() for term in TOP_AI_KEYWORDS}
_AI_SHORT_TOKEN_RE = re.compile(
    r"(?<![a-z0-9])(ai|ml|dl|llm|llms|rag|gpt|mcp|agi|vlm|nlp|ocr|cuda|veo)(?![a-z0-9])",
    re.IGNORECASE,
)
_AI_SUBSTRINGS: tuple[str, ...] = (
    "人工智慧",
    "生成式",
    "機器學習",
    "深度學習",
    "神經網路",
    "語言模型",
    "大模型",
    "智慧代理",
    "向量資料庫",
    "提示詞",
    "anthropic",
    "openai",
    "claude",
    "gemini",
    "astra",
    "carbon",
    "chatgpt",
    "deepseek",
    "llama",
    "mistral",
    "qwen",
    "grok",
    "perplexity",
    "copilot",
    "cursor",
    "antigravity",
    "sora",
    "midjourney",
    "stable diffusion",
    "diffusion",
    "hugging face",
    "huggingface",
    "langchain",
    "langgraph",
    "tensorflow",
    "pytorch",
    "transformer",
    "agent",
    "agentic",
    "chatbot",
    "prompt",
    "machine learning",
    "deep learning",
    "neural",
    "foundation model",
    "vibe coding",
    "ollama",
    "codex",
    "windsurf",
    "devin",
    "notebooklm",
    "imagen",
    "fable",
    "opus",
    "sonnet",
)


def _normalize_keyword(term: str) -> str:
    return _WHITESPACE_RE.sub(" ", term.strip())


def is_ai_related_keyword(term: str) -> bool:
    cleaned = _normalize_keyword(term)
    if not cleaned:
        return False
    lowered = cleaned.casefold()
    if lowered in _SEED_KEYS:
        return True
    if _AI_SHORT_TOKEN_RE.search(cleaned):
        return True
    return any(token in lowered for token in _AI_SUBSTRINGS)


def _default_stats_path() -> Path:
    configured = os.getenv("KEYWORD_STATS_PATH", "").strip()
    return Path(configured) if configured else DEFAULT_STATS_PATH


class KeywordStatsStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else _default_stats_path()
        self._lock = threading.Lock()
        self._seed_display: dict[str, str] = {
            term.casefold(): term for term in TOP_AI_KEYWORDS
        }
        self._seed_rank: dict[str, int] = {
            term.casefold(): index for index, term in enumerate(TOP_AI_KEYWORDS)
        }
        self._entries: dict[str, dict[str, object]] = {}
        self._load()

    def _load(self) -> None:
        try:
            raw = self.path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        loaded: dict[str, dict[str, object]] = {}
        for key, value in data.items():
            if not isinstance(key, str) or not isinstance(value, dict):
                continue
            display = value.get("display")
            count = value.get("count")
            last_searched = value.get("last_searched", 0.0)
            if (
                isinstance(display, str)
                and _normalize_keyword(display)
                and is_ai_related_keyword(display)
                and isinstance(count, int)
                and count > 0
            ):
                norm_key = _normalize_keyword(key).casefold()
                loaded[norm_key] = {
                    "display": self._seed_display.get(norm_key, _normalize_keyword(display)),
                    "count": count,
                    "last_searched": float(last_searched)
                    if isinstance(last_searched, (int, float))
                    else 0.0,
                }
        self._entries = loaded

    def _save_locked(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.path.with_suffix(f"{self.path.suffix}.tmp")
            tmp_path.write_text(
                json.dumps(self._entries, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp_path.replace(self.path)
        except OSError:
            pass

    def _prune_locked(self) -> None:
        if len(self._entries) <= MAX_TRACKED_KEYWORDS:
            return
        keep_keys = sorted(
            self._entries.keys(),
            key=lambda key: (
                int(key in self._seed_rank),
                int(self._entries[key]["count"]),
                float(self._entries[key]["last_searched"]),
            ),
            reverse=True,
        )[:MAX_TRACKED_KEYWORDS]
        self._entries = {key: self._entries[key] for key in keep_keys}

    def record(self, term: str) -> None:
        cleaned = _normalize_keyword(term)
        if len(cleaned) < 2 or len(cleaned) > 100 or not is_ai_related_keyword(cleaned):
            return
        key = cleaned.casefold()
        now = time.time()
        with self._lock:
            existing = self._entries.get(key)
            if existing is None:
                display = self._seed_display.get(key, cleaned)
                self._entries[key] = {
                    "display": display,
                    "count": 1,
                    "last_searched": now,
                }
            else:
                existing["display"] = self._seed_display.get(key, str(existing["display"]))
                existing["count"] = int(existing["count"]) + 1
                existing["last_searched"] = now
            self._prune_locked()
            self._save_locked()

    def get_candidate_keywords(self, max_candidates: int = 12) -> list[dict[str, object]]:
        with self._lock:
            candidates: dict[str, dict[str, object]] = {}
            for key, entry in self._entries.items():
                candidates[key] = {
                    "key": key,
                    "term": str(entry["display"]),
                    "count": int(entry["count"]),
                    "last_searched": float(entry["last_searched"]),
                    "seed_rank": self._seed_rank.get(key, len(TOP_AI_KEYWORDS) + 1),
                }
            for term in TOP_AI_KEYWORDS:
                key = term.casefold()
                if key not in candidates:
                    candidates[key] = {
                        "key": key,
                        "term": term,
                        "count": 0,
                        "last_searched": 0.0,
                        "seed_rank": self._seed_rank[key],
                    }

        ordered = sorted(
            candidates.values(),
            key=lambda item: (
                int(item["seed_rank"]) >= len(TOP_AI_KEYWORDS),
                -int(item["count"]),
                -float(item["last_searched"]),
                int(item["seed_rank"]),
            ),
        )
        return ordered[:max_candidates]

    def get_top(
        self,
        limit: int = 5,
        web_scores: dict[str, int] | None = None,
    ) -> list[dict[str, str | int]]:
        scores = web_scores or {}
        candidates = self.get_candidate_keywords(max_candidates=max(limit, 12))
        has_web = any(str(item["key"]) in scores for item in candidates)

        if has_web:
            ranked = sorted(
                candidates,
                key=lambda item: (
                    -scores.get(str(item["key"]), -1),
                    -int(item["count"]),
                    -float(item["last_searched"]),
                    int(item["seed_rank"]),
                ),
            )[:limit]
        else:
            ranked = sorted(
                candidates,
                key=lambda item: (
                    -int(item["count"]),
                    -float(item["last_searched"]),
                    int(item["seed_rank"]),
                ),
            )[:limit]

        results: list[dict[str, str | int]] = []
        for item in ranked:
            term = str(item["term"])
            key = str(item["key"])
            web_score = scores.get(key)
            entry: dict[str, str | int] = {
                "term": term,
                "url": f"https://www.google.com/search?q={quote_plus(term)}",
                "count": int(item["count"]),
            }
            if web_score is not None:
                entry["web_score"] = web_score
                entry["score_source"] = "hn_30d"
            else:
                entry["score_source"] = "local"
            results.append(entry)
        return results


def get_top_ai_keywords() -> list[dict[str, str | int]]:
    return [
        {
            "term": term,
            "url": f"https://www.google.com/search?q={quote_plus(term)}",
            "count": 0,
        }
        for term in TOP_AI_KEYWORDS
    ]


class SearchService:
    def __init__(self, stats_path: Path | None = None) -> None:
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(12.0),
            follow_redirects=True,
            headers={"User-Agent": "KeywordFind/1.0 (research prototype)"},
        )
        self.keyword_stats = KeywordStatsStore(stats_path)
        self._web_score_cache: dict[str, tuple[int, float]] = {}

    def _fresh_web_scores(self, now: float | None = None) -> dict[str, int]:
        ts = time.time() if now is None else now
        return {
            key: score
            for key, (score, fetched_at) in self._web_score_cache.items()
            if ts - fetched_at < WEB_POPULARITY_TTL_SECONDS
        }

    def get_top_ai_keywords(self, limit: int = 5) -> list[dict[str, str | int]]:
        return self.keyword_stats.get_top(limit=limit, web_scores=self._fresh_web_scores())

    def record_keyword_hit(self, term: str) -> list[dict[str, str | int]]:
        self.keyword_stats.record(term)
        return self.get_top_ai_keywords(limit=5)

    async def _fetch_hn_web_score(self, term: str, cutoff_ts: int) -> int | None:
        if self.client.is_closed:
            return None
        try:
            response = await self.client.get(
                HN_ALGOLIA_SEARCH_URL,
                params={
                    "query": term,
                    "tags": "story",
                    "numericFilters": f"created_at_i>{cutoff_ts}",
                    "hitsPerPage": 0,
                },
                timeout=httpx.Timeout(4.0),
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            return None
        nb_hits = payload.get("nbHits") if isinstance(payload, dict) else None
        if isinstance(nb_hits, int) and nb_hits >= 0:
            return nb_hits
        return None

    async def get_top_ai_keywords_live(
        self,
        limit: int = 5,
        force_refresh: bool = False,
    ) -> list[dict[str, str | int]]:
        candidates = self.keyword_stats.get_candidate_keywords(max_candidates=12)
        now = time.time()
        fresh = {} if force_refresh else self._fresh_web_scores(now)
        missing = [item for item in candidates if str(item["key"]) not in fresh]

        if missing:
            cutoff_ts = int(now) - WEB_POPULARITY_WINDOW_SECONDS
            fetched_scores = await asyncio.gather(
                *(self._fetch_hn_web_score(str(item["term"]), cutoff_ts) for item in missing)
            )
            for item, score in zip(missing, fetched_scores):
                if score is not None:
                    key = str(item["key"])
                    self._web_score_cache[key] = (score, now)
                    fresh[key] = score

        # Keep stale cached values for any keyword whose refresh failed temporarily
        for item in candidates:
            key = str(item["key"])
            if key not in fresh and key in self._web_score_cache:
                fresh[key] = self._web_score_cache[key][0]

        return self.keyword_stats.get_top(limit=limit, web_scores=fresh)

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

        self.keyword_stats.record(query)
        related_task = self.fetch_related_ai_searches(query)
        top_task = self.get_top_ai_keywords_live(limit=5)
        provider_tasks = [
            PROVIDER_CLASSES[source](self.client).fetch(query, limit_per_source)
            for source in selected
        ]
        related_searches, top_ai_keywords, *outcomes = await asyncio.gather(
            related_task, top_task, *provider_tasks
        )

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
            "top_ai_keywords": top_ai_keywords,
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

