"""Silver/Gold layer PostgreSQL loader with idempotent, atomic law + article upserts."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any

import psycopg2
import psycopg2.extras

from config import BASE_DIR, DBConfig
from text_utils import parse_arabic_date

logger = logging.getLogger(__name__)

psycopg2.extras.register_uuid()

CATEGORY_ALIASES: dict[str, str] = {
    "قرار رئاسي": "قرار",
    "قرار جمهوري": "قرار",
    "قرار وزاري": "قرار",
    "اتفاقية دولية": "اتفاقية",
    "law": "قانون",
    "regulation": "لائحة",
    "decree": "مرسوم",
}
VALID_CATEGORIES: frozenset[str] = frozenset(
    {"قانون", "مرسوم", "قرار", "لائحة", "دستور", "اتفاقية", "أخرى"}
)
VALID_STATUSES: frozenset[str] = frozenset({"ساري", "ملغي", "معدل", "موقوف", "غير متحقق"})


def normalize_category(category: str | None) -> str:
    """Map source-specific category names onto valid PostgreSQL law_category enum values."""
    if not category:
        return "أخرى"
    mapped = CATEGORY_ALIASES.get(category.strip(), category.strip())
    return mapped if mapped in VALID_CATEGORIES else "أخرى"


def normalize_status(status: str | None) -> str:
    """Map status text onto valid PostgreSQL law_status enum values."""
    if not status:
        return "ساري"
    cleaned = status.strip()
    return cleaned if cleaned in {"ساري", "ملغي", "معدل", "موقوف"} else "ساري"


def _parse_iso_date(issue_date: str | None) -> date | None:
    if not issue_date:
        return None
    try:
        return datetime.fromisoformat(issue_date).date()
    except ValueError:
        parsed = parse_arabic_date(issue_date)
        if parsed:
            return datetime.fromisoformat(parsed).date()
        logger.warning("Invalid ISO issue_date %r; storing NULL.", issue_date)
        return None


class DBLoader:
    """Manage PostgreSQL connections, schema bootstrap, and atomic law/article upserts."""

    def __init__(self, dsn: str | None = None) -> None:
        self.dsn = dsn or DBConfig.dsn()
        self._conn: psycopg2.extensions.connection | None = None

    def connect(self) -> None:
        if self._conn is None or self._conn.closed:
            self._conn = psycopg2.connect(self.dsn)
            self._conn.autocommit = False
            logger.info(
                "Connected to PostgreSQL at %s:%s/%s",
                DBConfig.HOST,
                DBConfig.PORT,
                DBConfig.NAME,
            )

    def close(self) -> None:
        if self._conn and not self._conn.closed:
            self._conn.close()
            logger.info("PostgreSQL connection closed.")

    def __enter__(self) -> DBLoader:
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._conn and not self._conn.closed:
            if exc_type:
                self._conn.rollback()
            else:
                self._conn.commit()
        self.close()

    @contextmanager
    def cursor(self) -> Generator[Any, None, None]:
        """Yield a DictCursor wrapped in an atomic commit/rollback transaction."""
        self.connect()
        assert self._conn is not None
        cur = self._conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        try:
            yield cur
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise
        finally:
            cur.close()

    def init_schema(self, schema_path: str | Path = "schema.sql") -> None:
        """Execute schema.sql to initialize tables, indexes, triggers, and views."""
        schema_file = Path(schema_path)
        if not schema_file.is_absolute():
            schema_file = BASE_DIR / schema_file
        sql = schema_file.read_text(encoding="utf-8")
        with self.cursor() as cur:
            cur.execute(sql)
        logger.info("Database schema initialized from %s.", schema_file)

    def get_existing_keys(self) -> set[tuple[str, int]]:
        """Fetch all existing (law_number, year) keys for incremental deduplication."""
        with self.cursor() as cur:
            cur.execute("SELECT law_number, year FROM laws;")
            keys = {(row["law_number"], int(row["year"])) for row in cur.fetchall()}
        logger.info("Found %d existing laws in PostgreSQL.", len(keys))
        return keys

    @staticmethod
    def _execute_upsert_law(
        cur: Any,
        law_number: str,
        year: int,
        title: str,
        category: str,
        status: str,
        issue_date: str | None,
        source_url: str | None,
        pdf_gcs_uri: str | None,
        json_gcs_uri: str | None,
        raw_text: str | None,
    ) -> uuid.UUID:
        safe_category = normalize_category(category)
        safe_status = normalize_status(status)
        parsed_date = _parse_iso_date(issue_date)

        sql = """
            INSERT INTO laws (
                law_number, year, title, category, status,
                issue_date, source_url, pdf_gcs_uri, json_gcs_uri, raw_text
            )
            VALUES (
                %s, %s, %s, %s::law_category, %s::law_status,
                %s, %s, %s, %s, %s
            )
            ON CONFLICT (law_number, year) DO UPDATE
                SET title        = EXCLUDED.title,
                    category     = EXCLUDED.category,
                    status       = EXCLUDED.status,
                    issue_date   = COALESCE(EXCLUDED.issue_date, laws.issue_date),
                    source_url   = COALESCE(EXCLUDED.source_url, laws.source_url),
                    pdf_gcs_uri  = COALESCE(EXCLUDED.pdf_gcs_uri, laws.pdf_gcs_uri),
                    json_gcs_uri = COALESCE(EXCLUDED.json_gcs_uri, laws.json_gcs_uri),
                    raw_text     = COALESCE(NULLIF(EXCLUDED.raw_text, ''), laws.raw_text),
                    updated_at   = now()
            RETURNING law_id;
        """
        cur.execute(
            sql,
            (
                law_number,
                year,
                title,
                safe_category,
                safe_status,
                parsed_date,
                source_url,
                pdf_gcs_uri,
                json_gcs_uri,
                raw_text,
            ),
        )
        row = cur.fetchone()
        law_id: uuid.UUID = row["law_id"] if isinstance(row, dict) else row[0]
        return law_id

    @staticmethod
    def _execute_upsert_articles(
        cur: Any,
        law_id: uuid.UUID,
        articles: list[dict[str, Any]],
    ) -> int:
        if not articles:
            return 0

        sql = """
            INSERT INTO articles (law_id, article_number, content)
            VALUES (%s, %s, %s)
            ON CONFLICT (law_id, article_number)
            DO UPDATE SET content = EXCLUDED.content;
        """
        rows = [
            (str(law_id), str(article["article_number"]), str(article["content"]))
            for article in articles
        ]
        psycopg2.extras.execute_batch(cur, sql, rows, page_size=100)
        return len(rows)

    def upsert_law(
        self,
        law_number: str,
        year: int,
        title: str,
        category: str,
        status: str,
        issue_date: str | None,
        source_url: str | None,
        pdf_gcs_uri: str | None,
        json_gcs_uri: str | None,
        raw_text: str | None,
    ) -> uuid.UUID:
        """Upsert a single law record and return its law_id UUID."""
        with self.cursor() as cur:
            law_id = self._execute_upsert_law(
                cur=cur,
                law_number=law_number,
                year=year,
                title=title,
                category=category,
                status=status,
                issue_date=issue_date,
                source_url=source_url,
                pdf_gcs_uri=pdf_gcs_uri,
                json_gcs_uri=json_gcs_uri,
                raw_text=raw_text,
            )
        logger.debug("Upserted law %s/%s -> law_id=%s", law_number, year, law_id)
        return law_id

    def upsert_articles(
        self,
        law_id: uuid.UUID,
        articles: list[dict[str, Any]],
    ) -> int:
        """Upsert all articles belonging to a law_id."""
        with self.cursor() as cur:
            count = self._execute_upsert_articles(cur, law_id, articles)
        logger.debug("Upserted %d articles for law_id=%s", count, law_id)
        return count

    def load_laws(
        self,
        laws: list[dict[str, Any]],
        pdf_uris: dict[str, str] | None = None,
        json_uris: dict[str, str] | None = None,
    ) -> dict[str, int]:
        """
        Batch-load laws and their articles into PostgreSQL.

        Each law and its child articles are committed atomically so a failed
        article insert cannot leave an incomplete law record behind.
        """
        resolved_pdf_uris = pdf_uris or {}
        resolved_json_uris = json_uris or {}
        stats = {"loaded": 0, "articles_total": 0, "failed": 0}

        for law in laws:
            law_number = str(law["law_number"])
            year = int(law["year"])
            key = f"{law_number}/{year}"

            try:
                with self.cursor() as cur:
                    law_id = self._execute_upsert_law(
                        cur=cur,
                        law_number=law_number,
                        year=year,
                        title=law.get("title", ""),
                        category=law.get("category", "قانون"),
                        status=law.get("status", "ساري"),
                        issue_date=law.get("issue_date"),
                        source_url=law.get("source_url"),
                        pdf_gcs_uri=resolved_pdf_uris.get(key),
                        json_gcs_uri=resolved_json_uris.get(key),
                        raw_text=law.get("raw_text"),
                    )
                    article_count = self._execute_upsert_articles(
                        cur, law_id, law.get("articles", [])
                    )
                stats["loaded"] += 1
                stats["articles_total"] += article_count
            except Exception as exc:
                logger.error("Failed to load law %s: %s", key, exc)
                stats["failed"] += 1

        logger.info(
            "DB load complete: %d laws, %d articles, %d failed",
            stats["loaded"],
            stats["articles_total"],
            stats["failed"],
        )
        return stats

    def log_run(
        self,
        dag_run_id: str,
        laws_checked: int,
        laws_new: int,
        laws_failed: int,
        duration_seconds: float,
        status: str,
        error_message: str | None = None,
    ) -> None:
        """Record pipeline execution metrics in the operational scrape_log table."""
        sql = """
            INSERT INTO scrape_log
                (dag_run_id, laws_checked, laws_new, laws_failed,
                 duration_seconds, status, error_message)
            VALUES (%s, %s, %s, %s, %s, %s, %s);
        """
        with self.cursor() as cur:
            cur.execute(
                sql,
                (
                    dag_run_id,
                    laws_checked,
                    laws_new,
                    laws_failed,
                    duration_seconds,
                    status,
                    error_message,
                ),
            )
        logger.info("Scrape run logged: %s -> %s", dag_run_id, status)
