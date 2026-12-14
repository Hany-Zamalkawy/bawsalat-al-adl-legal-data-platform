"""Unit tests for Arabic text normalization, article segmentation, date parsing, and filenames."""

from text_utils import (
    ArticleParser,
    build_cached_pdf_name,
    normalize_arabic_digits,
    normalize_arabic_text,
    parse_arabic_date,
    sanitize_filename,
)


def test_normalize_arabic_digits():
    assert normalize_arabic_digits("قانون رقم ١٤ لسنة ٢٠٢٥") == "قانون رقم 14 لسنة 2025"


def test_normalize_arabic_text_removes_diacritics_tatweel_and_unifies_alef():
    raw = "المـادَّةُ الأُولَى: إِنَّ أَحْكَامَ هٰذَا القَانُونِ تسري."
    normalized = normalize_arabic_text(raw)
    assert "ـ" not in normalized
    assert "َّ" not in normalized
    assert normalized.startswith("المادة الاولى: ان احكام هذا القانون")


def test_parse_arabic_date_formats():
    assert parse_arabic_date("15 مارس 2021") == "2021-03-15"
    assert parse_arabic_date("١٥ أكتوبر ٢٠٢٤") == "2024-10-15"
    assert parse_arabic_date("2025/04/09") == "2025-04-09"
    assert parse_arabic_date("09-04-2025") == "2025-04-09"
    assert parse_arabic_date("غير معروف") is None
    assert parse_arabic_date("") is None


def test_filename_helpers_handle_slashes_and_arabic_spaces():
    assert sanitize_filename("14/2025 مكرر") == "14_2025_مكرر"
    assert build_cached_pdf_name(2025, "14/2025") == "2025_14_2025.pdf"


def test_article_parser_handles_ordinals_diacritics_eastern_digits_and_mokarrar():
    sample_law = """
    ديباجة القرار الجمهوري بإصدار القانون
    المادَّةُ الأُولَى
    يُعمل بأحكام قانون العمل المرافق.
    مادة (٢)
    يلغى كل حكم يخالف أحكام هذا القانون.
    مادة (12 مكرر)
    تستحق العاملة إجازة وضع مدفوعة الأجر.
    """
    articles = ArticleParser.parse(sample_law)

    assert len(articles) == 3
    assert [a.article_number for a in articles] == ["1", "2", "12 مكرر"]
    assert "يُعمل بأحكام قانون العمل المرافق." in articles[0].content
    assert "يلغى كل حكم يخالف" in articles[1].content
    assert "تستحق العاملة إجازة وضع" in articles[2].content


def test_article_parser_returns_empty_list_when_no_headers_exist():
    assert ArticleParser.parse("") == []
    assert ArticleParser.parse("هذا النص مجرد مذكرة إيضاحية بدون مواد مرقمة.") == []
