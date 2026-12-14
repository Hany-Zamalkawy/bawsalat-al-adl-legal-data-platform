"""Thread-safe PostgreSQL connection pool and JSON serialization helpers for FastAPI."""

from __future__ import annotations

import logging
import threading
from collections.abc import Generator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any
from uuid import UUID

import psycopg2
import psycopg2.extras
import psycopg2.pool

from config import DBConfig

logger = logging.getLogger("mizan.db")
psycopg2.extras.register_uuid()

_pool_lock = threading.Lock()
_pool: psycopg2.pool.ThreadedConnectionPool | None = None


def get_pool() -> psycopg2.pool.ThreadedConnectionPool:
    """Lazily initialize and return the shared PostgreSQL ThreadedConnectionPool."""
    global _pool
    if _pool is None or _pool.closed:
        with _pool_lock:
            if _pool is None or _pool.closed:
                _pool = psycopg2.pool.ThreadedConnectionPool(
                    minconn=DBConfig.POOL_MIN,
                    maxconn=DBConfig.POOL_MAX,
                    dsn=DBConfig.dsn(),
                )
    return _pool


def close_pool() -> None:
    """Close all pooled PostgreSQL connections cleanly on shutdown."""
    global _pool
    with _pool_lock:
        if _pool is not None and not _pool.closed:
            _pool.closeall()
            _pool = None


@contextmanager
def connection(autocommit: bool = False) -> Generator[Any, None, None]:
    """Checkout a pooled PostgreSQL connection with automatic commit/rollback."""
    pool = get_pool()
    conn = pool.getconn()
    discard = False
    try:
        conn.autocommit = autocommit
        yield conn
        if not autocommit:
            conn.commit()
    except psycopg2.OperationalError:
        discard = True
        raise
    except Exception:
        if not autocommit and not conn.closed:
            conn.rollback()
        raise
    finally:
        if not conn.closed and not autocommit:
            conn.autocommit = False
        pool.putconn(conn, close=discard or bool(conn.closed))


@contextmanager
def dict_cursor(conn: Any) -> Generator[Any, None, None]:
    """Open a RealDictCursor on an active PostgreSQL connection."""
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        yield cur
    finally:
        cur.close()


def one(cur: Any) -> dict[str, Any] | None:
    row = cur.fetchone()
    return dict(row) if row is not None else None


def rows(cur: Any) -> list[dict[str, Any]]:
    return [dict(item) for item in cur.fetchall()]


def row_json(row: dict[str, Any] | None) -> dict[str, Any]:
    """Serialize UUID, date/datetime, and Decimal database fields cleanly for JSON responses."""
    if not row:
        return {}
    out: dict[str, Any] = {}
    for key, val in row.items():
        if hasattr(val, "isoformat"):
            out[key] = val.isoformat()
        elif isinstance(val, UUID):
            out[key] = str(val)
        elif isinstance(val, Decimal):
            out[key] = float(val)
        else:
            out[key] = val
    return out
