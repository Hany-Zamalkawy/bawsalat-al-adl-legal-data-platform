"""Centralized configuration and logging setup for Mizan / Bawsalat Al-Adl Legal Platform."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _env_str(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is None:
        return default
    stripped = value.strip()
    return stripped if stripped else default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw.strip())
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class GCPConfig:
    """Google Cloud Storage Bronze-layer settings."""

    SERVICE_ACCOUNT_KEY: str = _env_str("GCP_KEY_PATH", str(BASE_DIR / "gcp_key.json"))
    PROJECT_ID: str = _env_str("GCP_PROJECT_ID", "your-gcp-project-id")
    RAW_BUCKET: str = _env_str("GCS_RAW_BUCKET", "egypt-laws-raw-data")
    BUCKET_LOCATION: str = _env_str("GCS_BUCKET_LOCATION", "US")
    RAW_JSON_PREFIX: str = "raw/json"
    RAW_PDF_PREFIX: str = "raw/pdf"


class DBConfig:
    """PostgreSQL Silver/Gold warehouse & API connection settings."""

    HOST: str = _env_str("PG_HOST", "localhost")
    PORT: int = _env_int("PG_PORT", 5432)
    NAME: str = _env_str("PG_DB", "egypt_laws")
    USER: str = _env_str("PG_USER", "pipeline")
    PASSWORD: str = _env_str("PG_PASSWORD", "changeme")
    POOL_MIN: int = _env_int("PG_POOL_MIN", 1)
    POOL_MAX: int = _env_int("PG_POOL_MAX", 10)

    @classmethod
    def dsn(cls) -> str:
        """Return a URL-escaped libpq connection string."""
        host = _env_str("PG_HOST", cls.HOST)
        port = _env_int("PG_PORT", cls.PORT)
        name = _env_str("PG_DB", cls.NAME)
        user = _env_str("PG_USER", cls.USER)
        password = _env_str("PG_PASSWORD", cls.PASSWORD)
        return (
            f"postgresql://{quote(user, safe='')}:{quote(password, safe='')}"
            f"@{host}:{port}/{quote(name, safe='')}"
        )


class APIConfig:
    """FastAPI product service, RAG provider, and security settings."""

    TITLE: str = "بوصلة العدل | Bawsalat Al-Adl — Mizan Legal Data Platform"
    VERSION: str = "2.0.0"
    CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in _env_str(
            "CORS_ORIGINS", "http://localhost:5173,http://localhost:8080"
        ).split(",")
        if origin.strip()
    ]
    ADMIN_TOKEN: str = _env_str("ADMIN_TOKEN", "")
    RATE_LIMIT_PER_MINUTE: int = _env_int("API_RATE_LIMIT_PER_MINUTE", 120)
    OPENAI_API_KEY: str = _env_str("OPENAI_API_KEY", "")
    OPENAI_BASE_URL: str = _env_str("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    EMBEDDING_MODEL: str = _env_str("EMBEDDING_MODEL", "text-embedding-3-small")
    LLM_MODEL: str = _env_str("LLM_MODEL", "")


class ScraperConfig:
    """HTTP client, rate-limiting, retry, and caching settings for web scraping."""

    BASE_URL: str = _env_str("SCRAPER_BASE_URL", "https://www.lawerp.com")
    LAWS_LIST_URL: str = f"{BASE_URL.rstrip('/')}/laws"

    CONNECT_TIMEOUT: float = _env_float("HTTP_CONNECT_TIMEOUT", 15.0)
    READ_TIMEOUT: float = _env_float("HTTP_READ_TIMEOUT", 60.0)

    MAX_RETRIES: int = _env_int("HTTP_MAX_RETRIES", 5)
    BACKOFF_BASE: float = _env_float("HTTP_BACKOFF_BASE", 2.0)
    BACKOFF_MAX: float = _env_float("HTTP_BACKOFF_MAX", 120.0)
    JITTER_RANGE: float = _env_float("HTTP_JITTER_RANGE", 3.0)

    REQUEST_DELAY_MIN: float = _env_float("REQUEST_DELAY_MIN", 1.5)
    REQUEST_DELAY_MAX: float = _env_float("REQUEST_DELAY_MAX", 4.5)

    USER_AGENTS: list[str] = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
        "Mozilla/5.0 (X11; Linux x86_64; rv:125.0) Gecko/20100101 Firefox/125.0",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Edge/124.0.0.0 Safari/537.36",
    ]

    CACHE_DIR: Path = BASE_DIR / "cache"


class LocalPipelineConfig:
    """Local Manshurat scraping, OCR, quality validation, and Google Drive sync settings."""

    MANSHURAT_BASE_URL: str = _env_str("MANSHURAT_BASE_URL", "https://manshurat.org")
    RAW_DATA_DIR: Path = BASE_DIR / "raw_data"
    PROCESSED_DATA_DIR: Path = BASE_DIR / "processed_data"
    DATASETS_DIR: Path = BASE_DIR / "Datasets"

    LIMIT_PER_CATEGORY: int = _env_int("SCRAPE_LIMIT_PER_CATEGORY", 5)
    MAX_PAGES: int = _env_int("SCRAPE_MAX_PAGES", 1)

    ENABLE_OCR_FALLBACK: bool = _env_bool("ENABLE_OCR_FALLBACK", True)
    OCR_LANGUAGE: str = _env_str("OCR_LANGUAGE", "ara")
    OCR_MAX_PAGES: int = _env_int("OCR_MAX_PAGES", 5)
    MIN_LAW_WORD_COUNT: int = _env_int("MIN_LAW_WORD_COUNT", 15)

    GOOGLE_CREDENTIALS_PATH: str = _env_str(
        "GOOGLE_APPLICATION_CREDENTIALS", "credentials.json"
    )
    GDRIVE_RAW_FOLDER_ID: str = _env_str(
        "GDRIVE_RAW_FOLDER_ID", _env_str("GOOGLE_DRIVE_FOLDER_ID", "")
    )
    GDRIVE_PROCESSED_FOLDER_ID: str = _env_str(
        "GDRIVE_PROCESSED_FOLDER_ID", _env_str("GOOGLE_DRIVE_FOLDER_ID", "")
    )


class AirflowConfig:
    """Apache Airflow DAG scheduling and retry configuration."""

    DAG_ID: str = "egypt_laws_pipeline"
    WAREHOUSE_DAG_ID: str = "mizan_warehouse_dbt_pipeline"
    SCHEDULE: str = _env_str("AIRFLOW_SCHEDULE", "0 2 * * *")
    WAREHOUSE_SCHEDULE: str = _env_str("AIRFLOW_WAREHOUSE_SCHEDULE", "30 2 * * *")
    START_DATE_YEAR: int = 2024
    START_DATE_MONTH: int = 1
    START_DATE_DAY: int = 1
    RETRIES: int = _env_int("AIRFLOW_RETRIES", 3)
    RETRY_DELAY_MINUTES: int = _env_int("AIRFLOW_RETRY_DELAY_MINUTES", 5)
    EMAIL_ON_FAILURE: bool = _env_bool("AIRFLOW_EMAIL_ON_FAILURE", True)
    FAILURE_EMAIL: str = _env_str("ALERT_EMAIL", "devops@example.com")


class LogConfig:
    """Application logging format and verbosity."""

    LEVEL: str = _env_str("LOG_LEVEL", "INFO").upper()
    FORMAT: str = "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s"
    DATE_FORMAT: str = "%Y-%m-%d %H:%M:%S"


def setup_logging(level: str | None = None) -> None:
    """Configure root logging once for CLI entrypoints."""
    resolved_name = (level or LogConfig.LEVEL).upper()
    numeric_level = getattr(logging, resolved_name, logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format=LogConfig.FORMAT,
        datefmt=LogConfig.DATE_FORMAT,
    )
