"""Deterministic validation, SHA-256 content lineage, and deduplication for legal records.

This module never alters statutory wording or chooses subjectively between competing
versions. It flags structural quality issues and selects one canonical export row per
(law_number, year) key via a documented completeness score while retaining unkeyed rows.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import Counter
from collections.abc import Iterable
from typing import Any, TypeVar

logger = logging.getLogger(__name__)
T = TypeVar("T")


def _field(record: object, name: str, default: Any = None) -> Any:
    if isinstance(record, dict):
        return record.get(name, default)
    return getattr(record, name, default)


def content_hash(text: str) -> str:
    """Stable SHA-256 of exact UTF-8 text; no legal wording is mutated."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_record(record: object) -> list[str]:
    """Return structural quality issues without raising or rewriting the source record."""
    issues: list[str] = []
    title = str(_field(record, "title", "") or "").strip()
    year = _field(record, "year")
    number = str(_field(record, "law_number", "") or "").strip()
    url = str(_field(record, "source_url", "") or "").strip()

    if not title:
        issues.append("missing_title")
    if not number:
        issues.append("missing_law_number")
    if year is not None and (not isinstance(year, int) or not 1800 <= year <= 2100):
        issues.append("invalid_year")
    if url and not re.match(r"^https?://", url, re.IGNORECASE):
        issues.append("invalid_source_url")

    seen_articles: set[str] = set()
    for article in _field(record, "articles", []) or []:
        article_number = str(_field(article, "article_number", "") or "").strip()
        text = str(_field(article, "content", "") or "").strip()
        if not article_number or not text:
            issues.append("incomplete_article")
        elif article_number in seen_articles:
            issues.append("duplicate_article_number")
        seen_articles.add(article_number)

    return issues


def deduplicate_records(records: Iterable[T]) -> list[T]:
    """Deduplicate by (law_number, year), preserving unkeyed rows.

    Duplicate selection prefers a quality-passed record, then more parsed
    articles, then longer extracted text. Stable input order breaks ties.
    """
    selected: dict[tuple[str, str], tuple[int, T]] = {}
    unkeyed: list[T] = []

    def score(item: T) -> tuple[int, int, int]:
        articles = _field(item, "articles", []) or []
        raw_text = str(_field(item, "raw_text", "") or "")
        return (int(bool(_field(item, "quality_passed", False))), len(articles), len(raw_text))

    for index, record in enumerate(records):
        number = str(_field(record, "law_number", "") or "").strip()
        year = str(_field(record, "year", "") or "").strip()
        if not number or not year:
            unkeyed.append(record)
            continue
        key = (number, year)
        previous = selected.get(key)
        if previous is None:
            selected[key] = (index, record)
            continue
        logger.warning(
            json.dumps(
                {"event": "duplicate_law_key", "law_number": number, "year": year},
                ensure_ascii=False,
            )
        )
        if score(record) > score(previous[1]):
            selected[key] = (index, record)

    keyed = sorted(selected.values(), key=lambda pair: pair[0])
    return [record for _, record in keyed] + unkeyed


def apply_quality_flags(records: Iterable[T]) -> list[T]:
    """Mark rows with structural issues as not quality-passed and deduplicate keyed records."""
    rows = list(records)
    for record in rows:
        issues = validate_record(record)
        if issues:
            logger.warning(
                json.dumps(
                    {"event": "law_record_validation_failed", "issues": issues},
                    ensure_ascii=False,
                )
            )
            if isinstance(record, dict):
                record["quality_passed"] = False
                record["quality_issues"] = issues
            else:
                record.quality_passed = False  # type: ignore[attr-defined]
                record.quality_issues = issues  # type: ignore[attr-defined]
    return deduplicate_records(rows)


def summarize_quality_metrics(records: Iterable[object]) -> dict[str, Any]:
    """Produce an audit-ready quality summary dictionary across a batch of law records."""
    items = list(records)
    issue_counts: Counter[str] = Counter()
    passed_count = 0
    with_articles = 0
    total_articles = 0

    for item in items:
        issues = validate_record(item)
        issue_counts.update(issues)
        articles = _field(item, "articles", []) or []
        total_articles += len(articles)
        if articles:
            with_articles += 1
        if not issues and bool(_field(item, "quality_passed", True)):
            passed_count += 1

    return {
        "total_records": len(items),
        "quality_passed_records": passed_count,
        "records_with_articles": with_articles,
        "records_without_articles": len(items) - with_articles,
        "total_articles": total_articles,
        "issue_breakdown": dict(issue_counts),
    }
