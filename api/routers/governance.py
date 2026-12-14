"""Amendment graph, procedures guide, update subscriptions, and data warehouse analytics endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from api.db import connection, dict_cursor, one, row_json, rows
from api.schemas import SubscriptionRequest

router = APIRouter(prefix="/api", tags=["Graph, Procedures, Subscriptions & Warehouse Analytics"])


@router.get("/graph")
def legal_graph(
    law_id: UUID | None = None,
    include_unverified: bool = False,
    limit: int = Query(default=200, ge=1, le=1000),
):
    clauses = ["1=1"] if include_unverified else ["a.is_verified = TRUE"]
    params: list = []
    if law_id:
        clauses.append("(a.amended_law_id = %s OR a.amending_law_id = %s)")
        params.extend([str(law_id), str(law_id)])
    params.append(limit)

    sql = f"""
        SELECT a.amendment_id, a.amended_law_id, a.amending_law_id,
               a.amended_article_number, a.amending_article_number,
               a.relationship, a.change_type, a.published_on, a.effective_date,
               a.source_url, a.source_name, a.evidence_note, a.is_verified,
               old.law_number AS old_number, old.year AS old_year, old.title AS old_title,
               old.category::TEXT AS old_category,
               new.law_number AS new_number, new.year AS new_year, new.title AS new_title,
               new.category::TEXT AS new_category
        FROM law_amendments a
        JOIN laws old ON old.law_id = a.amended_law_id
        JOIN laws new ON new.law_id = a.amending_law_id
        WHERE {' AND '.join(clauses)}
        ORDER BY a.is_verified DESC, a.effective_date DESC NULLS LAST, a.recorded_at DESC
        LIMIT %s
    """
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(sql, params)
        edges = rows(cur)

    nodes: dict[str, dict] = {}
    for edge in edges:
        old_key = str(edge["amended_law_id"])
        new_key = str(edge["amending_law_id"])
        nodes[old_key] = {
            "id": old_key,
            "number": edge["old_number"],
            "year": edge["old_year"],
            "title": edge["old_title"],
            "category": edge["old_category"],
        }
        nodes[new_key] = {
            "id": new_key,
            "number": edge["new_number"],
            "year": edge["new_year"],
            "title": edge["new_title"],
            "category": edge["new_category"],
        }

    return {
        "nodes": list(nodes.values()),
        "edges": [row_json(e) for e in edges],
        "include_unverified": include_unverified,
        "warning": "الخريطة تعرض العلاقات المسجلة في المستودع؛ غياب رابط لا يعني عدم وجود علاقة تشريعية أخرى.",
    }


@router.get("/procedures")
def procedures(q: str | None = None, limit: int = Query(default=50, ge=1, le=200)):
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute("SELECT count(*)::INT AS pending_count FROM legal_procedures WHERE NOT is_verified")
        pending_count = (one(cur) or {}).get("pending_count", 0)

        if q:
            cur.execute(
                """SELECT procedure_id, title, topic, jurisdiction, steps, required_documents,
                          responsible_authority, source_url, source_tier, verified_on, currentness_note
                   FROM legal_procedures
                   WHERE is_verified = TRUE AND (title ILIKE %s OR topic ILIKE %s)
                   ORDER BY verified_on DESC LIMIT %s""",
                (f"%{q}%", f"%{q}%", limit),
            )
        else:
            cur.execute(
                """SELECT procedure_id, title, topic, jurisdiction, steps, required_documents,
                          responsible_authority, source_url, source_tier, verified_on, currentness_note
                   FROM legal_procedures
                   WHERE is_verified = TRUE
                   ORDER BY verified_on DESC LIMIT %s""",
                (limit,),
            )
        result = rows(cur)

    return {
        "procedures": [row_json(x) for x in result],
        "pending_unverified_count": pending_count,
        "message": (
            None
            if result
            else "لا توجد إجراءات معتمدة مطابقة حاليًا. الإجراءات المستوردة من البذور تظل في طابور المراجعة التحريرية ولا تُعرض للمستخدمين قبل التحقق."
        ),
    }


@router.post("/subscriptions")
def subscribe(body: SubscriptionRequest):
    if not body.law_id and not body.topic:
        raise HTTPException(status_code=422, detail="Provide law_id or topic.")
    with connection() as conn, dict_cursor(conn) as cur:
        if body.law_id:
            cur.execute("SELECT 1 FROM laws WHERE law_id = %s", (str(body.law_id),))
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="Law not found.")
        cur.execute(
            """SELECT subscription_id FROM legal_subscriptions
               WHERE subscriber_id = %s
                 AND law_id IS NOT DISTINCT FROM %s
                 AND topic IS NOT DISTINCT FROM %s""",
            (str(body.subscriber_id), str(body.law_id) if body.law_id else None, body.topic),
        )
        found = one(cur)
        if found:
            return {"subscription_id": str(found["subscription_id"]), "created": False}

        cur.execute(
            """INSERT INTO legal_subscriptions(subscriber_id, law_id, topic)
               VALUES (%s, %s, %s)
               ON CONFLICT DO NOTHING
               RETURNING subscription_id""",
            (str(body.subscriber_id), str(body.law_id) if body.law_id else None, body.topic),
        )
        inserted = one(cur)
        if inserted:
            return {"subscription_id": str(inserted["subscription_id"]), "created": True}

        cur.execute(
            """SELECT subscription_id FROM legal_subscriptions
               WHERE subscriber_id = %s
                 AND law_id IS NOT DISTINCT FROM %s
                 AND topic IS NOT DISTINCT FROM %s""",
            (str(body.subscriber_id), str(body.law_id) if body.law_id else None, body.topic),
        )
        existing = one(cur)
        return {"subscription_id": str(existing["subscription_id"]), "created": False}


@router.get("/subscriptions/{subscriber_id}/list")
def list_subscriptions(subscriber_id: UUID):
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            """SELECT s.subscription_id, s.law_id, s.topic, s.created_at,
                      l.title AS law_title, l.law_number, l.year
               FROM legal_subscriptions s
               LEFT JOIN laws l USING (law_id)
               WHERE s.subscriber_id = %s
               ORDER BY s.created_at DESC""",
            (str(subscriber_id),),
        )
        return [row_json(r) for r in rows(cur)]


@router.get("/subscriptions/{subscriber_id}/notifications")
def notifications(subscriber_id: UUID, unread_only: bool = True):
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            """INSERT INTO legal_notifications(subscription_id, version_id)
               SELECT s.subscription_id, v.version_id
               FROM legal_subscriptions s
               JOIN law_versions v
                 ON (
                     s.law_id = v.law_id
                     OR (
                         s.topic IS NOT NULL
                         AND EXISTS (
                             SELECT 1 FROM laws l
                             WHERE l.law_id = v.law_id
                               AND (l.category::TEXT ILIKE s.topic OR l.title ILIKE '%' || s.topic || '%')
                         )
                     )
                 )
               WHERE s.subscriber_id = %s
                 AND v.created_at > s.created_at
                 AND v.is_verified = TRUE
               ON CONFLICT (subscription_id, version_id) DO NOTHING""",
            (str(subscriber_id),),
        )
        sql = """SELECT n.notification_id, n.created_at, n.read_at,
                        l.law_id, l.law_number, l.year, l.title,
                        v.version_id, v.article_number, v.source_url,
                        v.published_on, v.effective_from, v.effective_to
                 FROM legal_notifications n
                 JOIN legal_subscriptions s USING (subscription_id)
                 JOIN law_versions v USING (version_id)
                 JOIN laws l USING (law_id)
                 WHERE s.subscriber_id = %s"""
        if unread_only:
            sql += " AND n.read_at IS NULL"
        sql += " ORDER BY n.created_at DESC LIMIT 200"
        cur.execute(sql, (str(subscriber_id),))
        return [row_json(x) for x in rows(cur)]


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: UUID, subscriber_id: UUID):
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute(
            """UPDATE legal_notifications n
               SET read_at = now()
               FROM legal_subscriptions s
               WHERE n.subscription_id = s.subscription_id
                 AND n.notification_id = %s
                 AND s.subscriber_id = %s
               RETURNING n.notification_id""",
            (str(notification_id), str(subscriber_id)),
        )
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Notification not found.")
    return {"status": "read"}


@router.get("/analytics")
def analytics():
    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute("SELECT to_regclass('public.law_version_chains') AS tbl")
        has_chains = bool((one(cur) or {}).get("tbl"))
        chains_subquery = "(SELECT count(*) FROM law_version_chains)" if has_chains else "0"

        cur.execute(
            f"""SELECT
                (SELECT count(*) FROM laws) AS laws,
                (SELECT count(*) FROM laws WHERE EXISTS (SELECT 1 FROM articles a WHERE a.law_id = laws.law_id)) AS laws_with_articles,
                (SELECT count(*) FROM articles) AS articles,
                (SELECT count(*) FROM law_versions) AS versions,
                (SELECT count(*) FROM law_versions WHERE is_verified) AS verified_versions,
                (SELECT count(*) FROM law_amendments) AS total_amendments,
                (SELECT count(*) FROM law_amendments WHERE is_verified) AS verified_amendments,
                (SELECT count(*) FROM legal_procedures) AS total_procedures,
                (SELECT count(*) FROM legal_procedures WHERE is_verified) AS verified_procedures,
                {chains_subquery} AS scd2_version_windows,
                (SELECT count(*) FROM laws WHERE source_url IS NULL OR source_url = '') AS laws_missing_source,
                (SELECT count(*) FROM (SELECT law_number, year FROM laws GROUP BY law_number, year HAVING count(*) > 1) d) AS duplicate_law_keys,
                (SELECT count(*) FROM data_quality_results WHERE check_name = 'incomplete_article' AND NOT passed) AS incomplete_articles,
                (SELECT count(*) FROM data_quality_results WHERE NOT passed) AS failed_quality_checks,
                (SELECT count(*) FROM fact_legal_queries) AS anonymized_queries_logged,
                (SELECT count(*) FROM scrape_log WHERE status = 'failed') AS failed_pipeline_runs,
                (SELECT max(created_at) FROM scrape_log) AS last_pipeline_run,
                (SELECT max(COALESCE(retrieved_on, retrieved_at::DATE)) FROM law_versions) AS last_source_update"""
        )
        metrics = one(cur)

        cur.execute("SELECT status, count(*)::INT AS runs FROM scrape_log GROUP BY status ORDER BY status")
        run_statuses = rows(cur)

        cur.execute(
            """SELECT COALESCE(NULLIF(source_name, ''), source_url) AS source_name,
                      source_url,
                      COALESCE(source_tier, 'unclassified') AS source_tier,
                      count(*)::INT AS versions,
                      count(*) FILTER (WHERE is_verified)::INT AS verified_count,
                      max(retrieved_at) AS last_seen
               FROM law_versions
               GROUP BY COALESCE(NULLIF(source_name, ''), source_url), source_url, COALESCE(source_tier, 'unclassified')
               ORDER BY versions DESC, last_seen DESC
               LIMIT 25"""
        )
        sources = rows(cur)

        cur.execute(
            """SELECT check_name,
                      count(*) FILTER (WHERE passed)::INT AS passed_count,
                      count(*) FILTER (WHERE NOT passed)::INT AS failed_count,
                      max(checked_at) AS last_checked
               FROM data_quality_results
               GROUP BY check_name
               ORDER BY failed_count DESC, check_name ASC"""
        )
        quality_breakdown = rows(cur)

        cur.execute(
            """SELECT category::TEXT AS category, count(*)::INT AS laws_count
               FROM laws GROUP BY category ORDER BY laws_count DESC"""
        )
        category_distribution = rows(cur)

    return {
        "metrics": row_json(metrics),
        "pipeline_runs_by_status": run_statuses,
        "source_freshness": [row_json(x) for x in sources],
        "quality_breakdown": [row_json(x) for x in quality_breakdown],
        "category_distribution": category_distribution,
    }
