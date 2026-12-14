"""Law registry, article reader, temporal timeline, and SCD2 point-in-time 'in-force' endpoints."""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from api.db import connection, dict_cursor, one, row_json, rows
from api.services import temporal_status
from pipeline.corpus_analytics import resolve_version_in_force
from text_utils import article_sort_key, normalize_arabic_search_query

router = APIRouter(prefix="/api", tags=["Laws & Temporal SCD2"])


@router.get("/laws")
def list_laws(
    q: str | None = None,
    category: str | None = None,
    status: str | None = None,
    year_from: int | None = Query(default=None, ge=1800, le=2100),
    year_to: int | None = Query(default=None, ge=1800, le=2100),
    has_articles: bool | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    clauses: list[str] = ["1=1"]
    params: list = []

    if q:
        norm_q = normalize_arabic_search_query(q)
        clauses.append(
            "(l.title ILIKE %s OR l.law_number ILIKE %s OR mizan_normalize_arabic(l.title) ILIKE %s)"
        )
        params.extend([f"%{q}%", f"%{q}%", f"%{norm_q}%"])
    if category:
        clauses.append("l.category::TEXT = %s")
        params.append(category)
    if status:
        clauses.append("l.status::TEXT = %s")
        params.append(status)
    if year_from is not None:
        clauses.append("l.year >= %s")
        params.append(year_from)
    if year_to is not None:
        clauses.append("l.year <= %s")
        params.append(year_to)

    having_sql = ""
    if has_articles is True:
        having_sql = "HAVING COUNT(a.article_id) > 0"
    elif has_articles is False:
        having_sql = "HAVING COUNT(a.article_id) = 0"

    params.extend([limit, offset])
    sql = f"""
        SELECT l.law_id, l.law_number, l.year, l.title,
               l.category::TEXT AS category, l.status::TEXT AS status,
               l.issue_date, l.published_on, l.effective_from, l.effective_to,
               l.source_url, l.source_tier, l.text_status,
               COUNT(a.article_id)::INT AS article_count
        FROM laws l
        LEFT JOIN articles a USING (law_id)
        WHERE {' AND '.join(clauses)}
        GROUP BY l.law_id
        {having_sql}
        ORDER BY l.year DESC, l.law_number ASC
        LIMIT %s OFFSET %s
    """
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(sql, params)
        return [row_json(r) for r in rows(cur)]


@router.get("/laws/{law_id}")
def get_law_detail(law_id: UUID):
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            """SELECT law_id, law_number, year, title,
                      category::TEXT AS category, status::TEXT AS status,
                      issue_date, published_on, effective_from, effective_to,
                      source_url, source_tier, text_status, last_verified_at
               FROM laws WHERE law_id = %s""",
            (str(law_id),),
        )
        law = one(cur)
        if not law:
            raise HTTPException(status_code=404, detail="Law not found.")

        cur.execute(
            "SELECT article_id, article_number, content FROM articles WHERE law_id = %s",
            (str(law_id),),
        )
        law_articles = sorted(rows(cur), key=lambda a: article_sort_key(a["article_number"]))

        cur.execute(
            """SELECT a.amendment_id, a.amended_law_id, a.amending_law_id,
                      a.relationship, a.change_type, a.effective_date, a.source_url,
                      a.evidence_note, a.is_verified,
                      old.title AS amended_title, old.law_number AS amended_number, old.year AS amended_year,
                      new.title AS amending_title, new.law_number AS amending_number, new.year AS amending_year
               FROM law_amendments a
               JOIN laws old ON old.law_id = a.amended_law_id
               JOIN laws new ON new.law_id = a.amending_law_id
               WHERE a.amended_law_id = %s OR a.amending_law_id = %s
               ORDER BY a.effective_date DESC NULLS LAST""",
            (str(law_id), str(law_id)),
        )
        relations = rows(cur)

    return {
        "law": row_json(law),
        "articles": [row_json(a) for a in law_articles],
        "relations": [row_json(r) for r in relations],
    }


