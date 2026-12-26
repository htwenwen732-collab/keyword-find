from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from app.models import SearchResult


SKILLS = [
    "Python",
    "JavaScript",
    "TypeScript",
    "Java",
    "C#",
    "C++",
    "Go",
    "Rust",
    "PHP",
    "Ruby",
    "Swift",
    "Kotlin",
    "React",
    "Next.js",
    "Vue",
    "Angular",
    "Node.js",
    "Django",
    "FastAPI",
    "Flask",
    "Spring",
    "Docker",
    "Kubernetes",
    "AWS",
    "Azure",
    "GCP",
    "Git",
    "GitHub",
    "Linux",
    "SQL",
    "PostgreSQL",
    "MySQL",
    "MongoDB",
    "Redis",
    "Elasticsearch",
    "TensorFlow",
    "PyTorch",
    "Machine Learning",
    "AI",
    "OpenAI",
    "LLM",
    "Prompt Engineering",
    "CI/CD",
    "Terraform",
    "GraphQL",
    "REST API",
]


def extract_skills(text: str) -> list[str]:
    found = []
    normalized = text.lower()
    for skill in SKILLS:
        pattern = re.escape(skill.lower())
        if re.search(rf"(?<![a-z0-9]){pattern}(?![a-z0-9])", normalized):
            found.append(skill)
    return found


def analyze_skills(items: list[SearchResult]) -> list[dict[str, object]]:
    counts: Counter[str] = Counter()
    for item in items:
        text = f"{item.title} {item.description}"
        counts.update(extract_skills(text))
    return [
        {"skill": skill, "count": count}
        for skill, count in counts.most_common(20)
    ]


def analyze_trend(items: list[SearchResult], weeks: int = 12) -> list[dict[str, object]]:
    now = datetime.now().astimezone()
    start = (now - timedelta(weeks=weeks)).date()
    buckets: defaultdict[str, int] = defaultdict(int)
    for item in items:
        if not item.published_at:
            continue
        published = item.published_at
        if published.tzinfo is None:
            published = published.replace(tzinfo=now.tzinfo)
        published = published.astimezone(now.tzinfo)
        if published.date() < start:
            continue
        week = published.date() - timedelta(days=published.weekday())
        buckets[week.isoformat()] += 1
    return [
        {"period": period, "count": buckets[period]}
        for period in sorted(buckets)
    ]

