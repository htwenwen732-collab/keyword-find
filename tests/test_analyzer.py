from datetime import datetime, timedelta

from app.analyzer import analyze_skills, analyze_trend
from app.models import SearchResult


def result(title: str, description: str = "", published_at=None) -> SearchResult:
    return SearchResult(
        source="test",
        source_label="Test",
        content_type="article",
        title=title,
        url="https://example.com",
        description=description,
        published_at=published_at,
    )


def test_analyze_skills_counts_known_terms() -> None:
    items = [
        result("Python and FastAPI", "Docker"),
        result("Python API", "PostgreSQL"),
    ]
    assert analyze_skills(items)[0] == {"skill": "Python", "count": 2}


def test_analyze_trend_uses_week_buckets() -> None:
    now = datetime.now().astimezone()
    items = [
        result("A", published_at=now),
        result("B", published_at=now - timedelta(days=1)),
    ]
    trend = analyze_trend(items)
    assert trend[-1]["count"] == 2

