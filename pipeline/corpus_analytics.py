"""Analytical & temporal SCD2 computation utilities for the Mizan Legal Data Warehouse."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from config import LocalPipelineConfig
from text_utils import ArticleParser, fix_visual_order_arabic


def build_scd2_windows(amendment_chains: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Build deterministic SCD Type 2 effective-date windows from `amendment_chains.json`
    without inventing dates when `effective_on` is unknown/null.

    Follows the strict legal warehouse rule:
    - Each base law/regulation and its dated amendments form ordered half-open or
      day-bounded effective intervals `[valid_from, valid_to]`.
    - Documents with missing `effective_on` receive `date_status = 'unknown'` and
      never close or shift prior verified windows.
    """
    docs_by_id = {doc["doc_id"]: doc for doc in amendment_chains.get("documents", [])}
    relations = amendment_chains.get("relations", [])

    # Map base_doc_id -> list of amending doc_ids
    amendments_by_base: dict[str, list[str]] = {}
    for doc in docs_by_id.values():
        if doc.get("role") in {"base_law", "base_regulation"}:
            amendments_by_base.setdefault(doc["doc_id"], [])

    for rel in relations:
        if rel.get("relation_type") == "amends":
            target = rel["target_doc_id"]
            source = rel["source_doc_id"]
            if target in docs_by_id and source in docs_by_id:
                amendments_by_base.setdefault(target, []).append(source)

    windows: list[dict[str, Any]] = []
    for base_id, amending_ids in sorted(amendments_by_base.items()):
        chain_docs = [docs_by_id[base_id]] + [
            docs_by_id[aid] for aid in amending_ids if aid in docs_by_id
        ]

        known_docs: list[tuple[date, str, dict[str, Any]]] = []
        unknown_docs: list[dict[str, Any]] = []
        for doc in chain_docs:
            eff_raw = doc.get("effective_on")
            if eff_raw:
                known_docs.append((date.fromisoformat(eff_raw), doc["doc_id"], doc))
            else:
                unknown_docs.append(doc)

        known_docs.sort(key=lambda item: (item[0], 0 if item[2].get("role", "").startswith("base") else 1, item[1]))

        for idx, (eff_from, doc_id, doc) in enumerate(known_docs):
            next_start = known_docs[idx + 1][0] if idx + 1 < len(known_docs) else None
            # When two amendments take effect on the exact same date, keep zero-day transition valid_to = next_start
            valid_to = (
                next_start - timedelta(days=1)
                if next_start and next_start > eff_from
                else next_start
            )
            windows.append(
                {
                    "base_doc_id": base_id,
                    "version_doc_id": doc_id,
                    "doc_number": str(doc["doc_number"]),
                    "doc_year": int(doc["doc_year"]),
                    "doc_type": doc["doc_type"],
                    "title_ar": doc["title_ar"],
                    "role": doc["role"],
                    "issued_on": doc.get("issued_on"),
                    "valid_from": eff_from.isoformat(),
                    "valid_to": valid_to.isoformat() if valid_to else None,
                    "is_current_known": next_start is None,
                    "date_status": "known",
                    "text_available": bool(doc.get("text_available")),
                    "source_note": doc.get("source_note"),
                }
            )

        for doc in unknown_docs:
            windows.append(
                {
                    "base_doc_id": base_id,
                    "version_doc_id": doc["doc_id"],
                    "doc_number": str(doc["doc_number"]),
                    "doc_year": int(doc["doc_year"]),
                    "doc_type": doc["doc_type"],
                    "title_ar": doc["title_ar"],
                    "role": doc["role"],
                    "issued_on": doc.get("issued_on"),
                    "valid_from": None,
                    "valid_to": None,
                    "is_current_known": False,
                    "date_status": "unknown",
                    "text_available": bool(doc.get("text_available")),
                    "source_note": doc.get("source_note"),
                }
            )

    return windows


def resolve_version_in_force(
    windows: list[dict[str, Any]],
    base_doc_id: str,
    as_of: date,
) -> dict[str, Any] | None:
    """
    Resolve which known version of `base_doc_id` was in force on `as_of`.

    Never guesses across rows with `date_status == 'unknown'`.
    """
    candidates = []
    for win in windows:
        if win.get("base_doc_id") != base_doc_id or win.get("date_status") != "known":
            continue
        start = date.fromisoformat(win["valid_from"])
        end = date.fromisoformat(win["valid_to"]) if win.get("valid_to") else None
        if start <= as_of and (end is None or as_of <= end):
            candidates.append((start, win))
    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return candidates[0][1]


def profile_local_datasets(datasets_dir: Path | None = None) -> dict[str, Any]:
    """Compute an offline engineering profile across all curated files in `Datasets/`."""
    base = datasets_dir or LocalPipelineConfig.DATASETS_DIR
    summary: dict[str, Any] = {
        "citizen_seed_records": 0,
        "citizen_seed_by_type": {},
        "priority_laws_count": 0,
        "source_catalog_entries": 0,
        "manshurat_corpus_laws": 0,
        "manshurat_corpus_articles": 0,
        "scd2_windows_count": 0,
        "scd2_relations_count": 0,
    }

    seed_path = base / "egypt_citizen_law_seed.jsonl"
    if seed_path.exists():
        by_type: Counter[str] = Counter()
        for line in seed_path.read_text(encoding="utf-8").splitlines():
            raw = line.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict):
                    summary["citizen_seed_records"] += 1
                    by_type[str(obj.get("record_type", "unknown"))] += 1
            except json.JSONDecodeError:
                continue
        summary["citizen_seed_by_type"] = dict(by_type)

    priority_path = base / "citizen_law_priority_catalog.json"
    if priority_path.exists():
        pdata = json.loads(priority_path.read_text(encoding="utf-8"))
        laws_list = pdata.get("laws") or pdata.get("priority_laws") or (pdata if isinstance(pdata, list) else [])
        summary["priority_laws_count"] = len(laws_list)

    sources_path = base / "legal_sources_catalog.json"
    if sources_path.exists():
        sdata = json.loads(sources_path.read_text(encoding="utf-8"))
        sources_list = sdata.get("sources") or (sdata if isinstance(sdata, list) else [])
        summary["source_catalog_entries"] = len(sources_list)

    corpus_path = base / "manshurat_reshaped_corpus.json"
    if corpus_path.exists():
        cdata = json.loads(corpus_path.read_text(encoding="utf-8"))
        summary["manshurat_corpus_laws"] = len(cdata)
        art_total = 0
        for item in cdata:
            raw_arts = item.get("articles") or []
            raw_text = item.get("raw_text") or ""
            if len(raw_arts) <= 1 and raw_text:
                decoded, _ = fix_visual_order_arabic(raw_text)
                parsed = ArticleParser.parse(decoded)
                arts = parsed if parsed else raw_arts
            else:
                arts = raw_arts
            art_total += len(arts)
        summary["manshurat_corpus_articles"] = art_total

    chains_path = base / "amendment_chains.json"
    if chains_path.exists():
        chains = json.loads(chains_path.read_text(encoding="utf-8"))
        windows = build_scd2_windows(chains)
        summary["scd2_windows_count"] = len(windows)
        summary["scd2_relations_count"] = len(chains.get("relations", []))

    return summary
