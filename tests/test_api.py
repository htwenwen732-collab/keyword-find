import asyncio
import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.providers import Mobile01Provider, WikipediaZhProvider


def test_health() -> None:
    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}


def test_sources_include_traditional_chinese_sites() -> None:
    with TestClient(app) as client:
        response = client.get("/api/sources")
        assert response.status_code == 200
        keys = {item["key"] for item in response.json()["sources"]}
        assert {"wikipedia", "udn", "mobile01", "ithelp", "inside", "1111", "104", "cake"}.issubset(keys)
        assert "youtube" not in keys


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


def test_mobile01_provider_parses_relative_topic_links() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "www.mobile01.com"
        assert request.url.params.get("keyword") == "人工智慧"
        return httpx.Response(
            200,
            text=(
                '<a href="topicdetail.php?f=123&amp;t=456">'
                "人工智慧討論"
                "</a>"
            ),
        )

    async def run() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            outcome = await Mobile01Provider(client).fetch("人工智慧", 5)
            assert outcome.status == "ok"
            assert len(outcome.items) == 1
            item = outcome.items[0]
            assert item.title == "人工智慧討論"
            assert item.url == "https://www.mobile01.com/topicdetail.php?f=123&t=456"

    asyncio.run(run())


def test_search_rejects_unknown_source() -> None:
    with TestClient(app) as client:
        response = client.get("/api/search?q=vibe&sources=unknown")
        assert response.status_code == 422

