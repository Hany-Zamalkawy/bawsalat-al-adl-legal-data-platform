"""Editorial verification governance endpoints protected by constant-time X-Admin-Token."""

from __future__ import annotations

import json
import logging
import os
from uuid import UUID

import httpx
from fastapi import APIRouter, Header, HTTPException, Query

from api.core.security import require_admin
from api.db import connection, dict_cursor, one, row_json, rows
from api.routers.search import embed_text
from api.schemas import (
    AmendmentVerifyRequest,
    ProcedureRequest,
    ProcedureVerifyRequest,
    VerificationRequest,
)

logger = logging.getLogger("mizan.admin")
router = APIRouter(prefix="/api/admin", tags=["Editorial Governance"])


@router.get("/pending")
def list_pending_review(
    limit: int = Query(default=30, ge=1, le=200),
    x_admin_token: str | None = Header(default=None),
):
    """Return unverified versions, procedures, and amendment links awaiting legal editor sign-off."""
    require_admin(x_admin_token)
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            """SELECT v.version_id, v.law_id, l.law_number, l.year, l.title,
                      v.article_number, v.version_label, v.source_url, v.source_tier,
                      v.source_name, v.text_status, v.published_on, v.effective_from,
                      v.effective_to, left(v.content, 360) AS content_preview
               FROM law_versions v
               JOIN laws l USING (law_id)
               WHERE v.is_verified = FALSE
               ORDER BY v.retrieved_at DESC
               LIMIT %s""",
            (limit,),
        )
        pending_versions = [row_json(r) for r in rows(cur)]

        cur.execute(
            """SELECT procedure_id, title, topic, jurisdiction, steps, required_documents,
                      responsible_authority, source_url, source_tier, currentness_note, created_at
               FROM legal_procedures
               WHERE is_verified = FALSE
               ORDER BY created_at DESC
               LIMIT %s""",
            (limit,),
        )
        pending_procedures = [row_json(r) for r in rows(cur)]

        cur.execute(
            """SELECT a.amendment_id, a.relationship, a.change_type,
                      a.source_url, a.source_tier, a.evidence_note,
                      a.published_on, a.effective_date,
                      old.title AS amended_title, old.law_number AS amended_number, old.year AS amended_year,
                      new.title AS amending_title, new.law_number AS amending_number, new.year AS amending_year
               FROM law_amendments a
               JOIN laws old ON old.law_id = a.amended_law_id
               JOIN laws new ON new.law_id = a.amending_law_id
               WHERE a.is_verified = FALSE
               ORDER BY a.recorded_at DESC
               LIMIT %s""",
            (limit,),
        )
        pending_amendments = [row_json(r) for r in rows(cur)]

    return {
        "versions": pending_versions,
        "procedures": pending_procedures,
        "amendments": pending_amendments,
    }


@router.post("/versions/{version_id}/verify")
def verify_version(
    version_id: UUID,
    body: VerificationRequest,
    x_admin_token: str | None = Header(default=None),
):
    require_admin(x_admin_token)
    if body.effective_to and body.effective_to < body.effective_from:
        raise HTTPException(status_code=422, detail="effective_to must not precede effective_from.")

    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            "SELECT law_id, article_number FROM law_versions WHERE version_id = %s FOR UPDATE",
            (str(version_id),),
        )
        current = one(cur)
        if not current:
            raise HTTPException(status_code=404, detail="Version not found.")

        cur.execute(
            """SELECT 1 FROM law_versions
               WHERE law_id = %s
                 AND article_number IS NOT DISTINCT FROM %s
                 AND is_verified = TRUE
                 AND version_id <> %s
                 AND effective_from <= COALESCE(%s, 'infinity'::date)
                 AND COALESCE(effective_to, 'infinity'::date) >= %s
               LIMIT 1""",
            (
                current["law_id"],
                current["article_number"],
                str(version_id),
                body.effective_to,
                body.effective_from,
            ),
        )
        if cur.fetchone():
            raise HTTPException(
                status_code=409,
                detail="Verified effective periods overlap for this article.",
            )

        cur.execute(
            """UPDATE law_versions
               SET effective_from = %s,
                   effective_to   = %s,
                   published_on   = %s,
                   source_tier    = %s,
                   text_status    = 'verified',
                   is_verified    = TRUE
               WHERE version_id = %s
               RETURNING version_id""",
            (
                body.effective_from,
                body.effective_to,
                body.published_on,
                body.source_tier,
                str(version_id),
            ),
        )
        cur.execute(
            """UPDATE laws
               SET last_verified_at = now(),
                   source_tier      = %s,
                   published_on     = COALESCE(%s, published_on),
                   text_status      = 'verified',
                   status           = 'ساري'
               WHERE law_id = %s""",
            (body.source_tier, body.published_on, current["law_id"]),
        )
    return {"version_id": str(version_id), "is_verified": True}


