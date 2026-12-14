"""Tests for SCD Type 2 effective-date windows, Gazette visual-order decoding, and natural article sorting."""

import json
from datetime import date
from pathlib import Path

from pipeline.corpus_analytics import (
    build_scd2_windows,
    profile_local_datasets,
    resolve_version_in_force,
)
from text_utils import (
    article_sort_key,
    fix_visual_order_arabic,
    is_visual_order_arabic,
    normalize_arabic_search_query,
    normalize_article_key,
)

ROOT = Path(__file__).resolve().parents[1]


def test_visual_order_gazette_arabic_reshaper_decodes_presentation_forms():
    visual_line = "٢٠٢٥ ﺔﻨﺴﻟ ١٤ ﻢﻗﺭ ﻥﻮﻧﺎﻗ\n( ﱃﻭﻷﺍ ﺓﺩﺎﳌﺍ )"
    assert is_visual_order_arabic(visual_line) is True

    decoded, reshaped = fix_visual_order_arabic(visual_line)
    assert reshaped is True
    assert "قانون رقم ١٤ لسنة ٢٠٢٥" in decoded
    assert "المادة الأولى" in decoded

    # Normal logical UTF-8 Arabic must remain untouched
    logical = "قانون العمل الجديد رقم 14 لسنة 2025 - المادة الأولى"
    unchanged, flag = fix_visual_order_arabic(logical)
    assert flag is False
    assert unchanged == logical


def test_natural_statutory_article_keys_and_sorting():
    assert normalize_article_key("05") == "5"
    assert normalize_article_key("١٢٤") == "124"
    assert normalize_article_key("11 مكرر") == "11-1"
    assert normalize_article_key("18 مكرر ثانيا") == "18-2"
    assert normalize_article_key("12 مكرر ب") == "12-2"
    assert normalize_article_key("الأولى") == "ord-1"

    unordered = ["100", "2", "10", "1 مكرر ب", "1", "1 مكرر", "الأولى"]
    ordered = sorted(unordered, key=article_sort_key)
    assert ordered == ["الأولى", "1", "1 مكرر", "1 مكرر ب", "2", "10", "100"]


def test_arabic_search_query_folding():
    q1 = normalize_arabic_search_query("الإجـازَةُ السَّنَوِيَّةُ ١٤٧")
    q2 = normalize_arabic_search_query("الاجازه السنويه 147")
    assert q1 == q2


def test_scd2_windows_and_point_in_time_in_force_resolution():
    chains_path = ROOT / "Datasets" / "amendment_chains.json"
    chains = json.loads(chains_path.read_text(encoding="utf-8"))
    windows = build_scd2_windows(chains)

    assert len(windows) == 9

    # Unknown date document (reg_1120_2024) must NEVER get synthetic valid_from or valid_to
    unknown_rows = [w for w in windows if w["version_doc_id"] == "reg_1120_2024"]
    assert len(unknown_rows) == 1
    assert unknown_rows[0]["date_status"] == "unknown"
    assert unknown_rows[0]["valid_from"] is None
    assert unknown_rows[0]["valid_to"] is None
    assert unknown_rows[0]["is_current_known"] is False

    # Point-in-time Competition Law (law_3_2005) queries:
    # 1. Before law_3_2005 effective date (2005-05-16) -> None
    assert resolve_version_in_force(windows, "law_3_2005", date(2005, 1, 1)) is None

    # 2. In 2007 -> base law_3_2005
    v_2007 = resolve_version_in_force(windows, "law_3_2005", date(2007, 6, 1))
    assert v_2007 is not None
    assert v_2007["version_doc_id"] == "law_3_2005"

    # 3. On 2016-01-01 -> law_56_2014 (effective 2014-07-03 .. 2019-04-08)
    v_2016 = resolve_version_in_force(windows, "law_3_2005", date(2016, 1, 1))
    assert v_2016 is not None
    assert v_2016["version_doc_id"] == "law_56_2014"

    # 4. In 2024 -> law_175_2022 (merger control amendment, open current version)
    v_2024 = resolve_version_in_force(windows, "law_3_2005", date(2024, 5, 1))
    assert v_2024 is not None
    assert v_2024["version_doc_id"] == "law_175_2022"
    assert v_2024["is_current_known"] is True


def test_offline_datasets_profiler_counts_unified_assets():
    profile = profile_local_datasets(ROOT / "Datasets")
    assert profile["citizen_seed_records"] >= 150
    assert profile["priority_laws_count"] >= 30
    assert profile["source_catalog_entries"] >= 80
    assert profile["manshurat_corpus_laws"] >= 10
    assert profile["manshurat_corpus_articles"] >= 350
    assert profile["scd2_windows_count"] == 9
    assert profile["scd2_relations_count"] == 8
