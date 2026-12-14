"""Idempotently import all curated legal datasets into reviewable PostgreSQL records.

Sources loaded:
1. `Datasets/egypt_citizen_law_seed.jsonl` (citizen-prioritized statutory articles, relations, and procedures)
2. `Datasets/manshurat_reshaped_corpus.json` (24 decoded Official Gazette statutes / 396 articles)
3. `Datasets/amendment_chains.json` (documented SCD Type 2 effective-date windows and amendment edges)

Legal provenance guarantee:
- Seeded/corpus records are never auto-marked verified unless an authorized legal editor reviews them,
  except documented SCD2 chain metadata stored explicitly in `law_version_chains` with source notes.
- Malformed JSONL lines are quarantined in `data_quality_results` by line number without altering files.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from api.db import connection, dict_cursor, one
from db_loader import normalize_category
from pipeline.corpus_analytics import build_scd2_windows
from text_utils import ArticleParser, fix_visual_order_arabic, parse_arabic_date

DATASETS_DIR = Path(__file__).resolve().parents[1] / "Datasets"
SEED = DATASETS_DIR / "egypt_citizen_law_seed.jsonl"
CORPUS = DATASETS_DIR / "manshurat_reshaped_corpus.json"
CHAINS = DATASETS_DIR / "amendment_chains.json"


def source_tier(source_type: str | None) -> str:
    label = (source_type or "").lower()
    if any(token in label for token in ("official", "government", "gazette", "agency", "primary")):
        return "government"
    if "secondary" in label or "repository" in label or "manshurat" in label:
        return "secondary"
    return "unclassified"


def ensure_law(
    cur: Any,
    law: dict[str, Any],
    source_url: str | None,
    category: str = "قانون",
    issue_date: str | None = None,
    raw_text: str | None = None,
):
    number, year = str(law["law_number"]).strip(), int(law["year"])
    safe_cat = normalize_category(category)
    parsed_issue = parse_arabic_date(issue_date) if issue_date else None

    cur.execute(
        """INSERT INTO laws(law_number, year, title, category, status, issue_date, source_url, raw_text, text_status)
           VALUES (%s, %s, %s, %s::law_category, 'غير متحقق', %s, %s, %s, 'unverified')
           ON CONFLICT (law_number, year) DO UPDATE SET
               source_url = COALESCE(laws.source_url, EXCLUDED.source_url),
               issue_date = COALESCE(laws.issue_date, EXCLUDED.issue_date),
               raw_text   = COALESCE(NULLIF(laws.raw_text, ''), EXCLUDED.raw_text)""",
        (number, year, str(law["title"]).strip(), safe_cat, parsed_issue, source_url, raw_text),
    )
    cur.execute("SELECT law_id FROM laws WHERE law_number = %s AND year = %s", (number, year))
    return one(cur)["law_id"]


def import_seed(path: Path = SEED) -> dict[str, int]:
    """Import `egypt_citizen_law_seed.jsonl` idempotently."""
    stats = {
        "records_seen": 0,
        "laws_ensured": 0,
        "article_versions_added": 0,
        "amendments_added": 0,
        "procedures_added": 0,
        "quarantined_lines": 0,
    }
    if not path.exists():
        return stats

    run_id = "seed-import:" + hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    with connection() as conn, dict_cursor(conn) as cur, path.open(encoding="utf-8") as stream:
        for line_number, raw_line in enumerate(stream, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                if not isinstance(record, dict):
                    raise ValueError("record is not an object")
            except (json.JSONDecodeError, ValueError) as exc:
                stats["quarantined_lines"] += 1
                cur.execute(
                    """INSERT INTO data_quality_results(run_id, check_name, passed, details)
                       VALUES (%s, 'seed_jsonl_parse', FALSE, %s::jsonb)
                       ON CONFLICT DO NOTHING""",
                    (run_id, json.dumps({"line": line_number, "error": str(exc)[:200]}, ensure_ascii=False)),
                )
                continue

            stats["records_seen"] += 1
            record_type = record.get("record_type")
            source_url = record.get("source_url")
            if not isinstance(source_url, str) or not source_url.startswith(("http://", "https://")):
                cur.execute(
                    """INSERT INTO data_quality_results(run_id, check_name, passed, details)
                       VALUES (%s, 'seed_source_url', FALSE, %s::jsonb)
                       ON CONFLICT DO NOTHING""",
                    (run_id, json.dumps({"line": line_number, "record_id": record.get("record_id")}, ensure_ascii=False)),
                )
                continue

            if record_type == "legal_article":
                required = (
                    record.get("law_number"),
                    record.get("year"),
                    record.get("law_title"),
                    record.get("article_number"),
                    record.get("text_ar"),
                )
                if not all(required):
                    cur.execute(
                        """INSERT INTO data_quality_results(run_id, check_name, passed, details)
                           VALUES (%s, 'seed_article_fields', FALSE, %s::jsonb)
                           ON CONFLICT DO NOTHING""",
                        (run_id, json.dumps({"line": line_number, "record_id": record.get("record_id")}, ensure_ascii=False)),
                    )
                    continue
                law_id = ensure_law(
                    cur,
                    {
                        "law_number": record["law_number"],
                        "year": record["year"],
                        "title": record["law_title"],
                    },
                    source_url,
                )
                stats["laws_ensured"] += 1
                article_number = str(record["article_number"]).strip()
                content = str(record["text_ar"]).strip()
                cur.execute(
                    """INSERT INTO articles(law_id, article_number, content)
                       VALUES (%s, %s, %s)
                       ON CONFLICT (law_id, article_number) DO NOTHING""",
                    (law_id, article_number, content),
                )
                digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
                cur.execute(
                    """INSERT INTO law_versions(
                           law_id, article_number, version_label, source_url,
                           source_tier, record_id, source_name, corroborating_source_url,
                           text_status, currentness_note, retrieved_on,
                           published_on, effective_from, effective_to,
                           content, content_sha256, is_verified
                       )
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,FALSE)
                       ON CONFLICT (law_id, (COALESCE(article_number, '')), version_label, content_sha256)
                       DO UPDATE SET
                           published_on   = COALESCE(EXCLUDED.published_on, law_versions.published_on),
                           effective_from = COALESCE(EXCLUDED.effective_from, law_versions.effective_from),
                           effective_to   = COALESCE(EXCLUDED.effective_to, law_versions.effective_to)""",
                    (
                        law_id,
                        article_number,
                        "seed:" + str(record.get("record_id") or digest[:16]),
                        source_url,
                        source_tier(record.get("source_type")),
                        record.get("record_id"),
                        record.get("source_name"),
                        record.get("corroborating_source_url"),
                        record.get("text_status", "unverified"),
                        record.get("currentness_note"),
                        record.get("retrieved_on"),
                        record.get("published_on"),
                        record.get("effective_from"),
                        record.get("effective_to"),
                        content,
                        digest,
                    ),
                )
                stats["article_versions_added"] += cur.rowcount

            elif record_type == "legislation_relationship":
                amending, primary = record.get("amending_law"), record.get("primary_law")
                if not all(
                    isinstance(x, dict) and x.get("law_number") and x.get("year") and x.get("title")
                    for x in (amending, primary)
                ):
                    cur.execute(
                        """INSERT INTO data_quality_results(run_id, check_name, passed, details)
                           VALUES (%s, 'seed_amendment_link', FALSE, %s::jsonb)
                           ON CONFLICT DO NOTHING""",
                        (run_id, json.dumps({"line": line_number, "record_id": record.get("record_id")}, ensure_ascii=False)),
                    )
                    continue
                amending_id = ensure_law(cur, amending, None)
                primary_id = ensure_law(cur, primary, None)
                cur.execute(
                    """INSERT INTO law_amendments(
                           amended_law_id, amending_law_id, relationship, change_type,
                           source_url, source_tier, record_id, source_name,
                           text_status, currentness_note, evidence_note, is_verified
                       )
                       VALUES (%s, %s, 'amends', 'amends', %s, %s, %s, %s, %s, %s, %s, FALSE)
                       ON CONFLICT (amended_law_id, amending_law_id, relationship) DO NOTHING""",
                    (
                        primary_id,
                        amending_id,
                        source_url,
                        source_tier(record.get("source_type")),
                        record.get("record_id"),
                        record.get("source_name"),
                        record.get("text_status", "unverified"),
                        record.get("currentness_note"),
                        record.get("effect_ar"),
                    ),
                )
                stats["amendments_added"] += cur.rowcount

            elif record_type in {"citizen_pathway", "official_service_guidance"}:
                steps = record.get("steps_ar") or ([record["text_ar"]] if record.get("text_ar") else None)
                title = record.get("user_goal") or record.get("service_name") or record.get("law_title")
                if not isinstance(steps, list) or not steps or not title:
                    cur.execute(
                        """INSERT INTO data_quality_results(run_id, check_name, passed, details)
                           VALUES (%s, 'seed_procedure_fields', FALSE, %s::jsonb)
                           ON CONFLICT DO NOTHING""",
                        (run_id, json.dumps({"line": line_number, "record_id": record.get("record_id")}, ensure_ascii=False)),
                    )
                    continue
                cur.execute(
                    "SELECT procedure_id FROM legal_procedures WHERE title = %s AND source_url = %s",
                    (title, source_url),
                )
                if one(cur):
                    continue
                cur.execute(
                    """INSERT INTO legal_procedures(
                           title, topic, steps, source_url, source_tier, currentness_note, is_verified
                       )
                       VALUES (%s, %s, %s::jsonb, %s, %s, %s, FALSE)""",
                    (
                        title,
                        record.get("domain", "إرشادات خدمات"),
                        json.dumps(steps, ensure_ascii=False),
                        source_url,
                        source_tier(record.get("source_type")),
                        record.get("currentness_note"),
                    ),
                )
                stats["procedures_added"] += 1

    return stats


def import_manshurat_corpus(path: Path = CORPUS) -> dict[str, int]:
    """Import decoded Official Gazette statutes and parsed articles from `manshurat_reshaped_corpus.json`."""
    stats = {"corpus_laws_loaded": 0, "corpus_articles_loaded": 0, "corpus_versions_loaded": 0}
    if not path.exists():
        return stats

    records = json.loads(path.read_text(encoding="utf-8"))
    with connection() as conn, dict_cursor(conn) as cur:
        for item in records:
            law_number = str(item.get("law_number") or "").strip()
            year = item.get("year")
            title = str(item.get("title") or "").strip()
            source_url = str(item.get("source_url") or "").strip()
            if not law_number or not year or not title or not source_url.startswith(("http://", "https://")):
                continue

            raw_text, _ = fix_visual_order_arabic(str(item.get("raw_text") or ""))
            law_id = ensure_law(
                cur,
                {"law_number": law_number, "year": int(year), "title": title},
                source_url=source_url,
                category=str(item.get("category") or "قانون"),
                issue_date=item.get("issue_date"),
                raw_text=raw_text or None,
            )
            stats["corpus_laws_loaded"] += 1

            raw_articles = item.get("articles") or []
            parsed_articles: list[tuple[str, str]] = []
            if len(raw_articles) <= 1 and raw_text:
                for art_obj in ArticleParser.parse(raw_text):
                    parsed_articles.append((art_obj.article_number, art_obj.content))
            if not parsed_articles and raw_articles:
                for art in raw_articles:
                    anum = str(art.get("article_number") or "").strip()
                    acontent, _ = fix_visual_order_arabic(str(art.get("content") or "").strip())
                    if anum and acontent:
                        parsed_articles.append((anum, acontent))

            for anum, acontent in parsed_articles:
                cur.execute(
                    """INSERT INTO articles(law_id, article_number, content)
                       VALUES (%s, %s, %s)
                       ON CONFLICT (law_id, article_number) DO NOTHING""",
                    (law_id, anum, acontent),
                )
                stats["corpus_articles_loaded"] += cur.rowcount

                digest = hashlib.sha256(acontent.encode("utf-8")).hexdigest()
                cur.execute(
                    """INSERT INTO law_versions(
                           law_id, article_number, version_label, source_url,
                           source_tier, source_name, text_status, currentness_note,
                           content, content_sha256, is_verified
                       )
                       VALUES (%s, %s, %s, %s, 'secondary', 'أرشيف منشورات قانونية',
                               'extracted_gazette_pdf',
                               'مستخرج آليًا من نسخة أرشيفية؛ تحقق من الجريدة الرسمية والتعديلات اللاحقة.',
                               %s, %s, FALSE)
                       ON CONFLICT (law_id, (COALESCE(article_number, '')), version_label, content_sha256)
                       DO NOTHING""",
                    (law_id, anum, f"manshurat:{digest[:16]}", source_url, acontent, digest),
                )
                stats["corpus_versions_loaded"] += cur.rowcount

    return stats


def import_amendment_chains(path: Path = CHAINS) -> dict[str, int]:
    """Import SCD Type 2 version chains and documented relations from `amendment_chains.json`."""
    stats = {"scd2_windows_upserted": 0, "chain_relations_upserted": 0}
    if not path.exists():
        return stats

    chains_data = json.loads(path.read_text(encoding="utf-8"))
    windows = build_scd2_windows(chains_data)
    docs_by_id = {doc["doc_id"]: doc for doc in chains_data.get("documents", [])}

    with connection() as conn, dict_cursor(conn) as cur:
        cur.execute("SELECT to_regclass('public.law_version_chains') AS tbl")
        has_chains_table = bool((one(cur) or {}).get("tbl"))

        law_id_by_doc: dict[str, Any] = {}
        for doc_id, doc in docs_by_id.items():
            cat = "لائحة" if doc.get("doc_type") == "regulation" else "قانون"
            law_uuid = ensure_law(
                cur,
                {
                    "law_number": str(doc["doc_number"]),
                    "year": int(doc["doc_year"]),
                    "title": str(doc["title_ar"]),
                },
                source_url="https://manshurat.org",
                category=cat,
                issue_date=doc.get("issued_on"),
            )
            law_id_by_doc[doc_id] = law_uuid

        if has_chains_table:
            for win in windows:
                doc_meta = docs_by_id.get(win["version_doc_id"], {})
                cur.execute(
                    """INSERT INTO law_version_chains(
                           base_doc_id, version_doc_id, base_law_id, version_law_id,
                           doc_type, doc_number, doc_year, title_ar, role,
                           issued_on, valid_from, valid_to, date_status,
                           is_current_known, text_available, text_source, source_note
                       )
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (base_doc_id, version_doc_id) DO UPDATE SET
                           valid_from       = EXCLUDED.valid_from,
                           valid_to         = EXCLUDED.valid_to,
                           date_status      = EXCLUDED.date_status,
                           is_current_known = EXCLUDED.is_current_known,
                           source_note      = EXCLUDED.source_note""",
                    (
                        win["base_doc_id"],
                        win["version_doc_id"],
                        law_id_by_doc.get(win["base_doc_id"]),
                        law_id_by_doc.get(win["version_doc_id"]),
                        win["doc_type"],
                        win["doc_number"],
                        win["doc_year"],
                        win["title_ar"],
                        win["role"],
                        win["issued_on"],
                        win["valid_from"],
                        win["valid_to"],
                        win["date_status"],
                        win["is_current_known"],
                        win["text_available"],
                        doc_meta.get("text_source"),
                        win["source_note"],
                    ),
                )
                stats["scd2_windows_upserted"] += 1

        for rel in chains_data.get("relations", []):
            src_id = law_id_by_doc.get(rel["source_doc_id"])
            tgt_id = law_id_by_doc.get(rel["target_doc_id"])
            src_doc = docs_by_id.get(rel["source_doc_id"], {})
            if not src_id or not tgt_id or src_id == tgt_id:
                continue
            rel_type = str(rel.get("relation_type") or "amends")
            cur.execute(
                """INSERT INTO law_amendments(
                       amended_law_id, amending_law_id, relationship, change_type,
                       published_on, effective_date, source_url, source_tier,
                       source_name, text_status, evidence_note, is_verified
                   )
                   VALUES (%s, %s, %s, 'amends', %s, %s, 'https://manshurat.org',
                           'secondary', 'سلسلة التعديلات الموثقة - منشورات قانونية',
                           'documented_chain', %s, TRUE)
                   ON CONFLICT (amended_law_id, amending_law_id, relationship) DO NOTHING""",
                (
                    tgt_id,
                    src_id,
                    rel_type,
                    src_doc.get("issued_on"),
                    src_doc.get("effective_on"),
                    rel.get("evidence"),
                ),
            )
            stats["chain_relations_upserted"] += cur.rowcount

    return stats


def import_all_curated_datasets() -> dict[str, Any]:
    """Run all three idempotent dataset loaders and return a combined lineage summary."""
    seed_stats = import_seed()
    corpus_stats = import_manshurat_corpus()
    chain_stats = import_amendment_chains()
    return {**seed_stats, **corpus_stats, **chain_stats}


if __name__ == "__main__":
    print(json.dumps(import_all_curated_datasets(), ensure_ascii=False, indent=2))
