"""Apply base schema and additive SQL migrations in deterministic order. Safe to re-run."""

from __future__ import annotations

import logging
from pathlib import Path

from api.db import connection, dict_cursor

logger = logging.getLogger("mizan.migrate")
ROOT = Path(__file__).resolve().parents[1]


def migrate() -> list[str]:
    """Ensure base schema exists, then apply pending migrations idempotently."""
    applied: list[str] = []

    with connection(autocommit=True) as conn, dict_cursor(conn) as cur:
        cur.execute("SELECT to_regclass('public.laws') AS laws_table")
        exists = cur.fetchone()
        if not exists or exists["laws_table"] is None:
            schema_sql = (ROOT / "schema.sql").read_text(encoding="utf-8")
            cur.execute(schema_sql)
            logger.info("Initialized base schema.sql")

        cur.execute(
            """CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )"""
        )

    migrations_dir = ROOT / "migrations"
    for path in sorted(migrations_dir.glob("*.sql")):
        if path.name.endswith(".rollback.sql"):
            continue
        version = path.stem
        with connection(autocommit=True) as conn, dict_cursor(conn) as cur:
            cur.execute("SELECT 1 FROM schema_migrations WHERE version = %s", (version,))
            if cur.fetchone():
                logger.info("Migration already applied: %s", version)
                continue

            raw_sql = path.read_text(encoding="utf-8")
            # Strip manual COMMIT; BEGIN; wrapper used for ALTER TYPE ADD VALUE when running under autocommit=True
            cleaned_sql = raw_sql.replace("COMMIT;\nBEGIN;", "").replace("COMMIT;\r\nBEGIN;", "")
            cur.execute(cleaned_sql)
            applied.append(version)
            logger.info("Applied migration: %s", version)

    return applied


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    result = migrate()
    print(f"Migrations applied: {result}")