@router.get("/laws/{law_id}/timeline")
def timeline(law_id: UUID, as_of: date | None = None):
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            """SELECT l.law_id, l.law_number, l.year, l.title,
                      v.version_id, v.article_number, v.version_label, v.content,
                      v.source_url, v.source_tier, v.published_on,
                      v.text_status, v.currentness_note, v.record_id, v.source_name,
                      v.corroborating_source_url, v.effective_from, v.effective_to,
                      v.retrieved_on, v.retrieved_at, v.is_verified
               FROM laws l
               JOIN law_versions v USING (law_id)
               WHERE l.law_id = %s
               ORDER BY v.retrieved_at ASC""",
            (str(law_id),),
        )
        versions = rows(cur)

    if not versions:
        raise HTTPException(status_code=404, detail="Law or version history not found.")

    versions.sort(key=lambda item: (article_sort_key(item.get("article_number")), str(item.get("retrieved_at") or "")))
    target_date = as_of or date.today()
    for item in versions:
        item["temporal_status"] = temporal_status(item, target_date)

    return {
        "law": {
            "law_id": str(law_id),
            "law_number": versions[0]["law_number"],
            "year": versions[0]["year"],
            "title": versions[0]["title"],
        },
        "as_of": as_of.isoformat() if as_of else None,
        "versions": [row_json(x) for x in versions],
        "warning": "تاريخ النشر وتاريخ بدء السريان منفصلان. التواريخ المجهولة لا تُستنتج من تاريخ الإصدار أو الجمع.",
    }


@router.get("/laws/{law_id}/versions")
def list_versions(law_id: UUID, article_number: str | None = None):
    with connection() as conn, dict_cursor(conn) as cur:
        params: list = [str(law_id)]
        sql = """SELECT version_id, article_number, version_label, source_url, source_tier,
                        published_on, effective_from, effective_to, retrieved_on, retrieved_at, is_verified
                 FROM law_versions WHERE law_id = %s"""
        if article_number is not None:
            sql += " AND article_number = %s"
            params.append(article_number)
        sql += " ORDER BY retrieved_at ASC"
        cur.execute(sql, params)
        found = rows(cur)
    found.sort(key=lambda item: article_sort_key(item.get("article_number")))
    return [row_json(x) for x in found]


@router.get("/scd2/chains")
def list_scd2_chains(base_doc_id: str | None = None):
    """Return documented SCD Type 2 effective-date legislative version chains."""
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute("SELECT to_regclass('public.law_version_chains') AS tbl")
        if not (one(cur) or {}).get("tbl"):
            return {"chains": [], "base_documents": []}

        params: list = []
        where = ""
        if base_doc_id:
            where = "WHERE base_doc_id = %s"
            params.append(base_doc_id)

        cur.execute(
            f"""SELECT chain_entry_id, base_doc_id, version_doc_id, base_law_id, version_law_id,
                       doc_type, doc_number, doc_year, title_ar, role,
                       issued_on, valid_from, valid_to, date_status,
                       is_current_known, text_available, text_source, source_note
                FROM law_version_chains
                {where}
                ORDER BY base_doc_id ASC,
                         CASE WHEN date_status = 'known' THEN 0 ELSE 1 END ASC,
                         valid_from ASC NULLS LAST,
                         doc_year ASC""",
            params,
        )
        chain_rows = [row_json(r) for r in rows(cur)]

    bases: dict[str, dict] = {}
    for row in chain_rows:
        bid = row["base_doc_id"]
        if bid not in bases or row["role"].startswith("base"):
            if row["version_doc_id"] == bid:
                bases[bid] = {
                    "base_doc_id": bid,
                    "title_ar": row["title_ar"],
                    "doc_number": row["doc_number"],
                    "doc_year": row["doc_year"],
                    "doc_type": row["doc_type"],
                }

    return {"base_documents": list(bases.values()), "chains": chain_rows}


@router.get("/scd2/in-force")
def resolve_scd2_in_force(
    base_doc_id: Annotated[str, Query(description="Base chain document key, e.g. law_3_2005")],
    as_of: Annotated[date, Query(description="Historical target date YYYY-MM-DD")],
):
    """Answer: 'Which version of a base law/regulation was in force on a given date?'"""
    payload = list_scd2_chains(base_doc_id=base_doc_id)
    chain_rows = payload["chains"]
    if not chain_rows:
        raise HTTPException(status_code=404, detail=f"No SCD2 version chain found for {base_doc_id}")

    active = resolve_version_in_force(chain_rows, base_doc_id=base_doc_id, as_of=as_of)
    unknown_count = sum(1 for r in chain_rows if r.get("date_status") == "unknown")

    return {
        "base_doc_id": base_doc_id,
        "as_of": as_of.isoformat(),
        "in_force_version": active,
        "unknown_date_versions_in_chain": unknown_count,
        "chain_windows": chain_rows,
        "note": (
            "يعتمد الحسم الزمني حصريًا على التواريخ الموثقة (date_status = 'known'). "
            "النسخ مجهولة تاريخ النفاذ تظل ظاهرة كفجوة موثقة دون تخمين."
        ),
    }
