"""Arabic-normalized hybrid RRF search and source-grounded Legal Assistant (RAG) endpoints."""

from __future__ import annotations

import hashlib
import logging
import os
from datetime import date
from typing import Any

import httpx
from fastapi import APIRouter, Query

from api.db import connection, dict_cursor, one, row_json, rows
from api.schemas import AssistantRequest
from api.services import reciprocal_rank_fusion
from text_utils import normalize_arabic_digits, normalize_arabic_search_query

logger = logging.getLogger("mizan.search")
router = APIRouter(prefix="/api", tags=["Search & Grounded RAG"])


def lexical_search(
    cur: Any,
    query: str,
    limit: int,
    verified_only: bool = False,
    as_of: date | None = None,
    category: str | None = None,
    year: int | None = None,
    source_tier: str | None = None,
) -> list[dict[str, Any]]:
    norm_q = normalize_arabic_search_query(query)
    digit_q = normalize_arabic_digits(query).strip()

    clauses = [
        """(
            to_tsvector('simple', mizan_normalize_arabic(v.content)) @@ plainto_tsquery('simple', %s)
            OR mizan_normalize_arabic(v.content) ILIKE %s
            OR mizan_normalize_arabic(l.title) ILIKE %s
            OR v.article_number ILIKE %s
            OR l.law_number = %s
        )"""
    ]
    params: list = [norm_q, f"%{norm_q}%", f"%{norm_q}%", f"%{digit_q}%", digit_q]

    if verified_only:
        clauses.extend(
            [
                "v.is_verified = TRUE",
                "v.effective_from IS NOT NULL",
                "v.effective_from <= CURRENT_DATE",
                "(v.effective_to IS NULL OR v.effective_to >= CURRENT_DATE)",
            ]
        )
    if as_of:
        clauses.extend(
            [
                "v.is_verified = TRUE",
                "v.effective_from IS NOT NULL",
                "v.effective_from <= %s",
                "(v.effective_to IS NULL OR v.effective_to >= %s)",
            ]
        )
        params.extend([as_of, as_of])
    if category:
        clauses.append("l.category::TEXT = %s")
        params.append(category)
    if year is not None:
        clauses.append("l.year = %s")
        params.append(year)
    if source_tier:
        clauses.append("v.source_tier = %s")
        params.append(source_tier)

    params.append(limit)
    cur.execute(
        f"""
        SELECT v.version_id, v.law_id, l.law_number, l.year, l.title,
               l.category::TEXT AS category,
               v.article_number, v.content, v.source_url, v.source_tier,
               v.is_verified, v.published_on, v.effective_from, v.effective_to,
               v.text_status, v.currentness_note, v.record_id, v.source_name,
               v.corroborating_source_url, v.retrieved_on, v.retrieved_at,
               GREATEST(
                   similarity(mizan_normalize_arabic(v.content), %s),
                   similarity(mizan_normalize_arabic(l.title), %s)
               ) AS relevance
        FROM law_versions v
        JOIN laws l USING (law_id)
        WHERE {' AND '.join(clauses)}
        ORDER BY v.is_verified DESC, relevance DESC, v.retrieved_at DESC
        LIMIT %s
        """,
        [norm_q, norm_q, *params],
    )
    return rows(cur)


async def embed_text(text: str) -> list[float] | None:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small").strip()
    if not key:
        return None
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{base}/embeddings",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": model, "input": text},
        )
        response.raise_for_status()
    return response.json()["data"][0]["embedding"]


async def semantic_search(
    query: str,
    limit: int,
    as_of: date | None = None,
) -> list[dict[str, Any]] | None:
    embedding = await embed_text(query)
    if embedding is None:
        return None
    vector = "[" + ",".join(str(float(x)) for x in embedding) + "]"
    clauses = ["v.is_verified = TRUE", "v.effective_from IS NOT NULL"]
    date_params: list = []
    if as_of:
        clauses.extend(["v.effective_from <= %s", "(v.effective_to IS NULL OR v.effective_to >= %s)"])
        date_params.extend([as_of, as_of])
    else:
        clauses.extend(
            ["v.effective_from <= CURRENT_DATE", "(v.effective_to IS NULL OR v.effective_to >= CURRENT_DATE)"]
        )
    params = [vector, *date_params, vector, limit]
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            f"""
            SELECT v.version_id, v.law_id, l.law_number, l.year, l.title,
                   l.category::TEXT AS category,
                   v.article_number, v.content, v.source_url, v.source_tier,
                   v.is_verified, v.published_on, v.effective_from, v.effective_to,
                   v.retrieved_on, v.retrieved_at, v.text_status, v.currentness_note,
                   v.record_id, v.source_name, v.corroborating_source_url,
                   1 - (e.embedding <=> %s::vector) AS relevance
            FROM article_embeddings e
            JOIN law_versions v USING (version_id)
            JOIN laws l USING (law_id)
            WHERE {' AND '.join(clauses)}
            ORDER BY e.embedding <=> %s::vector
            LIMIT %s
            """,
            params,
        )
        return rows(cur)


