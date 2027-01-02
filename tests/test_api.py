import asyncio
import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.providers import (
    DcardProvider,
    GoogleSearchProvider,
    TechOrangeProvider,
    WikipediaZhProvider,
)


def test_health() -> None:
    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}


def test_sources_include_traditional_chinese_sites() -> None:
    with TestClient(app) as client:
        response = client.get("/api/sources")
        assert response.status_code == 200
        sources = response.json()["sources"]
        assert sources[0] == {"key": "google", "label": "Google 搜尋"}
        keys = {item["key"] for item in sources}
        assert {"google", "wikipedia", "udn", "techorange", "ithelp", "dcard", "1111", "104", "cake"}.issubset(keys)
        assert "youtube" not in keys


def test_google_search_provider_parses_google_news_results() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "news.google.com"
        assert request.url.params.get("q") == "vibe coding"
        return httpx.Response(
            200,
            text=(
                "<?xml version='1.0'?>"
                "<rss><channel><item>"
                "<title>Vibe Coding 新聞 - 範例媒體</title>"
                "<link>https://news.google.com/rss/articles/google-example</link>"
                "<pubDate>Sun, 27 Dec 2026 12:00:00 GMT</pubDate>"
                "<description>介紹 vibe coding 開發趨勢</description>"
                "<source url='https://example.com'>範例媒體</source>"
                "</item></channel></rss>"
            ),
        )

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            outcome = await GoogleSearchProvider(client).fetch("vibe coding", 5)
            assert outcome.status == "ok"
            assert len(outcome.items) == 1
            item = outcome.items[0]
            assert item.source == "google"
            assert item.source_label == "Google 搜尋"
            assert item.title == "Vibe Coding 新聞 - 範例媒體"
            assert item.url == "https://news.google.com/rss/articles/google-example"
            assert item.published_at is not None

    asyncio.run(run())


def test_wikipedia_zh_provider_parses_results() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "zh.wikipedia.org"
        assert request.url.params.get("variant") == "zh-tw"
        return httpx.Response(
            200,
            json={
                "query": {
                    "search": [
                        {
                            "title": "人工智慧",
                            "pageid": 123,
                            "snippet": "<span class=\"searchmatch\">人工智慧</span>是電腦科學的分支。",
                            "timestamp": "2026-12-01T00:00:00Z",
                            "wordcount": 5000,
                        }
                    ]
                }
            },
        )

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            outcome = await WikipediaZhProvider(client).fetch("人工智慧", 5)
            assert outcome.status == "ok"
            assert len(outcome.items) == 1
            item = outcome.items[0]
            assert item.source_label == "維基百科（繁中）"
            assert item.url.startswith("https://zh.wikipedia.org/zh-tw/")
            assert "<span" not in item.description
            assert item.published_at is not None

    asyncio.run(run())


def test_techorange_provider_parses_article_links() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "techorange.com"
        assert request.url.params.get("s") == "人工智慧"
        return httpx.Response(
            200,
            text=(
                '<a href="/2026/12/27/ai-article/">'
                "人工智慧文章"
                "</a>"
            ),
        )

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            outcome = await TechOrangeProvider(client).fetch("人工智慧", 5)
            assert outcome.status == "ok"
            assert len(outcome.items) == 1
            item = outcome.items[0]
            assert item.title == "人工智慧文章"
            assert item.url == "https://techorange.com/2026/12/27/ai-article/"

    asyncio.run(run())


def test_dcard_provider_parses_google_news_results() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "news.google.com"
        assert request.url.params.get("q") == "人工智慧 site:dcard.tw"
        return httpx.Response(
            200,
            text=(
                "<?xml version='1.0'?>"
                "<rss><channel><item>"
                "<title>人工智慧討論 - Dcard</title>"
                "<link>https://news.google.com/rss/articles/example</link>"
                "<pubDate>Sun, 27 Dec 2026 12:00:00 GMT</pubDate>"
                "<description>分享人工智慧的使用經驗</description>"
                "<source url='https://www.dcard.tw'>Dcard</source>"
                "</item></channel></rss>"
            ),
        )

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            outcome = await DcardProvider(client).fetch("人工智慧", 5)
            assert outcome.status == "ok"
            assert len(outcome.items) == 1
            item = outcome.items[0]
            assert item.title == "人工智慧討論 - Dcard"
            assert item.url == "https://news.google.com/rss/articles/example"
            assert item.published_at is not None

    asyncio.run(run())


