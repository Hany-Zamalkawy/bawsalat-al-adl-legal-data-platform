"""Pure domain services for legal temporal status, natural article diffing, RRF fusion, and SCD2 queries."""

from __future__ import annotations

from datetime import date
from difflib import SequenceMatcher
from typing import Any

from text_utils import article_sort_key, normalize_article_key


def temporal_status(version: dict[str, Any], as_of: date) -> str:
    """
    Evaluate the legal effective status of a statutory snapshot as of `as_of`.

    Never asserts `effective` if `is_verified` is False or `effective_from` is missing.
    """
    if not version.get("is_verified"):
        return "unverified"
    start = version.get("effective_from")
    end = version.get("effective_to")
    if isinstance(start, str):
        start = date.fromisoformat(start)
    if isinstance(end, str):
        end = date.fromisoformat(end)
    if start is None:
        return "unknown"
    if start > as_of:
        return "not_yet_effective"
    if end is not None and end < as_of:
        return "expired"
    return "effective"


def compare_text(old_text: str, new_text: str) -> list[dict[str, str]]:
    """Return a readable line diff; never describe it as legal effect interpretation."""
    old_lines, new_lines = old_text.splitlines(), new_text.splitlines()
    out: list[dict[str, str]] = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(a=old_lines, b=new_lines).get_opcodes():
        if tag == "equal":
            continue
        if tag in ("delete", "replace"):
            out.extend({"change": "removed", "text": line} for line in old_lines[i1:i2])
        if tag in ("insert", "replace"):
            out.extend({"change": "added", "text": line} for line in new_lines[j1:j2])
    return out


def compare_article_maps(
    old_articles: list[dict[str, Any]],
    new_articles: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Compare two lists of articles aligned by canonical article key and ordered
    in natural Egyptian statutory order ('الأولى', '1', '1 مكرر', '2', '10', '100').
    """
    old_by_key: dict[str, dict[str, Any]] = {}
    new_by_key: dict[str, dict[str, Any]] = {}

    for item in old_articles:
        num = str(item["article_number"])
        key = normalize_article_key(num) or num
        old_by_key[key] = item

    for item in new_articles:
        num = str(item["article_number"])
        key = normalize_article_key(num) or num
        new_by_key[key] = item

    all_keys = sorted(set(old_by_key) | set(new_by_key), key=article_sort_key)

    changes: list[dict[str, Any]] = []
    counts = {"added": 0, "missing_in_new_record": 0, "text_changed": 0, "unchanged": 0}

    for key in all_keys:
        old_item = old_by_key.get(key)
        new_item = new_by_key.get(key)

        if old_item is None and new_item is not None:
            counts["added"] += 1
            changes.append(
                {
                    "article_number": str(new_item["article_number"]),
                    "canonical_key": key,
                    "change": "added",
                    "old_text": None,
                    "new_text": new_item["content"],
                }
            )
        elif new_item is None and old_item is not None:
            counts["missing_in_new_record"] += 1
            changes.append(
                {
                    "article_number": str(old_item["article_number"]),
                    "canonical_key": key,
                    "change": "missing_in_new_record",
                    "old_text": old_item["content"],
                    "new_text": None,
                }
            )
        elif old_item is not None and new_item is not None:
            if old_item["content"].strip() != new_item["content"].strip():
                counts["text_changed"] += 1
                changes.append(
                    {
                        "article_number": str(new_item["article_number"]),
                        "canonical_key": key,
                        "change": "text_changed",
                        "old_text": old_item["content"],
                        "new_text": new_item["content"],
                        "diff": compare_text(old_item["content"], new_item["content"]),
                    }
                )
            else:
                counts["unchanged"] += 1

    return {"summary": counts, "article_changes": changes}


def reciprocal_rank_fusion(
    lexical: list[dict[str, Any]],
    semantic: list[dict[str, Any]] | None,
    limit: int = 8,
    rrf_k: int = 60,
) -> tuple[list[dict[str, Any]], str]:
    """Fuse lexical and vector retrieval lists deterministically using Reciprocal Rank Fusion."""
    if not semantic:
        return lexical[:limit], "keyword_arabic_normalized"

    combined: dict[str, dict[str, Any]] = {}
    for rank, item in enumerate(semantic, start=1):
        key = str(item["version_id"])
        combined[key] = {**item, "rrf_score": round(1.0 / (rrf_k + rank), 6)}

    for rank, item in enumerate(lexical, start=1):
        key = str(item["version_id"])
        if key in combined:
            combined[key]["rrf_score"] = round(
                combined[key]["rrf_score"] + 1.0 / (rrf_k + rank), 6
            )
        else:
            combined[key] = {**item, "rrf_score": round(1.0 / (rrf_k + rank), 6)}

    ranked = sorted(combined.values(), key=lambda row: row["rrf_score"], reverse=True)
    return ranked[:limit], "hybrid_rrf"
