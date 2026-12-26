from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(slots=True)
class SearchResult:
    source: str
    source_label: str
    content_type: str
    title: str
    url: str
    description: str
    published_at: datetime | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "source_label": self.source_label,
            "content_type": self.content_type,
            "title": self.title,
            "url": self.url,
            "description": self.description,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "metadata": self.metadata or {},
        }


@dataclass(slots=True)
class ProviderOutcome:
    source: str
    status: str
    items: list[SearchResult]
    error: str | None = None

