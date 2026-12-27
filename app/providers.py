from __future__ import annotations

import asyncio
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote, quote_plus, urljoin, urlparse
from xml.etree import ElementTree

import httpx
from bs4 import BeautifulSoup

from app.models import ProviderOutcome, SearchResult


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class BaseProvider:
    key = ""
    label = ""
    content_type = "article"

    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def fetch(self, query: str, limit: int) -> ProviderOutcome:
        try:
            items = await self._fetch(query, limit)
            return ProviderOutcome(self.key, "ok", items)
        except httpx.HTTPStatusError as exc:
            return ProviderOutcome(
                self.key,
                "error",
                [],
                f"HTTP {exc.response.status_code}",
            )
        except Exception:
            return ProviderOutcome(self.key, "error", [], "Provider request failed")

    async def _fetch(self, query: str, limit: int) -> list[SearchResult]:
        raise NotImplementedError


class GitHubProvider(BaseProvider):
    key = "github"
    label = "GitHub"
    content_type = "repository"

    async def _fetch(self, query: str, limit: int) -> list[SearchResult]:
        response = await self.client.get(
            "https://api.github.com/search/repositories",
            params={
                "q": f"{query} in:name,description,readme",
                "sort": "updated",
                "per_page": limit,
            },
            headers={"Accept": "application/vnd.github+json"},
        )
        response.raise_for_status()
        items = []
        for item in response.json().get("items", []):
            items.append(
                SearchResult(
                    source=self.key,
                    source_label=self.label,
                    content_type=self.content_type,
                    title=item.get("full_name", ""),
                    url=item.get("html_url", ""),
                    description=item.get("description") or "",
                    published_at=parse_datetime(item.get("updated_at")),
                    metadata={
                        "language": item.get("language"),
                        "stars": item.get("stargazers_count", 0),
                    },
                )
            )
        return items


class DevToProvider(BaseProvider):
    key = "devto"
    label = "Dev.to"

    async def _fetch(self, query: str, limit: int) -> list[SearchResult]:
        response = await self.client.get(
            "https://dev.to/api/articles",
            params={"per_page": limit, "tag": query.lower().replace(" ", "-")},
        )
        response.raise_for_status()
        items = []
        for item in response.json():
            items.append(
                SearchResult(
                    source=self.key,
                    source_label=self.label,
                    content_type=self.content_type,
                    title=item.get("title", ""),
                    url=item.get("url", ""),
                    description=item.get("description") or "",
                    published_at=parse_datetime(item.get("published_at")),
                    metadata={"tags": item.get("tag_list", [])},
                )
            )
        return items


class StackOverflowProvider(BaseProvider):
    key = "stackoverflow"
    label = "Stack Overflow"

    async def _fetch(self, query: str, limit: int) -> list[SearchResult]:
        response = await self.client.get(
            "https://api.stackexchange.com/2.3/search/advanced",
            params={
                "q": query,
                "site": "stackoverflow",
                "pagesize": limit,
                "sort": "relevance",
                "filter": "withbody",
            },
        )
        response.raise_for_status()
        items = []
        for item in response.json().get("items", []):
            items.append(
                SearchResult(
                    source=self.key,
                    source_label=self.label,
                    content_type="question",
                    title=item.get("title", ""),
                    url=item.get("link", ""),
                    description=item.get("body", "")[:500],
                    published_at=datetime.fromtimestamp(item["creation_date"])
                    if item.get("creation_date")
                    else None,
                    metadata={
                        "score": item.get("score", 0),
                        "answers": item.get("answer_count", 0),
                        "tags": item.get("tags", []),
                    },
                )
            )
        return items


