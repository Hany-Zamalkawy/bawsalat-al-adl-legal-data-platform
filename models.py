"""Domain data models shared across scraping, quality validation, storage, and warehouse modules."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Article:
    """Single article extracted from a legal text."""

    article_number: str
    content: str


@dataclass
class LawStub:
    """Lightweight listing entry discovered on an index or category page."""

    law_number: str
    year: int
    title: str
    category: str
    detail_url: str
    node_id: str = ""


@dataclass
class Law:
    """Complete law record ready for cloud storage and PostgreSQL ingestion."""

    law_number: str
    year: int
    title: str
    category: str
    status: str
    issue_date: str | None
    source_url: str
    pdf_url: str | None
    raw_text: str
    articles: list[Article] = field(default_factory=list)
    scraped_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["articles"] = [asdict(article) for article in self.articles]
        return data


@dataclass
class LawRecord:
    """Enriched law record produced by the local scraping, PDF reshaping, and quality workflow."""

    law_number: str
    year: int
    title: str
    category: str
    status: str
    issue_date: str | None
    source_url: str
    pdf_url: str | None
    local_raw_path: str | None
    raw_text: str
    is_ocr: bool = False
    was_reshaped: bool = False
    quality_passed: bool = True
    quality_issues: list[str] = field(default_factory=list)
    articles: list[Article] = field(default_factory=list)
    scraped_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["articles"] = [asdict(article) for article in self.articles]
        return data
