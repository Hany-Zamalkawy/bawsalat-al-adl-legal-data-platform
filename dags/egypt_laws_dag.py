"""Apache Airflow DAG for daily Egyptian legislation scraping, GCS archiving, and PostgreSQL loading."""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from airflow import DAG
from airflow.operators.python import PythonOperator

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import AirflowConfig, ScraperConfig
from db_loader import DBLoader
from gcp_storage import upload_laws_to_gcs
from scraper import run_scraper

logger = logging.getLogger(__name__)

_JSONL_FILENAME = "scraped_laws_{run_date}.jsonl"
_OUTPUT_BASE = Path(os.environ.get("PIPELINE_OUTPUT_DIR", "/tmp/egypt_laws"))


def _run_output_path(run_date: str) -> Path:
    path = _OUTPUT_BASE / _JSONL_FILENAME.format(run_date=run_date)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _load_jsonl_records(jsonl_path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with jsonl_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if stripped:
                records.append(json.loads(stripped))
    return records


def check_new_laws(**context: Any) -> None:
    """Query PostgreSQL for existing (law_number, year) keys and push them to XCom."""
    run_date = context["ds"]
    logger.info("[check_new_laws] run_date=%s", run_date)

    with DBLoader() as db:
        existing_keys = db.get_existing_keys()

    keys_list = [[key[0], key[1]] for key in existing_keys]
    context["ti"].xcom_push(key="existing_keys", value=keys_list)
    context["ti"].xcom_push(key="run_date", value=run_date)
    logger.info("[check_new_laws] Found %d already-ingested laws.", len(keys_list))


def scrape_and_extract(**context: Any) -> None:
    """Run the scraper for the current and previous year, skipping ingested keys."""
    ti = context["ti"]
    run_date = ti.xcom_pull(task_ids="check_new_laws", key="run_date")
    existing_keys_raw = ti.xcom_pull(task_ids="check_new_laws", key="existing_keys") or []
    skip_existing = {(str(item[0]), int(item[1])) for item in existing_keys_raw}

    current_year = datetime.strptime(run_date, "%Y-%m-%d").year
    target_years = [current_year - 1, current_year]
    output_path = _run_output_path(run_date)

    logger.info("[scrape_and_extract] Target years: %s | Output: %s", target_years, output_path)

    start = time.perf_counter()
    scraped_laws = run_scraper(
        years=target_years,
        output_path=output_path,
        skip_existing=skip_existing,
    )
    duration = time.perf_counter() - start

    ti.xcom_push(key="laws_count", value=len(scraped_laws))
    ti.xcom_push(key="duration_secs", value=round(duration, 2))
    ti.xcom_push(key="output_path", value=str(output_path))
    logger.info("[scrape_and_extract] Scraped %d new laws in %.1f s.", len(scraped_laws), duration)


def upload_raw_to_gcs(**context: Any) -> None:
    """Upload newly scraped JSON payloads and cached PDFs to the GCS Bronze bucket."""
    ti = context["ti"]
    output_path = Path(ti.xcom_pull(task_ids="scrape_and_extract", key="output_path"))

    if not output_path.exists():
        logger.warning("[upload_raw_to_gcs] No JSONL output at %s; skipping.", output_path)
        ti.xcom_push(key="pdf_uris", value={})
        ti.xcom_push(key="json_uris", value={})
        return

    laws = _load_jsonl_records(output_path)
    logger.info("[upload_raw_to_gcs] Uploading %d laws to GCS...", len(laws))

    result = upload_laws_to_gcs(laws=laws, cache_dir=ScraperConfig.CACHE_DIR)
    json_uri_map: dict[str, str] = result.get("json_uri_map", {})
    pdf_uri_map: dict[str, str] = result.get("pdf_uri_map", {})

    ti.xcom_push(key="json_uris", value=json_uri_map)
    ti.xcom_push(key="pdf_uris", value=pdf_uri_map)
    ti.xcom_push(key="laws_uploaded", value=len(laws))
    logger.info(
        "[upload_raw_to_gcs] Synced %d JSON and %d PDF URIs.",
        len(json_uri_map),
        len(pdf_uri_map),
    )


def transform_and_load_postgres(**context: Any) -> None:
    """Upsert scraped laws and articles into the PostgreSQL Silver warehouse."""
    ti = context["ti"]
    output_path = Path(ti.xcom_pull(task_ids="scrape_and_extract", key="output_path"))
    json_uris = ti.xcom_pull(task_ids="upload_raw_to_gcs", key="json_uris") or {}
    pdf_uris = ti.xcom_pull(task_ids="upload_raw_to_gcs", key="pdf_uris") or {}

    if not output_path.exists():
        logger.warning("[transform_and_load_postgres] JSONL not found; skipping.")
        ti.xcom_push(key="db_stats", value={"loaded": 0, "articles_total": 0, "failed": 0})
        return

    laws = _load_jsonl_records(output_path)
    logger.info("[transform_and_load_postgres] Loading %d laws into PostgreSQL...", len(laws))

    with DBLoader() as db:
        stats = db.load_laws(laws=laws, pdf_uris=pdf_uris, json_uris=json_uris)

    ti.xcom_push(key="db_stats", value=stats)
    logger.info("[transform_and_load_postgres] DB stats: %s", stats)


def log_run_stats(**context: Any) -> None:
    """Record pipeline run outcome and metrics in PostgreSQL scrape_log."""
    ti = context["ti"]
    dag_run_id = context["run_id"]
    laws_count = ti.xcom_pull(task_ids="scrape_and_extract", key="laws_count") or 0
    duration = ti.xcom_pull(task_ids="scrape_and_extract", key="duration_secs") or 0.0
    db_stats = ti.xcom_pull(task_ids="transform_and_load_postgres", key="db_stats") or {}
    checked = ti.xcom_pull(task_ids="check_new_laws", key="existing_keys")
    checked_cnt = len(checked) if checked else 0

    expected_task_ids = (
        "check_new_laws",
        "scrape_and_extract",
        "upload_raw_to_gcs",
        "transform_and_load_postgres",
    )
    task_states = {
        task_instance.task_id: task_instance.state
        for task_instance in context["dag_run"].get_task_instances()
    }
    unsuccessful_tasks = [
        task_id for task_id in expected_task_ids if task_states.get(task_id) != "success"
    ]
    run_status = "failed" if unsuccessful_tasks else "success"
    error_message = (
        "Tasks did not succeed: " + ", ".join(unsuccessful_tasks)
        if unsuccessful_tasks
        else None
    )

    with DBLoader() as db:
        db.log_run(
            dag_run_id=dag_run_id,
            laws_checked=checked_cnt + laws_count,
            laws_new=db_stats.get("loaded", 0 if unsuccessful_tasks else laws_count),
            laws_failed=db_stats.get("failed", 0),
            duration_seconds=duration,
            status=run_status,
            error_message=error_message,
        )
    logger.info("[log_run_stats] Run %s logged with status '%s'.", dag_run_id, run_status)


_default_args = {
    "owner": "data-engineering",
    "depends_on_past": False,
    "email": [AirflowConfig.FAILURE_EMAIL],
    "email_on_failure": AirflowConfig.EMAIL_ON_FAILURE,
    "email_on_retry": False,
    "retries": AirflowConfig.RETRIES,
    "retry_delay": timedelta(minutes=AirflowConfig.RETRY_DELAY_MINUTES),
    "retry_exponential_backoff": True,
    "execution_timeout": timedelta(hours=4),
}

with DAG(
    dag_id=AirflowConfig.DAG_ID,
    description="Daily scrape, parse, and archive of Egyptian Laws & Decrees",
    default_args=_default_args,
    start_date=datetime(
        AirflowConfig.START_DATE_YEAR,
        AirflowConfig.START_DATE_MONTH,
        AirflowConfig.START_DATE_DAY,
    ),
    schedule=AirflowConfig.SCHEDULE,
    catchup=False,
    max_active_runs=1,
    tags=["egypt", "legal", "scraping", "gcp"],
    doc_md=__doc__,
) as dag:
    t1_check = PythonOperator(
        task_id="check_new_laws",
        python_callable=check_new_laws,
        doc_md="Query PostgreSQL for already-ingested law keys.",
    )
    t2_scrape = PythonOperator(
        task_id="scrape_and_extract",
        python_callable=scrape_and_extract,
        doc_md="Run web scraper for new Egyptian laws.",
    )
    t3_gcs = PythonOperator(
        task_id="upload_raw_to_gcs",
        python_callable=upload_raw_to_gcs,
        doc_md="Upload raw JSON and PDFs to GCS Bronze layer.",
    )
    t4_pg = PythonOperator(
        task_id="transform_and_load_postgres",
        python_callable=transform_and_load_postgres,
        doc_md="Upsert laws and articles into PostgreSQL Silver layer.",
    )
    t5_log = PythonOperator(
        task_id="log_run_stats",
        python_callable=log_run_stats,
        doc_md="Write pipeline run metrics to scrape_log table.",
        trigger_rule="all_done",
    )

    t1_check >> t2_scrape >> t3_gcs >> t4_pg >> t5_log