class HtmlSearchProvider(BaseProvider):
    search_url = ""
    link_pattern = ""
    title_selector = ""
    request_headers = {"User-Agent": "KeywordFind/1.0 (research prototype)"}

    async def _fetch(self, query: str, limit: int) -> list[SearchResult]:
        response = await self.client.get(
            self.search_url.format(quote_plus(query)),
            headers=self.request_headers,
        )
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        items = []
        seen = set()
        for link in soup.select(self.title_selector):
            href = link.get("href", "")
            if not re.search(self.link_pattern, href):
                continue
            url = urljoin(self.search_url.split("?")[0], href.split("#", 1)[0])
            if url in seen:
                continue
            seen.add(url)
            title = link.get_text(" ", strip=True) or link.get("title", "")
            if not title:
                continue
            parent = link.parent
            description = parent.get_text(" ", strip=True) if parent else ""
            description = re.sub(r"\s+", " ", description)
            items.append(
                SearchResult(
                    source=self.key,
                    source_label=self.label,
                    content_type=self.content_type,
                    title=title[:200],
                    url=url,
                    description=description[:500],
                    metadata={"access": "public-page"},
                )
            )
            if len(items) >= limit:
                break
        return items


class WikipediaZhProvider(BaseProvider):
    key = "wikipedia"
    label = "維基百科（繁中）"
    content_type = "article"

    async def _fetch(self, query: str, limit: int) -> list[SearchResult]:
        response = await self.client.get(
            "https://zh.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": query,
                "srlimit": limit,
                "utf8": "1",
                "variant": "zh-tw",
                "format": "json",
            },
        )
        response.raise_for_status()
        items = []
        for item in response.json().get("query", {}).get("search", []):
            title = item.get("title", "")
            if not title:
                continue
            snippet_html = item.get("snippet") or ""
            snippet = BeautifulSoup(snippet_html, "html.parser").get_text(" ", strip=True)
            snippet = re.sub(r"\s+", " ", snippet)
            slug = quote(title.replace(" ", "_"))
            items.append(
                SearchResult(
                    source=self.key,
                    source_label=self.label,
                    content_type=self.content_type,
                    title=title,
                    url=f"https://zh.wikipedia.org/zh-tw/{slug}",
                    description=snippet[:500],
                    published_at=parse_datetime(item.get("timestamp")),
                    metadata={
                        "wordcount": item.get("wordcount", 0),
                        "pageid": item.get("pageid"),
                        "language": "zh-TW",
                    },
                )
            )
        return items


class GoogleNewsSiteProvider(BaseProvider):
    domain = ""

    async def _fetch(self, query: str, limit: int) -> list[SearchResult]:
        response = await self.client.get(
            "https://news.google.com/rss/search",
            params={
                "q": f"{query} site:{self.domain}",
                "hl": "zh-TW",
                "gl": "TW",
                "ceid": "TW:zh-Hant",
            },
            headers={"User-Agent": "KeywordFind/1.0 (research prototype)"},
        )
        response.raise_for_status()
        root = ElementTree.fromstring(response.content)
        items = []
        for entry in root.findall(".//item"):
            title = (entry.findtext("title") or "").strip()
            url = (entry.findtext("link") or "").strip()
            source = entry.find("source")
            source_url = source.get("url", "") if source is not None else ""
            source_host = urlparse(source_url).hostname or ""
            if not title or not url or not (
                source_host == self.domain or source_host.endswith(f".{self.domain}")
            ):
                continue
            description = BeautifulSoup(
                entry.findtext("description") or "", "html.parser"
            ).get_text(" ", strip=True)
            published_at = None
            published_text = entry.findtext("pubDate")
            if published_text:
                try:
                    published_at = parsedate_to_datetime(published_text)
                except (TypeError, ValueError):
                    pass
            items.append(
                SearchResult(
                    source=self.key,
                    source_label=self.label,
                    content_type=self.content_type,
                    title=title[:200],
                    url=url,
                    description=description[:500],
                    published_at=published_at,
                    metadata={
                        "publisher": source.text.strip()
                        if source is not None and source.text
                        else self.label
                    },
                )
            )
            if len(items) >= limit:
                break
        return items


class UDNProvider(GoogleNewsSiteProvider):
    key = "udn"
    label = "聯合新聞網"
    domain = "udn.com"


