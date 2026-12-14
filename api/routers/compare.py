"""Law-to-law and version-to-version statutory diff endpoints with natural Arabic article ordering."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException

from api.db import connection, dict_cursor, one, row_json, rows
from api.services import compare_article_maps, compare_text

router = APIRouter(prefix="/api", tags=["Statutory Comparison"])


@router.get("/compare/versions")
def compare_versions(old_version_id: UUID, new_version_id: UUID):
    if old_version_id == new_version_id:
        raise HTTPException(status_code=422, detail="Choose two different versions.")
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            """SELECT v.version_id, v.law_id, l.law_number, l.year, l.title, v.article_number,
                      v.version_label, v.content, v.source_url, v.published_on, v.effective_from,
                      v.text_status, v.currentness_note, v.record_id, v.source_name,
                      v.corroborating_source_url, v.effective_to, v.is_verified
               FROM law_versions v
               JOIN laws l USING (law_id)
               WHERE v.version_id = ANY(%s::uuid[])""",
            ([str(old_version_id), str(new_version_id)],),
        )
        items = rows(cur)

    by_id = {str(x["version_id"]): x for x in items}
    if len(by_id) != 2:
        raise HTTPException(status_code=404, detail="One or both versions were not found.")
    old, new = by_id[str(old_version_id)], by_id[str(new_version_id)]

    return {
        "old_version": row_json({k: v for k, v in old.items() if k != "content"}),
        "new_version": row_json({k: v for k, v in new.items() if k != "content"}),
        "old_content": old["content"],
        "new_content": new["content"],
        "article_changes": compare_text(old["content"], new["content"]),
        "same_law": old["law_id"] == new["law_id"],
        "warning": "هذه مقارنة آلية حرفية/سطرية. لا تثبت العلاقة التشريعية أو الأثر القانوني؛ راجع توثيق التعديل والمصدر الرسمي.",
    }


@router.get("/compare")
def compare_laws(old_law_id: UUID, new_law_id: UUID):
    if old_law_id == new_law_id:
        raise HTTPException(status_code=422, detail="Choose two different law records.")
    with connection() as conn, dict_cursor(conn) as cur:
        laws = {}
        for law_id in (old_law_id, new_law_id):
            cur.execute(
                """SELECT law_id, law_number, year, title, category::TEXT AS category,
                          status::TEXT AS status, issue_date, source_url, text_status
                   FROM laws WHERE law_id = %s""",
                (str(law_id),),
            )
            law = one(cur)
            if not law:
                raise HTTPException(status_code=404, detail=f"Law not found: {law_id}")
            cur.execute(
                "SELECT article_number, content FROM articles WHERE law_id = %s",
                (str(law_id),),
            )
            law["articles"] = rows(cur)
            laws[law_id] = law

        cur.execute(
            """SELECT relationship, change_type, amended_article_number, amending_article_number,
                      effective_date, published_on, source_url, evidence_note, is_verified
               FROM law_amendments
               WHERE (amended_law_id = %s AND amending_law_id = %s)
                  OR (amended_law_id = %s AND amending_law_id = %s)""",
            (str(old_law_id), str(new_law_id), str(new_law_id), str(old_law_id)),
        )
        relationships = rows(cur)

    comparison = compare_article_maps(laws[old_law_id]["articles"], laws[new_law_id]["articles"])

    return {
        "old_law": row_json({k: v for k, v in laws[old_law_id].items() if k != "articles"}),
        "new_law": row_json({k: v for k, v in laws[new_law_id].items() if k != "articles"}),
        "amendment_relationships": [row_json(x) for x in relationships],
        "summary": comparison["summary"],
        "article_changes": comparison["article_changes"],
        "warning": "هذه مقارنة نصية مرتبة رقميًا بين السجلات المتاحة وليست تفسيرًا قانونيًا لأثر التعديل.",
    }
