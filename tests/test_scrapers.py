"""Unit tests for HTML index/detail scrapers, dataset export, and CLI argument parsers."""

import argparse
import json
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from bs4 import BeautifulSoup

from local_scraper import LocalScraper, save_processed_datasets
from main import positive_int
from models import Article, LawRecord, LawStub
from scraper import LawDetailScraper, LawIndexScraper, parse_years


def test_cli_argument_validators():
    assert positive_int("5") == 5
    with pytest.raises(argparse.ArgumentTypeError):
        positive_int("0")
    with pytest.raises(argparse.ArgumentTypeError):
        positive_int("abc")

    assert parse_years("2024, 2025, 2024") == [2024, 2025]
    with pytest.raises(argparse.ArgumentTypeError):
        parse_years("2024,-1")


def test_law_index_scraper_parses_rows_and_pagination():
    html = """
    <html><body>
      <table class="laws-table">
        <tbody>
          <tr>
            <td>14</td>
            <td><a href="/laws/2025/14">قانون العمل الجديد</a></td>
            <td>2025</td>
            <td>قانون</td>
          </tr>
        </tbody>
      </table>
      <a class="pagination-next" href="?page=2">التالي</a>
    </body></html>
    """
    session = MagicMock()
    index_scraper = LawIndexScraper(session=session)
    stubs = index_scraper._parse_index_page(html, "https://www.lawerp.com/laws")

    assert len(stubs) == 1
    assert stubs[0].law_number == "14"
    assert stubs[0].year == 2025
    assert stubs[0].title == "قانون العمل الجديد"
    assert stubs[0].detail_url == "https://www.lawerp.com/laws/2025/14"

    soup = BeautifulSoup(html, "html.parser")
    assert index_scraper._has_next_page(soup) is True


def test_law_detail_scraper_extracts_metadata_and_articles():
    html = """
    <html><body>
      <span class="law-issue-date">15 مارس 2025</span>
      <span class="law-status">ملغي</span>
      <a class="download-pdf" href="/files/law_14_2025.pdf">تحميل</a>
      <div class="law-content">
        المادة الأولى
        تسري أحكام هذا القانون على علاقات العمل.
        مادة (2)
        تختص المحاكم العمالية بنظر المنازعات.
      </div>
    </body></html>
    """
    mock_response = httpx.Response(
        200,
        text=html,
        request=httpx.Request("GET", "https://www.lawerp.com/laws/2025/14"),
    )
    session = MagicMock()
    session.get.return_value = mock_response

    stub = LawStub(
        law_number="14",
        year=2025,
        title="قانون العمل",
        category="قانون",
        detail_url="https://www.lawerp.com/laws/2025/14",
    )
    law = LawDetailScraper(session=session).scrape(stub)

    assert law is not None
    assert law.issue_date == "2025-03-15"
    assert law.status == "ملغي"
    assert law.pdf_url == "https://www.lawerp.com/files/law_14_2025.pdf"
    assert len(law.articles) == 2
    assert law.articles[0].article_number == "1"


def test_local_scraper_parses_manshurat_listing_and_detail(tmp_path: Path):
    listing_html = """
    <div class="nodes-list-item">
      <h2><a href="/node/98765">قانون الإجراءات الجنائية</a></h2>
      <div class="inline-info"><div class="label-inline">رقم الوثيقة</div> ١٧٤</div>
      <div class="inline-info"><div class="label-inline">سنة الإصدار</div> ٢٠٢٥</div>
    </div>
    """
    detail_html = """
    <html><body>
      <div class="ds-sidebar">تاريخ إصدار الوثيقة\n10 أكتوبر 2025</div>
      <div class="ds-main">
        المادة الأولى
        يعمل بأحكام قانون الإجراءات الجنائية المرافق في شأن الدعاوى الجنائية.
        مادة (2)
        على جميع الجهات المختصة تنفيذ هذا القانون من تاريخ نشره بالجريدة الرسمية.
      </div>
    </body></html>
    """
    scraper = LocalScraper(delay_min=0.0, delay_max=0.0, raw_data_dir=tmp_path)
    try:
        scraper.fetch_url = MagicMock(
            side_effect=[
                httpx.Response(200, text=listing_html),
                httpx.Response(200, text=detail_html),
            ]
        )

        stubs = list(scraper.scrape_stubs("قانون", term_id=23, max_pages=1))
        assert len(stubs) == 1
        assert stubs[0]["node_id"] == "98765"
        assert stubs[0]["law_number"] == "174"
        assert stubs[0]["year"] == 2025

        record = scraper.scrape_law_detail(stubs[0])
        assert record is not None
        assert record.law_number == "174"
        assert record.year == 2025
        assert record.issue_date == "2025-10-10"
        assert record.quality_passed is True
        assert len(record.articles) == 2
        assert record.local_raw_path is not None
        assert Path(record.local_raw_path).exists()
    finally:
        scraper.close()


def test_save_processed_datasets_writes_json_csv_and_excel(tmp_path: Path):
    records = [
        LawRecord(
            law_number="14",
            year=2025,
            title="قانون العمل",
            category="قانون",
            status="ساري",
            issue_date="2025-05-01",
            source_url="https://manshurat.org/node/1",
            pdf_url=None,
            local_raw_path=None,
            raw_text="مادة 1 نص المادة",
            articles=[Article(article_number="1", content="مادة 1 نص المادة")],
        )
    ]

    paths = save_processed_datasets(records, output_dir=tmp_path)
    assert set(paths.keys()) == {"json", "excel", "csv"}
    for file_path in paths.values():
        assert file_path.exists()

    exported = json.loads(paths["json"].read_text(encoding="utf-8"))
    assert len(exported) == 1
    assert exported[0]["law_number"] == "14"
    assert len(exported[0]["articles"]) == 1