class PTTProvider(BaseProvider):
    key = "ptt"
    label = "PTT"
    boards = ("Tech_Job", "Soft_Job", "Stock", "Lifeismoney", "Gossiping")

    async def _fetch(self, query: str, limit: int) -> list[SearchResult]:
        items = []
        errors: list[httpx.HTTPError] = []
        responses = await asyncio.gather(
            *(
                self.client.get(
                    f"https://www.ptt.cc/bbs/{board}/search",
                    params={"q": query},
                    cookies={"over18": "1"},
                )
                for board in self.boards
            ),
            return_exceptions=True,
        )
        for board, response in zip(self.boards, responses):
            if isinstance(response, Exception):
                if isinstance(response, httpx.HTTPError):
                    errors.append(response)
                continue
            try:
                response.raise_for_status()
            except httpx.HTTPError as exc:
                errors.append(exc)
                continue

            soup = BeautifulSoup(response.text, "html.parser")
            for entry in soup.select(".r-ent"):
                link = entry.select_one(".title a[href]")
                if link is None:
                    continue
                title = link.get_text(" ", strip=True)
                href = link.get("href", "")
                if not title or not href:
                    continue
                date_node = entry.select_one(".meta .date")
                items.append(
                    SearchResult(
                        source=self.key,
                        source_label=self.label,
                        content_type="discussion",
                        title=title[:200],
                        url=urljoin("https://www.ptt.cc", href),
                        description=f"看板：{board}",
                        metadata={
                            "board": board,
                            "date": date_node.get_text(" ", strip=True)
                            if date_node
                            else "",
                        },
                    )
                )
                if len(items) >= limit:
                    return items
        if errors and not items and len(errors) == len(self.boards):
            raise errors[0]
        return items


class ITHelpProvider(HtmlSearchProvider):
    key = "ithelp"
    label = "iT 邦幫忙"
    search_url = "https://ithelp.ithome.com.tw/search?search={}"
    link_pattern = r"/(articles|questions)/\d+"
    title_selector = "a[href]"


class InsideProvider(HtmlSearchProvider):
    key = "inside"
    label = "INSIDE"
    search_url = "https://www.inside.com.tw/search?q={}"
    link_pattern = r"/article/\d+"
    title_selector = "a[href]"


class Job1111Provider(HtmlSearchProvider):
    key = "1111"
    label = "1111人力銀行"
    content_type = "job"
    search_url = "https://www.1111.com.tw/search/job?ks={}"
    link_pattern = r"/job/"
    title_selector = "a[href*='/job/']"


class Job104Provider(HtmlSearchProvider):
    key = "104"
    label = "104 人力銀行"
    content_type = "job"
    search_url = "https://www.104.com.tw/jobs/search/?keyword={}&jobsource=joblist_b_relevance"
    link_pattern = r"/job/"
    title_selector = "a[href*='/job/']"


class CakeProvider(HtmlSearchProvider):
    key = "cake"
    label = "Cake"
    content_type = "job"
    search_url = "https://www.cake.me/jobs?q={}"
    link_pattern = r"/companies/[^/]+/jobs/"
    title_selector = "a[href]"


class MediumProvider(HtmlSearchProvider):
    key = "medium"
    label = "Medium"
    search_url = "https://medium.com/search?q={}"
    link_pattern = r"/@|/p/"
    title_selector = "a[href]"


PROVIDER_CLASSES = {
    GitHubProvider.key: GitHubProvider,
    DevToProvider.key: DevToProvider,
    StackOverflowProvider.key: StackOverflowProvider,
    WikipediaZhProvider.key: WikipediaZhProvider,
    UDNProvider.key: UDNProvider,
    PTTProvider.key: PTTProvider,
    ITHelpProvider.key: ITHelpProvider,
    InsideProvider.key: InsideProvider,
    Job1111Provider.key: Job1111Provider,
    Job104Provider.key: Job104Provider,
    CakeProvider.key: CakeProvider,
    MediumProvider.key: MediumProvider,
}

