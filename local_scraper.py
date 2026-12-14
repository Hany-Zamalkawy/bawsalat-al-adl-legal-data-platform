"""Local Manshurat scraper, Gazette PDF/OCR text extractor, quality validator, and dataset exporter."""

from __future__ import annotations

import importlib.util
import json
import logging
import re
from collections.abc import Generator
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urljoin

import httpx
import pandas as pd
from bs4 import BeautifulSoup, Tag

from config import LocalPipelineConfig
from law_data_quality import apply_quality_flags, validate_record
from models import Article, LawRecord
from scraper import ScraperSession
from sources_config import get_category_term_map
from text_utils import (
    ArticleParser,
    fix_visual_order_arabic,
    normalize_arabic_digits,
    normalize_arabic_text,
    parse_arabic_date,
    sanitize_filename,
)

logger = logging.getLogger("local_scraper")

RAW_DATA_DIR: Path = LocalPipelineConfig.RAW_DATA_DIR
PROCESSED_DATA_DIR: Path = LocalPipelineConfig.PROCESSED_DATA_DIR
BASE_URL: str = LocalPipelineConfig.MANSHURAT_BASE_URL
DEFAULT_CATEGORIES: dict[str, int] = get_category_term_map()

_HTML_PARSER = "lxml" if importlib.util.find_spec("lxml") is not None else "html.parser"
_MIN_NATIVE_PDF_WORDS = 30


class PDFExtractor:
    """Extract text from legal PDFs using native PDF text (+ visual-order reshaping) and Tesseract OCR fallback."""

    @staticmethod
    def extract_text(
        pdf_path: Path,
        enable_ocr: bool | None = None,
        ocr_language: str | None = None,
        ocr_max_pages: int | None = None,
    ) -> tuple[str, bool]:
        if not pdf_path.exists():
            return "", False

        use_ocr = (
            LocalPipelineConfig.ENABLE_OCR_FALLBACK
            if enable_ocr is None
            else enable_ocr
        )
        lang = ocr_language or LocalPipelineConfig.OCR_LANGUAGE
        max_pages = ocr_max_pages or LocalPipelineConfig.OCR_MAX_PAGES

        extracted_text = ""
        try:
            import pdfplumber

            with pdfplumber.open(pdf_path) as pdf:
                pages_text = [
                    page_text
                    for page in pdf.pages
                    if (page_text := page.extract_text())
                ]
                extracted_text = "\n".join(pages_text).strip()
        except Exception as exc:
            logger.debug("Native PDF extraction failed on %s: %s", pdf_path.name, exc)

        if extracted_text:
            extracted_text, _ = fix_visual_order_arabic(extracted_text)

        if len(extracted_text.split()) > _MIN_NATIVE_PDF_WORDS or not use_ocr:
            return extracted_text, False

        logger.info(
            "PDF %s has insufficient native text; running OCR fallback...",
            pdf_path.name,
        )
        try:
            import fitz
            import pytesseract
            from PIL import Image

            ocr_pages: list[str] = []
            with fitz.open(pdf_path) as document:
                for page in document[:max_pages]:
                    pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                    image = Image.frombytes(
                        "RGB", (pixmap.width, pixmap.height), pixmap.samples
                    )
                    recognized = pytesseract.image_to_string(image, lang=lang)
                    if recognized:
                        ocr_pages.append(recognized)

            if ocr_pages:
                full_ocr_text = "\n".join(ocr_pages).strip()
                logger.info(
                    "OCR extracted %d characters from %s",
                    len(full_ocr_text),
                    pdf_path.name,
                )
                return full_ocr_text, True
        except Exception as ocr_err:
            logger.warning("OCR fallback unavailable or failed on %s: %s", pdf_path.name, ocr_err)

        return extracted_text, False


def _extract_inline_metadata(container: Tag) -> tuple[str, int]:
    """Extract (law_number, year) from Manshurat inline-info metadata blocks."""
    law_number = ""
    year = 0

    for info in container.select("div.inline-info"):
        label_div = info.find("div", class_="label-inline")
        if not label_div:
            continue

        label = label_div.get_text(strip=True)
        raw_val = (
            info.get_text(separator=" ", strip=True)
            .replace(label, "", 1)
            .strip()
            .lstrip("\u00a0")
            .strip()
        )
        cleaned_val = normalize_arabic_digits(raw_val)

        if ("رقم الوثيقة" in label or "رقم الدعوى" in label) and cleaned_val and not law_number:
            law_number = cleaned_val
        elif ("سنة الإصدار" in label or "السنة القضائية" in label) and not year:
            try:
                year = int(cleaned_val)
            except ValueError:
                continue

    return law_number, year