async def retrieve(
    query: str,
    limit: int = 8,
    verified_only: bool = False,
    as_of: date | None = None,
    category: str | None = None,
    year: int | None = None,
    source_tier: str | None = None,
) -> tuple[list[dict[str, Any]], str]:
    semantic = None
    try:
        if (verified_only or as_of) and not (category or year or source_tier):
            semantic = await semantic_search(query, limit, as_of)
    except httpx.HTTPError:
        logger.exception("Embedding provider request failed")
        semantic = None

    with connection() as conn, dict_cursor(conn) as cur:
        lexical = lexical_search(
            cur,
            query=query,
            limit=limit,
            verified_only=verified_only,
            as_of=as_of,
            category=category,
            year=year,
            source_tier=source_tier,
        )

    return reciprocal_rank_fusion(lexical, semantic, limit=limit)


async def generate_grounded_answer(
    query: str,
    sources: list[dict[str, Any]],
    as_of: date | None,
) -> str | None:
    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("LLM_MODEL", "").strip()
    if not key or not model:
        return None
    source_text = "\n\n".join(
        f"[S{i}] {s['title']}، القانون {s['law_number']}/{s['year']}، المادة {s['article_number']}\n"
        f"النص: {s['content']}\nالمصدر: {s['source_url']}\n"
        f"حالة النص: {s['text_status']}، ملاحظة الحداثة: {s['currentness_note']}\n"
        f"فترة السريان الموثقة: {s['effective_from']} — {s['effective_to']}"
        for i, s in enumerate(sources, start=1)
    )
    system = (
        "أنت مساعد البحث التشريعي لمنصة بوصلة العدل. أجب باللغة العربية الفصحى اعتمادًا حصريًا على المقاطع الموثقة [S#]. "
        "لا تستنتج إجراءً أو حكمًا غير موجود بالنص. اذكر أرقام المواد والقوانين واستشهد بصيغة [S#]. "
        "إذا كانت المصادر لا تكفي أو لا تثبت السريان في التاريخ المطلوب، صرّح بوضوح بأن المعلومة غير مؤكدة وامتنع عن الجزم. "
        "هذه معلومات عامة وليست استشارة قانونية."
    )
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": system},
                    {
                        "role": "user",
                        "content": f"التاريخ المطلوب: {as_of or 'اليوم'}\nالسؤال: {query}\n\nالمصادر:\n{source_text}",
                    },
                ],
            },
        )
        response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


@router.get("/search")
async def search(
    q: str = Query(min_length=1, max_length=500),
    as_of: date | None = None,
    category: str | None = None,
    year: int | None = Query(default=None, ge=1800, le=2100),
    source_tier: str | None = None,
    verified_only: bool = False,
    limit: int = Query(default=15, ge=1, le=100),
):
    found, mode = await retrieve(
        q,
        limit=limit,
        verified_only=verified_only,
        as_of=as_of,
        category=category,
        year=year,
        source_tier=source_tier,
    )
    return {
        "query": q,
        "normalized_query": normalize_arabic_search_query(q),
        "as_of": as_of.isoformat() if as_of else None,
        "retrieval_mode": mode,
        "count": len(found),
        "currentness_warning": "لا تُعامل النسخ مجهولة تاريخ السريان كنص نافذ لتاريخ محدد.",
        "results": [row_json(r) for r in found],
    }


@router.post("/assistant")
async def assistant(body: AssistantRequest):
    sources, mode = await retrieve(body.query, limit=8, verified_only=True, as_of=body.as_of)
    unverified_candidates: list[dict[str, Any]] = []
    answer = None
    status = "insufficient_verified_sources"

    if sources:
        try:
            answer = await generate_grounded_answer(body.query, sources, body.as_of)
            status = "answered" if answer else "retrieval_only_model_not_configured"
        except httpx.HTTPError:
            logger.exception("Grounded answer provider request failed")
            status = "answer_provider_unavailable"
    else:
        # Surface unverified candidate references explicitly labeled as unverified without generating a legal answer
        unverified_candidates, _ = await retrieve(body.query, limit=5, verified_only=False)

    with connection() as conn, dict_cursor(conn) as cur:
        if body.as_of:
            cur.execute("SELECT mizan_upsert_date(%s) AS date_key", (body.as_of,))
            date_key = (one(cur) or {}).get("date_key")
        else:
            date_key = None
        cur.execute(
            """INSERT INTO fact_legal_queries(query_hash, requested_date_key, retrieved_count, answer_status)
               VALUES (%s, %s, %s, %s)""",
            (
                hashlib.sha256(body.query.strip().encode("utf-8")).hexdigest(),
                date_key,
                len(sources),
                status,
            ),
        )

    return {
        "answer": answer,
        "status": status,
        "retrieval_mode": mode,
        "sources": [row_json(r) for r in sources],
        "unverified_references": [row_json(r) for r in unverified_candidates],
        "disclaimer": "المحتوى معلومات عامة وليس بديلًا عن مراجعة محامٍ. لا يصدر النظام إجابة مؤكدة دون نسخ موثقة وتاريخ سريان معروف.",
    }
