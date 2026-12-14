"""Apache Airflow DAG for Mizan Warehouse: Migrations -> Unified Corpus Load -> dbt Build & Contract Gate."""

from __future__ import annotations

import logging
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.utils.trigger_rule import TriggerRule

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import AirflowConfig  # noqa: E402

logger = logging.getLogger("mizan.warehouse_dag")

default_args = {
    "owner": "mizan-data-engineering",
    "depends_on_past": False,
    "email": [AirflowConfig.FAILURE_EMAIL],
    "email_on_failure": AirflowConfig.EMAIL_ON_FAILURE,
    "email_on_retry": False,
    "retries": AirflowConfig.RETRIES,
    "retry_delay": timedelta(minutes=AirflowConfig.RETRY_DELAY_MINUTES),
}


def task_apply_migrations(**context) -> None:
    """Apply additive PostgreSQL schema & warehouse migrations idempotently."""
    from api.migrate import migrate

    applied = migrate()
    context["ti"].xcom_push(key="migrations_applied", value=applied)


def task_ingest_curated_corpus(**context) -> None:
    """Idempotently load citizen JSONL seeds, Manshurat reshaped corpus, and SCD2 amendment chains."""
    from api.import_seed import import_all_curated_datasets

    started = time.perf_counter()
    stats = import_all_curated_datasets()
    stats["duration_seconds"] = round(time.perf_counter() - started, 2)
    context["ti"].xcom_push(key="corpus_import_stats", value=stats)
    logger.info("Unified corpus ingestion finished: %s", stats)


def task_run_dbt_build(**context) -> None:
    """Execute `dbt build` (staging -> intermediate -> marts + 25+ contract & invariant tests)."""
    dbt_dir = PROJECT_ROOT / "dbt"
    cmd = [
        "dbt",
        "build",
        "--project-dir",
        str(dbt_dir),
        "--profiles-dir",
        str(dbt_dir),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    logger.info("dbt stdout:\n%s", result.stdout)
    if result.returncode != 0:
        logger.error("dbt stderr:\n%s", result.stderr)
        raise RuntimeError(f"dbt build failed with exit code {result.returncode}")


def task_log_warehouse_observability(**context) -> None:
    """Record warehouse pipeline execution outcome into `scrape_log`."""
    from db_loader import DBLoader

    ti = context["ti"]
    stats = ti.xcom_pull(task_ids="ingest_curated_corpus", key="corpus_import_stats") or {}
    dag_run_id = context["dag_run"].run_id if context.get("dag_run") else "manual_warehouse_run"

    with DBLoader() as loader:
        loader.log_run(
            dag_run_id=f"warehouse:{dag_run_id}",
            laws_checked=int(stats.get("laws_ensured", 0)),
            laws_new=int(stats.get("article_versions_added", 0)),
            laws_failed=int(stats.get("quarantined_lines", 0)),
            duration_seconds=float(stats.get("duration_seconds", 0.0)),
            status="success",
        )


with DAG(
    dag_id=AirflowConfig.WAREHOUSE_DAG_ID,
    description="Mizan Gold Warehouse DAG: schema migrations, unified corpus ingestion, and dbt star-schema build + quality tests",
    default_args=default_args,
    schedule=AirflowConfig.WAREHOUSE_SCHEDULE,
    start_date=datetime(
        AirflowConfig.START_DATE_YEAR,
        AirflowConfig.START_DATE_MONTH,
        AirflowConfig.START_DATE_DAY,
    ),
    catchup=False,
    max_active_runs=1,
    tags=["mizan", "dbt", "warehouse", "scd2", "egyptian-laws"],
) as dag:
    t_migrate = PythonOperator(
        task_id="apply_migrations",
        python_callable=task_apply_migrations,
    )

    t_ingest = PythonOperator(
        task_id="ingest_curated_corpus",
        python_callable=task_ingest_curated_corpus,
    )

    t_dbt = PythonOperator(
        task_id="run_dbt_build_and_contracts",
        python_callable=task_run_dbt_build,
    )

    t_audit = PythonOperator(
        task_id="record_warehouse_audit",
        python_callable=task_log_warehouse_observability,
        trigger_rule=TriggerRule.ALL_SUCCESS,
    )

    t_migrate >> t_ingest >> t_dbt >> t_audit
