"""Web scraper for Egyptian laws and decrees (index, detail pages, and PDF attachments)."""

from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import random
import time
from collections.abc import Generator
from pathlib import Path
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from config import ScraperConfig, setup_logging
from models import Article, Law, LawStub
from text_utils import ArticleParser, build_cached_pdf_name, parse_arabic_date

logger = logging.getLogger(__name__)

_HTTP2_AVAILABLE = importlib.util.find_spec("h2") is not None
_HTML_PARSER = "lxml" if importlib.util.find_spec("lxml") is not None else "html.parser"

# Backward-compatible alias for internal callers/tests.
_parse_arabic_date = parse_arabic_date


class ScraperSession:
    """HTTP client wrapper providing User-Agent rotation, rate-limiting, and exponential retry."""

    def __init__(
        self,
        delay_min: float | None = None,
        delay_max: float | None = None,
        connect_timeout: float | None = None,
        read_timeout: float | None = None,
    ) -> None:
        self._ua_pool = ScraperConfig.USER_AGENTS.copy()
        self.delay_min = (
            ScraperConfig.REQUEST_DELAY_MIN if delay_min is None else delay_min
        )
        self.delay_max = (
            ScraperConfig.REQUEST_DELAY_MAX if delay_max is None else delay_max
        )
        resolved_read = read_timeout or ScraperConfig.READ_TIMEOUT
        resolved_connect = connect_timeout or ScraperConfig.CONNECT_TIMEOUT
        self.client = httpx.Client(
            follow_redirects=True,
            timeout=httpx.Timeout(
                resolved_read,
                connect=resolved_connect,
            ),
            headers=self._build_headers(),
            http2=_HTTP2_AVAILABLE,
        )

    def _build_headers(self) -> dict[str, str]:
        return {
            "User-Agent": random.choice(self._ua_pool),
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,*/*;q=0.8"
            ),
            "Accept-Language": "ar,en-US;q=0.9,en;q=0.8",
            "DNT": "1",
        }

    def _rotate_ua(self) -> None:
        self.client.headers["User-Agent"] = random.choice(self._ua_pool)

    def _sleep(self) -> None:
        if self.delay_max <= 0:
            return
        delay = random.uniform(self.delay_min, max(self.delay_min, self.delay_max))
        logger.debug("Rate-limit delay: %.2f s", delay)
        time.sleep(delay)

    @retry(
        retry=retry_if_exception_type(
            (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError)
        ),
        stop=stop_after_attempt(ScraperConfig.MAX_RETRIES),
        wait=wait_exponential(
            multiplier=ScraperConfig.BACKOFF_BASE,
            max=ScraperConfig.BACKOFF_MAX,
        ),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def get(self, url: str, **kwargs) -> httpx.Response:
        """Send an HTTP GET request with automatic retry and User-Agent rotation."""
        self._rotate_ua()
        self._sleep()
        logger.info("GET %s", url)
        response = self.client.get(url, **kwargs)
        response.raise_for_status()
        return response

    def close(self) -> None:
        self.client.close()

    def __enter__(self) -> ScraperSession:
        return self

    def __exit__(self, *args) -> None:
        self.close()


def _playwright_get_html(url: str) -> str:
    """Fetch a JavaScript-rendered page via headless Chromium when standard HTTP returns 403."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "playwright is not installed. Run: pip install playwright && playwright install chromium"
        ) from exc

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(user_agent=random.choice(ScraperConfig.USER_AGENTS))
            page.goto(url, wait_until="networkidle", timeout=60_000)
            return page.content()
        finally:
            browser.close()


class LawIndexScraper:
    """Paginate through law listing pages and yield LawStub records."""

    def __init__(
        self,
        session: ScraperSession,
        years: list[int] | None = None,
    ) -> None:
        self.session = session
        self.years = years

    def _build_list_url(self, page: int = 1, year: int | None = None) -> str:
        url = f"{ScraperConfig.LAWS_LIST_URL}?page={page}"
        if year:
            url += f"&year={year}"
        return url

    def _parse_index_soup(self, soup: BeautifulSoup, base_url: str) -> list[LawStub]:
        stubs: list[LawStub] = []
        for row in soup.select("table.laws-table tbody tr"):
            cells = row.find_all("td")
            if len(cells) < 4:
                continue

            link_tag = cells[1].find("a")
            href = link_tag.get("href") if link_tag else None
            if not link_tag or not href:
                continue

            try:
                year_text = cells[2].get_text(strip=True)
                stubs.append(
                    LawStub(
                        law_number=cells[0].get_text(strip=True),
                        year=int(year_text) if year_text else 0,
                        title=link_tag.get_text(strip=True),
                        category=cells[3].get_text(strip=True),
                        detail_url=urljoin(base_url, href),
                    )
                )
            except (ValueError, IndexError, KeyError) as exc:
                logger.warning("Skipping malformed index row: %s", exc)

        return stubs

    def _parse_index_page(self, html: str, base_url: str) -> list[LawStub]:
        soup = BeautifulSoup(html, _HTML_PARSER)
        return self._parse_index_soup(soup, base_url)

    @staticmethod
    def _has_next_page(soup: BeautifulSoup) -> bool:
        return soup.select_one("a.pagination-next, li.next a, a[rel='next']") is not None

    def iter_stubs(self) -> Generator[LawStub, None, None]:
        year_list: list[int | None] = list(self.years) if self.years else [None]

        for year in year_list:
            page = 1
            while True:
                url = self._build_list_url(page=page, year=year)
                try:
                    response = self.session.get(url)
                except Exception as exc:
                    logger.error("Failed to fetch index page %s: %s", url, exc)
                    break

                soup = BeautifulSoup(response.text, _HTML_PARSER)
                stubs = self._parse_index_soup(soup, url)
                logger.info("Page %d | year=%s | found %d stubs", page, year, len(stubs))

                yield from stubs

                if not stubs or not self._has_next_page(soup):
                    break
                page += 1


class LawDetailScraper:
    """Fetch an individual law page and extract structured metadata and articles."""

    def __init__(self, session: ScraperSession) -> None:
        self.session = session

    @staticmethod
    def _extract_metadata(soup: BeautifulSoup, url: str) -> dict[str, str | None]:
        date_tag = soup.select_one(".law-issue-date, span[data-field='issue_date']")
        issue_date = (
            parse_arabic_date(date_tag.get_text(strip=True)) if date_tag else None
        )

        status_tag = soup.select_one(".law-status, span[data-field='status']")
        status = "ساري"
        if status_tag:
            raw_status = status_tag.get_text(strip=True)
            if "ملغي" in raw_status or "مُلغى" in raw_status:
                status = "ملغي"

        pdf_tag = soup.select_one("a[href$='.pdf'], a.download-pdf")
        pdf_href = pdf_tag.get("href") if pdf_tag else None
        pdf_url = urljoin(url, pdf_href) if pdf_href else None

        text_container = soup.select_one(
            ".law-content, article.law-body, div#law-text"
        )
        raw_text = (
            text_container.get_text(separator="\n", strip=True)
            if text_container
            else ""
        )

        return {
            "issue_date": issue_date,
            "status": status,
            "pdf_url": pdf_url,
            "raw_text": raw_text,
        }

    def scrape(self, stub: LawStub) -> Law | None:
        url = stub.detail_url
        try:
            html = self.session.get(url).text
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 403:
                logger.warning("HTTP 403 on %s; retrying with Playwright", url)
                try:
                    html = _playwright_get_html(url)
                except Exception as pw_exc:
                    logger.error("Playwright fallback failed for %s: %s", url, pw_exc)
                    return None
            else:
                logger.error("HTTP %s on %s", exc.response.status_code, url)
                return None
        except Exception as exc:
            logger.error("Failed to fetch detail page %s: %s", url, exc)
            return None

        soup = BeautifulSoup(html, _HTML_PARSER)
        meta = self._extract_metadata(soup, url)
        raw_text = meta["raw_text"] or ""
        articles: list[Article] = ArticleParser.parse(raw_text) if raw_text else []

        law = Law(
            law_number=stub.law_number,
            year=stub.year,
            title=stub.title,
            category=stub.category,
            status=meta["status"] or "ساري",
            issue_date=meta["issue_date"],
            source_url=url,
            pdf_url=meta["pdf_url"],
            raw_text=raw_text,
            articles=articles,
        )
        logger.info(
            "Scraped law %s/%s (%d articles)",
            stub.law_number,
            stub.year,
            len(articles),
        )
        return law


class PDFDownloader:
    """Download PDF attachments into a deterministic local cache directory."""

    def __init__(
        self,
        session: ScraperSession,
        cache_dir: Path | None = None,
    ) -> None:
        self.session = session
        self.cache_dir = cache_dir or ScraperConfig.CACHE_DIR

    def download(self, pdf_url: str, law_number: str, year: int) -> Path | None:
        safe_name = build_cached_pdf_name(year, law_number)
        dest = self.cache_dir / str(year) / safe_name
        dest.parent.mkdir(parents=True, exist_ok=True)

        if dest.exists() and dest.stat().st_size > 0:
            logger.debug("PDF already cached: %s", dest)
            return dest

        try:
            response = self.session.get(pdf_url)
            dest.write_bytes(response.content)
            logger.info("Downloaded PDF -> %s (%d bytes)", dest, len(response.content))
            return dest
        except Exception as exc:
            logger.error("PDF download failed for %s: %s", pdf_url, exc)
            return None


def run_scraper(
    years: list[int] | None = None,
    output_path: Path = Path("output/laws.jsonl"),
    skip_existing: set[tuple[str, int]] | None = None,
) -> list[Law]:
    """Run index + detail scraping and append newly discovered laws to a JSONL file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    existing_keys = skip_existing or set()
    scraped: list[Law] = []

    with ScraperSession() as session:
        index_scraper = LawIndexScraper(session, years=years)
        detail_scraper = LawDetailScraper(session)
        pdf_downloader = PDFDownloader(session)

        for stub in index_scraper.iter_stubs():
            key = (stub.law_number, stub.year)
            if key in existing_keys:
                logger.info("Skipping already-ingested law %s/%s", *key)
                continue

            law = detail_scraper.scrape(stub)
            if law is None:
                continue

            if law.pdf_url:
                pdf_downloader.download(law.pdf_url, law.law_number, law.year)

            with output_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(law.to_dict(), ensure_ascii=False) + "\n")

            scraped.append(law)

    logger.info("Scraping complete. New laws scraped: %d", len(scraped))
    return scraped


def parse_years(value: str) -> list[int]:
    """Parse a comma-separated list of positive year integers for CLI options."""
    try:
        parts = [part.strip() for part in value.split(",")]
        if not parts or any(not part for part in parts):
            raise ValueError
        years = [int(part) for part in parts]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "enter comma-separated positive years, for example 2023,2024"
        ) from exc

    if any(year < 1 for year in years):
        raise argparse.ArgumentTypeError("years must be greater than zero")
    return list(dict.fromkeys(years))


def main() -> None:
    setup_logging()
    parser = argparse.ArgumentParser(description="Egyptian Laws Scraper")
    parser.add_argument(
        "--years",
        type=parse_years,
        default=None,
        help="Comma-separated years, e.g. 2023,2024. Omit for all years.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("output/laws.jsonl"),
        help="Output JSONL file path.",
    )
    args = parser.parse_args()
    run_scraper(years=args.years, output_path=args.output)


if __name__ == "__main__":
    main()
