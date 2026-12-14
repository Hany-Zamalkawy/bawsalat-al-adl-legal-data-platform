"""FastAPI application entrypoint assembling modular routers, middleware, and lifecycle hooks."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from api.core.middleware import ObservabilityAndSecurityMiddleware
from api.db import close_pool, connection, dict_cursor, one
from api.routers import admin, compare, governance, laws, search
from config import APIConfig

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("mizan.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    close_pool()


def create_app() -> FastAPI:
    app = FastAPI(
        title=APIConfig.TITLE,
        version=APIConfig.VERSION,
        description=(
            "منصة مصرية للبحث في التشريعات ومراجعة مصادرها وتطورها الزمني (SCD2)، "
            "مدعومة بمستودع بيانات قانوني (PostgreSQL + pgvector + dbt + Airflow)."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(ObservabilityAndSecurityMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=APIConfig.CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Content-Type", "X-Admin-Token", "X-Request-ID"],
    )

    @app.get("/api/health", tags=["System"])
    def health():
        try:
            with connection() as conn, dict_cursor(conn) as cur:
                cur.execute("SELECT 1 AS ok")
                one(cur)
            return {
                "status": "ok",
                "database": "connected",
                "version": APIConfig.VERSION,
                "llm_configured": bool(os.getenv("OPENAI_API_KEY") and os.getenv("LLM_MODEL")),
                "admin_enabled": bool(os.getenv("ADMIN_TOKEN")),
            }
        except Exception as exc:
            logger.exception("Health check failed")
            raise HTTPException(status_code=503, detail="Database unavailable") from exc

    app.include_router(laws.router)
    app.include_router(search.router)
    app.include_router(compare.router)
    app.include_router(governance.router)
    app.include_router(admin.router)

    return app


app = create_app()
