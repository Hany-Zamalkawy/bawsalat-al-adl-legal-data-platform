"""Unit tests for deterministic law record quality validation, SHA-256 hashing, and deduplication."""

from law_data_quality import (
    apply_quality_flags,
    content_hash,
    deduplicate_records,
    summarize_quality_metrics,
    validate_record,
)


def test_content_hash_is_deterministic_utf8_sha256():
    sample = "المادة (1): العقد شريعة المتعاقدين."
    digest = content_hash(sample)
    assert len(digest) == 64
    assert digest == content_hash(sample)
    assert digest != content_hash(sample + " ")


def test_validate_record_detects_missing_metadata_and_duplicate_articles():
    bad_record = {
        "law_number": "",
        "year": 1750,
        "title": "   ",
        "source_url": "ftp://invalid-url",
        "articles": [
            {"article_number": "1", "content": "نص المادة الأولى"},
            {"article_number": "1", "content": "تكرار نفس الرقم"},
            {"article_number": "2", "content": ""},
        ],
    }
    issues = validate_record(bad_record)
    assert "missing_title" in issues
    assert "missing_law_number" in issues
    assert "invalid_year" in issues
    assert "invalid_source_url" in issues
    assert "duplicate_article_number" in issues
    assert "incomplete_article" in issues


def test_deduplicate_records_prefers_quality_then_article_count_and_keeps_unkeyed():
    low_quality = {
        "law_number": "14",
        "year": 2025,
        "title": "قانون العمل",
        "quality_passed": False,
        "raw_text": "نص طويل جدا لكن لم يجتز الفحص",
        "articles": [{"article_number": "1", "content": "أ"}, {"article_number": "2", "content": "ب"}],
    }
    rich_valid = {
        "law_number": "14",
        "year": 2025,
        "title": "قانون العمل الجديد",
        "quality_passed": True,
        "raw_text": "نص",
        "articles": [
            {"article_number": "1", "content": "أ"},
            {"article_number": "2", "content": "ب"},
            {"article_number": "3", "content": "ج"},
        ],
    }
    unkeyed = {"law_number": "", "year": 2025, "title": "مسودة بدون رقم"}

    deduped = deduplicate_records([low_quality, rich_valid, unkeyed])
    assert len(deduped) == 2
    assert deduped[0]["title"] == "قانون العمل الجديد"
    assert deduped[1]["title"] == "مسودة بدون رقم"


def test_apply_quality_flags_and_summary_metrics():
    rows = [
        {
            "law_number": "3",
            "year": 2005,
            "title": "قانون حماية المنافسة",
            "source_url": "https://manshurat.org/law/3",
            "quality_passed": True,
            "articles": [{"article_number": "1", "content": "حرية المنافسة"}],
        },
        {
            "law_number": "99",
            "year": 2026,
            "title": "",
            "source_url": "https://manshurat.org/law/99",
            "quality_passed": True,
            "articles": [],
        },
    ]
    flagged = apply_quality_flags(rows)
    assert flagged[0]["quality_passed"] is True
    assert flagged[1]["quality_passed"] is False
    assert "missing_title" in flagged[1]["quality_issues"]

    summary = summarize_quality_metrics(flagged)
    assert summary["total_records"] == 2
    assert summary["quality_passed_records"] == 1
    assert summary["records_with_articles"] == 1
    assert summary["total_articles"] == 1