def _extract_pdf_url(soup: BeautifulSoup, base_url: str) -> str | None:
    """Locate a direct PDF download link or embedded viewer URL on a Manshurat page."""
    dl_div = soup.find("div", class_="download-link")
    if not dl_div:
        return None

    pdf_anchor = dl_div.find("a", href=re.compile(r"/file/\d+/download"))
    if pdf_anchor and pdf_anchor.get("href"):
        return urljoin(base_url, pdf_anchor["href"])

    iframe = soup.find("iframe", class_="gdoc-field")
    if iframe and iframe.get("src"):
        match = re.search(r"url=([^&]+)", iframe["src"])
        if match:
            return unquote(match.group(1))

    return None


class LocalScraper:
    """Scrape Manshurat categories, extract/reshape text & articles, and validate quality locally."""

    def __init__(
        self,
        delay_min: float = 1.0,
        delay_max: float = 2.0,
        raw_data_dir: Path | None = None,
        base_url: str = BASE_URL,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.raw_data_dir = raw_data_dir or RAW_DATA_DIR
        self.session = ScraperSession(
            delay_min=delay_min,
            delay_max=delay_max,
            connect_timeout=15.0,
            read_timeout=30.0,
        )

    def fetch_url(self, url: str) -> httpx.Response:
        return self.session.get(url)

    def download_pdf(self, pdf_url: str, filename_prefix: str) -> Path | None:
        try:
            self.raw_data_dir.mkdir(parents=True, exist_ok=True)
            safe_name = f"{sanitize_filename(filename_prefix)}.pdf"
            target = self.raw_data_dir / safe_name

            if target.exists() and target.stat().st_size > 0:
                logger.info("Using cached PDF: %s", target.name)
                return target

            response = self.fetch_url(pdf_url)
            target.write_bytes(response.content)
            logger.info("Downloaded PDF: %s (%d bytes)", target.name, len(response.content))
            return target
        except Exception as exc:
            logger.warning("PDF download failed (%s): %s", pdf_url, exc)
            return None

    def scrape_law_detail(self, stub: dict[str, Any]) -> LawRecord | None:
        url = stub["detail_url"]
        try:
            response = self.fetch_url(url)
        except Exception as exc:
            logger.error("Detail page fetch error for %s: %s", url, exc)
            return None

        soup = BeautifulSoup(response.text, _HTML_PARSER)

        title = stub.get("title", "")
        if not title and (h2 := soup.find("h2")):
            title = h2.get_text(strip=True)

        pdf_url = _extract_pdf_url(soup, self.base_url)

        issue_date: str | None = None
        if sidebar := soup.find("div", class_="ds-sidebar"):
            sidebar_text = sidebar.get_text(separator="\n", strip=True)
            match = re.search(r"تاريخ إصدار[^\n]*\n(.+?)(?:\n|$)", sidebar_text)
            if match:
                raw_date = match.group(1).strip()
                issue_date = parse_arabic_date(raw_date) or raw_date

        inline_number, inline_year = _extract_inline_metadata(soup)
        law_number = stub.get("law_number") or inline_number
        year = stub.get("year") or inline_year

        raw_text = ""
        if main_div := soup.find("div", class_="ds-main"):
            for tag in main_div.find_all(["iframe", "script", "style"]):
                tag.decompose()
            raw_text = main_div.get_text(separator="\n", strip=True)

        category = stub.get("category", "قانون")
        doc_identifier = law_number or stub.get("node_id") or "doc"
        filename_prefix = sanitize_filename(f"{category}_{year or 'unknown'}_{doc_identifier}")

        local_raw_path: str | None = None
        is_ocr = False

        if pdf_url:
            downloaded = self.download_pdf(pdf_url, filename_prefix)
            if downloaded:
                local_raw_path = str(downloaded)
                if len(raw_text.split()) < _MIN_NATIVE_PDF_WORDS:
                    pdf_text, is_ocr = PDFExtractor.extract_text(downloaded)
                    if pdf_text:
                        raw_text = pdf_text

        raw_text, was_reshaped = fix_visual_order_arabic(raw_text)

        if not local_raw_path and raw_text:
            self.raw_data_dir.mkdir(parents=True, exist_ok=True)
            raw_txt_path = self.raw_data_dir / f"{filename_prefix}.txt"
            raw_txt_path.write_text(raw_text, encoding="utf-8")
            local_raw_path = str(raw_txt_path)

        normalized_text = normalize_arabic_text(raw_text)
        articles: list[Article] = ArticleParser.parse(raw_text)
        word_count = len(normalized_text.split()) if normalized_text else 0
        quality_passed = (
            word_count >= LocalPipelineConfig.MIN_LAW_WORD_COUNT or len(articles) > 0
        )

        record = LawRecord(
            law_number=str(law_number or stub.get("node_id", "")),
            year=int(year or datetime.now().year),
            title=title,
            category=category,
            status="ساري",
            issue_date=issue_date,
            source_url=url,
            pdf_url=pdf_url,
            local_raw_path=local_raw_path,
            raw_text=raw_text,
            is_ocr=is_ocr,
            was_reshaped=was_reshaped,
            quality_passed=quality_passed,
            articles=articles,
        )
        issues = validate_record(record)
        if issues:
            record.quality_passed = False
            record.quality_issues = issues
        return record

    def scrape_stubs(
        self,
        category_name: str,
        term_id: int,
        max_pages: int = 1,
    ) -> Generator[dict[str, Any], None, None]:
        for page in range(max_pages):
            url = f"{self.base_url}/taxonomy/term/{term_id}?page={page}"
            logger.info("Browsing %s (page %d)...", category_name, page)
            try:
                response = self.fetch_url(url)
            except Exception as exc:
                logger.error("Category listing fetch failed (%s): %s", url, exc)
                break

            soup = BeautifulSoup(response.text, _HTML_PARSER)
            items = soup.select("div.nodes-list-item")
            if not items:
                break

            for item in items:
                h2 = item.find("h2")
                anchor = h2.find("a") if h2 else None
                if not anchor or not anchor.get("href"):
                    continue

                title = anchor.get_text(strip=True)
                detail_url = urljoin(self.base_url, anchor["href"])
                node_match = re.search(r"/node/(\d+)", detail_url)
                node_id = node_match.group(1) if node_match else ""
                law_number, year = _extract_inline_metadata(item)

                yield {
                    "node_id": node_id,
                    "title": title,
                    "detail_url": detail_url,
                    "category": category_name,
                    "law_number": law_number,
                    "year": year,
                }

            if not soup.find("li", class_="pager-next"):
                break

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> LocalScraper:
        return self

    def __exit__(self, *args) -> None:
        self.close()


def save_processed_datasets(
    records: list[LawRecord],
    output_dir: Path | None = None,
) -> dict[str, Path]:
    """Validate, deduplicate, and export structured law/article records to JSON, Excel, and CSV."""
    if not records:
        logger.warning("No records available to export.")
        return {}

    validated_records = apply_quality_flags(records)

    target_dir = output_dir or PROCESSED_DATA_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = target_dir / f"laws_structured_{timestamp}.json"
    excel_path = target_dir / "egyptian_laws_dataset.xlsx"
    csv_path = target_dir / f"laws_summary_{timestamp}.csv"

    data_dicts = [record.to_dict() for record in validated_records]
    json_path.write_text(
        json.dumps(data_dicts, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    laws_rows: list[dict[str, Any]] = []
    articles_rows: list[dict[str, Any]] = []

    for record in validated_records:
        laws_rows.append(
            {
                "law_number": record.law_number,
                "year": record.year,
                "title": record.title,
                "category": record.category,
                "status": record.status,
                "issue_date": record.issue_date,
                "source_url": record.source_url,
                "pdf_url": record.pdf_url,
                "local_raw_path": record.local_raw_path,
                "article_count": len(record.articles),
                "is_ocr": record.is_ocr,
                "was_reshaped": record.was_reshaped,
                "quality_passed": record.quality_passed,
                "quality_issues": ",".join(record.quality_issues),
                "scraped_at": record.scraped_at,
            }
        )
        for article in record.articles:
            articles_rows.append(
                {
                    "law_number": record.law_number,
                    "year": record.year,
                    "law_title": record.title,
                    "category": record.category,
                    "article_number": article.article_number,
                    "article_content": article.content,
                }
            )

    df_laws = pd.DataFrame(laws_rows)
    df_articles = pd.DataFrame(articles_rows)

    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        df_laws.to_excel(writer, sheet_name="Laws", index=False)
        df_articles.to_excel(writer, sheet_name="Articles", index=False)

    df_laws.to_csv(csv_path, index=False, encoding="utf-8-sig")

    logger.info(
        "Exported datasets: %s, %s, %s",
        json_path.name,
        excel_path.name,
        csv_path.name,
    )
    return {
        "json": json_path,
        "excel": excel_path,
        "csv": csv_path,
    }


def run_local_scraping(
    limit_per_category: int = LocalPipelineConfig.LIMIT_PER_CATEGORY,
    max_pages: int = LocalPipelineConfig.MAX_PAGES,
    categories: dict[str, int] | None = None,
) -> tuple[list[LawRecord], dict[str, Path]]:
    """Traverse configured Manshurat categories and write deduplicated processed datasets locally."""
    active_categories = categories or DEFAULT_CATEGORIES
    records: list[LawRecord] = []

    with LocalScraper() as scraper:
        for category_name, term_id in active_categories.items():
            count = 0
            for stub in scraper.scrape_stubs(category_name, term_id, max_pages=max_pages):
                logger.info("Scraping [%s]: %s", stub["category"], stub["title"][:60])
                record = scraper.scrape_law_detail(stub)
                if record is not None:
                    records.append(record)
                    count += 1
                if count >= limit_per_category:
                    break

    cleaned_records = apply_quality_flags(records)
    saved_files = save_processed_datasets(cleaned_records)
    return cleaned_records, saved_files
