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