def test_search_rejects_unknown_source() -> None:
    with TestClient(app) as client:
        response = client.get("/api/search?q=vibe&sources=unknown")
        assert response.status_code == 422


def test_search_service_returns_top_five_ai_suggestions() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "suggestqueries.google.com"
        return httpx.Response(
            200,
            json=[
                "人工智慧",
                [
                    "人工智慧趨勢",
                    "人工智慧工具",
                    "人工智慧應用",
                    "人工智慧教學",
                    "人工智慧課程",
                ],
            ],
        )

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            from app.search_service import SearchService

            service = SearchService()
            await service.client.aclose()
            service.client = client
            suggestions = await service.fetch_related_ai_searches("人工智慧")
            assert len(suggestions) == 5
            assert suggestions[0]["term"] == "人工智慧趨勢"
            assert suggestions[0]["url"].startswith("https://www.google.com/search?q=")
            await service.close()

    asyncio.run(run())


def test_index_shows_top_five_ai_keywords_and_quick_links() -> None:
    with TestClient(app) as client:
        response = client.get("/")
        assert response.status_code == 200
        html = response.text
        assert "AI關鍵字TOP5參考" in html
        assert html.count('class="top-ai-chip"') == 5
        for term in ("ANTHROPIC", "Gemini carbon", "Astra model", "Claude Code", "AI Agent"):
            assert term in html
        assert "https://www.google.com/search?q=ANTHROPIC" in html
        assert "https://www.google.com/search?q=Gemini+carbon" in html
        assert "https://www.google.com/search?q=Astra+model" in html


def test_search_runs_related_suggestions_concurrently_with_providers(monkeypatch, tmp_path) -> None:
    from app.models import ProviderOutcome
    from app.providers import GoogleSearchProvider
    from app.search_service import SearchService

    events: list[str] = []

    async def fake_related(self, query: str) -> list[dict[str, str]]:
        events.append("related_start")
        await asyncio.sleep(0.05)
        events.append("related_end")
        return [{"term": "AI Agent", "url": "https://www.google.com/search?q=AI+Agent"}]

    async def fake_fetch(self, query: str, limit: int) -> ProviderOutcome:
        events.append("provider_start")
        await asyncio.sleep(0.05)
        events.append("provider_end")
        return ProviderOutcome(source="google", status="ok", items=[])

    monkeypatch.setattr(SearchService, "fetch_related_ai_searches", fake_related)
    monkeypatch.setattr(GoogleSearchProvider, "fetch", fake_fetch)

    async def run() -> None:
        service = SearchService(stats_path=tmp_path / "stats.json")
        result = await service.search("AI", ["google"], 5)
        await service.close()
        assert result["related_ai_searches"] == [
            {"term": "AI Agent", "url": "https://www.google.com/search?q=AI+Agent"}
        ]
        # Both tasks should start before either finishes
        assert set(events[:2]) == {"related_start", "provider_start"}
        assert result["top_ai_keywords"][0]["term"] == "AI"
        assert result["top_ai_keywords"][0]["count"] == 1

    asyncio.run(run())


def test_keyword_stats_store_ranks_and_persists(tmp_path) -> None:
    from app.search_service import KeywordStatsStore

    stats_path = tmp_path / "keyword_stats.json"
    store = KeywordStatsStore(stats_path)
    assert [item["term"] for item in store.get_top(5)] == [
        "ANTHROPIC",
        "Gemini carbon",
        "Astra model",
        "Claude Code",
        "AI Agent",
    ]

    store.record("astra model")
    store.record("Astra model")
    store.record("DeepSeek R2")
    store.record("DeepSeek R2")
    store.record("DeepSeek R2")
    store.record("gemini carbon")
    # Non-AI searches should be excluded from AI TOP 5 ranking
    store.record("台北美食")
    store.record("台北美食")
    store.record("台北美食")
    store.record("台北美食")
    store.record("rainy weather")

    # Reload from disk to confirm persistence
    reloaded = KeywordStatsStore(stats_path)
    top = reloaded.get_top(5)
    assert len(top) == 5
    assert top[0]["term"] == "DeepSeek R2"
    assert top[0]["count"] == 3
    assert top[1]["term"] == "Astra model"
    assert top[1]["count"] == 2
    assert top[2]["term"] == "Gemini carbon"
    assert top[2]["count"] == 1
    assert all(item["term"] not in {"台北美食", "rainy weather"} for item in top)