@router.post("/procedures")
def add_procedure(
    body: ProcedureRequest,
    x_admin_token: str | None = Header(default=None),
):
    require_admin(x_admin_token)
    if not body.source_url.startswith(("https://", "http://")):
        raise HTTPException(status_code=422, detail="source_url must be http(s).")

    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            """INSERT INTO legal_procedures(
                   title, topic, jurisdiction, steps, required_documents,
                   responsible_authority, source_url, source_tier, currentness_note, is_verified
               )
               VALUES (%s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s, %s, FALSE)
               RETURNING procedure_id""",
            (
                body.title,
                body.topic,
                body.jurisdiction,
                json.dumps(body.steps, ensure_ascii=False),
                json.dumps(body.required_documents, ensure_ascii=False),
                body.responsible_authority,
                body.source_url,
                body.source_tier,
                body.currentness_note,
            ),
        )
        procedure_id = one(cur)["procedure_id"]

    return {
        "procedure_id": str(procedure_id),
        "is_verified": False,
        "message": "أُضيفت للمراجعة ولم تظهر في دليل المستخدمين قبل التحقق.",
    }


@router.post("/procedures/{procedure_id}/verify")
def verify_procedure(
    procedure_id: UUID,
    body: ProcedureVerifyRequest,
    x_admin_token: str | None = Header(default=None),
):
    require_admin(x_admin_token)
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            """UPDATE legal_procedures
               SET is_verified = TRUE,
                   verified_on = %s,
                   source_tier = CASE
                       WHEN source_tier IN ('official_gazette', 'government', 'official_agency')
                       THEN source_tier
                       ELSE 'government'
                   END
               WHERE procedure_id = %s
               RETURNING procedure_id""",
            (body.verified_on, str(procedure_id)),
        )
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Procedure not found.")
    return {"procedure_id": str(procedure_id), "is_verified": True}


@router.post("/amendments/{amendment_id}/verify")
def verify_amendment(
    amendment_id: UUID,
    body: AmendmentVerifyRequest,
    x_admin_token: str | None = Header(default=None),
):
    require_admin(x_admin_token)
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            """UPDATE law_amendments
               SET is_verified    = TRUE,
                   source_tier    = %s,
                   published_on   = %s,
                   effective_date = COALESCE(%s, effective_date),
                   text_status    = 'verified'
               WHERE amendment_id = %s
               RETURNING amendment_id""",
            (body.source_tier, body.published_on, body.effective_date, str(amendment_id)),
        )
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Amendment relation not found.")
    return {
        "amendment_id": str(amendment_id),
        "is_verified": True,
        "message": "تم اعتماد علاقة التعديل؛ تظل تواريخ النفاذ فارغة ما لم يتم تحديدها صراحة.",
    }


@router.post("/reindex-embeddings")
async def reindex_embeddings(
    x_admin_token: str | None = Header(default=None),
    batch_size: int = Query(default=50, ge=1, le=200),
):
    require_admin(x_admin_token)
    if not os.getenv("OPENAI_API_KEY", "").strip():
        raise HTTPException(status_code=503, detail="Set OPENAI_API_KEY to enable vector indexing.")

    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            """SELECT v.version_id, v.content
               FROM law_versions v
               LEFT JOIN article_embeddings e USING (version_id)
               WHERE v.is_verified = TRUE AND e.version_id IS NULL
               ORDER BY v.retrieved_at
               LIMIT %s""",
            (batch_size,),
        )
        pending = rows(cur)

    indexed = 0
    for item in pending:
        try:
            vector = await embed_text(item["content"])
        except httpx.HTTPError:
            logger.exception("Embedding failed for version %s", item["version_id"])
            continue
        if not vector:
            continue
        encoded = "[" + ",".join(str(float(x)) for x in vector) + "]"
        with connection() as conn, dict_cursor(conn) as cur:
            cur.execute(
                """INSERT INTO article_embeddings(version_id, embedding, model)
                   VALUES (%s, %s::vector, %s)
                   ON CONFLICT (version_id) DO NOTHING""",
                (
                    str(item["version_id"]),
                    encoded,
                    os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"),
                ),
            )
        indexed += 1

    return {"indexed": indexed, "remaining_estimate": max(0, len(pending) - indexed)}