def test_is_ai_related_keyword_filters_accurately() -> None:
    from app.search_service import is_ai_related_keyword

    for ai_term in (
        "AI",
        "ANTHROPIC",
        "Gemini carbon",
        "Astra model",
        "Claude Code",
        "AI Agent",
        "人工智慧應用",
        "LLM RAG",
        "OpenAI Sora",
        "vibe coding",
    ):
        assert is_ai_related_keyword(ai_term) is True

    for non_ai_term in ("台北美食", "rainy weather", "email marketing", "ragtime", "baseball"):
        assert is_ai_related_keyword(non_ai_term) is False


def test_top_ai_keywords_api_and_hit_tracking(monkeypatch, tmp_path) -> None:
    from app import main as app_main
    from app.search_service import KeywordStatsStore

    temp_store = KeywordStatsStore(tmp_path / "api_stats.json")
    monkeypatch.setattr(app_main.search_service, "keyword_stats", temp_store)
    monkeypatch.setattr(app_main.search_service, "_web_score_cache", {})
    mock_client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(503))
    )
    monkeypatch.setattr(app_main.search_service, "client", mock_client)

    with TestClient(app) as client:
        client.post("/api/top-ai-keywords/hit?q=Astra%20model")
        client.post("/api/top-ai-keywords/hit?q=Astra%20model")
        client.post("/api/top-ai-keywords/hit?q=Gemini%20carbon")
        client.post("/api/top-ai-keywords/hit?q=台北美食")

        response = client.get("/api/top-ai-keywords")
        assert response.status_code == 200
        items = response.json()["items"]
        assert len(items) == 5
        assert items[0]["term"] == "Astra model"
        assert items[0]["count"] == 2
        assert items[1]["term"] == "Gemini carbon"
        assert items[1]["count"] == 1
        assert all(item["term"] != "台北美食" for item in items)

        page = client.get("/")
        assert page.status_code == 200
        assert "依近 30 天網路討論熱度自動排序（HN 公開數據）" in page.text


def test_top_ai_keywords_rank_by_hn_web_popularity(tmp_path) -> None:
    scores = {
        "ANTHROPIC": 611,
        "Gemini carbon": 7,
        "Astra model": 46,
        "Claude Code": 482,
        "AI Agent": 1145,
        "OpenAI": 595,
    }
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "hn.algolia.com"
        query = request.url.params.get("query", "")
        calls.append(query)
        return httpx.Response(200, json={"nbHits": scores.get(query, 0)})

    async def run() -> None:
        from app.search_service import SearchService

        service = SearchService(stats_path=tmp_path / "web_stats.json")
        await service.client.aclose()
        service.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        service.keyword_stats.record("OpenAI")

        ranked = await service.get_top_ai_keywords_live(limit=5)
        assert [item["term"] for item in ranked] == [
            "AI Agent",
            "ANTHROPIC",
            "OpenAI",
            "Claude Code",
            "Astra model",
        ]
        assert ranked[0]["web_score"] == 1145
        assert ranked[0]["score_source"] == "hn_30d"

        # Second call should use cache without re-fetching HN
        count_after_first = len(calls)
        ranked_cached = await service.get_top_ai_keywords_live(limit=5)
        assert len(calls) == count_after_first
        assert ranked_cached == ranked
        await service.close()

    asyncio.run(run())


def test_top_ai_keywords_falls_back_when_hn_fails(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    async def run() -> None:
        from app.search_service import SearchService

        service = SearchService(stats_path=tmp_path / "fallback_stats.json")
        await service.client.aclose()
        service.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        service.keyword_stats.record("Astra model")

        ranked = await service.get_top_ai_keywords_live(limit=5)
        assert ranked[0]["term"] == "Astra model"
        assert ranked[0]["count"] == 1
        assert ranked[0]["score_source"] == "local"
        await service.close()

    asyncio.run(run())

