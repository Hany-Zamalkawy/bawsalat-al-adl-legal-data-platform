# Data Engineering, Medallion Pipeline & dbt Warehouse Guide

## 1. Medallion Data Architecture

| Layer | Storage / Engine | Responsibility | Key Modules |
|---|---|---|---|
| **Bronze (Raw)** | Local `raw_data/` & GCS `gs://egypt-laws-raw-data/raw/{pdf,json}/` | Immutable raw HTML/PDF capture with exponential backoff (`Tenacity`), rotating User-Agents, and local file caching. | `scraper.py`, `local_scraper.py`, `gcp_storage.py` |
| **Silver (Cleaned & Versioned)** | PostgreSQL (`laws`, `articles`, `law_versions`, `law_amendments`, `law_version_chains`) | Visual-order Official Gazette Arabic PDF decoding, regex/ordinal article segmentation, non-destructive quality flagging, deterministic deduplication, and `SHA-256` snapshotting. | `text_utils.py`, `law_data_quality.py`, `db_loader.py`, `api/import_seed.py` |
| **Gold (Dimensional & SCD2 Marts)** | PostgreSQL + **dbt** (`wh_staging`, `wh_intermediate`, `wh_marts`) | Star-schema analytical dimensions/facts, SCD Type 2 legislative validity windows, coverage tiers, and automated business-invariant quality gates. | `dbt/models/**`, `dbt/tests/**`, `pipeline/corpus_analytics.py` |

---

## 2. Solving the Egyptian Official Gazette PDF Encoding Challenge

Many Egyptian Official Gazette (`الجريدة الرسمية`) PDFs embed text layers in **visual left-to-right presentation forms** (`\uFB50-\uFDFF`, `\uFE70-\uFEFF`), producing reversed unreadable strings such as:
```text
٢٠٢٥ ﺔﻨﺴﻟ ١٤ ﻢﻗﺭ ﻥﻮﻧﺎﻗ  -->  قانون رقم ١٤ لسنة ٢٠٢٥
```
`text_utils.fix_visual_order_arabic()` automatically detects presentation-form density ($\ge 25\%$ of Arabic glyphs), reverses line order while mirroring paired brackets `()[]«»`, preserves LTR numeric/Latin runs, normalizes Unicode `NFKC`, and strips Kashida (`\u0640`). Scanned PDFs lacking native text fall back automatically to `PyMuPDF` + `pytesseract` (`ara`).

---

## 3. SCD Type 2 Legislative Effective-Date Windows

To answer **"Which version of a law was legally in force on date $D$?"** (e.g. Competition Law `3/2005` on `2016-01-01` $\rightarrow$ `Law 56/2014`), both `pipeline/corpus_analytics.py` and `dbt/models/intermediate/int_law_scd2_windows.sql` apply strict temporal rules:

1. Sort verified versions within each base statute chain (`base_doc_id`) by `valid_from`.
2. Derive `valid_to = LEAD(valid_from) - 1 day` for superseded versions, leaving the latest known version open (`valid_to IS NULL`, `is_current_known = TRUE`).
3. Keep documents whose effective date is unverified in `date_status = 'unknown'` with `valid_from = NULL` and `valid_to = NULL` — **never** closing or shifting adjacent verified windows.

---

## 4. dbt Warehouse Models & Business Invariants

Run the full warehouse build and contract suite via:
```bash
docker compose --profile warehouse run --rm dbt
```

### Gold Marts (`wh_marts`)
- `dim_law_warehouse`: Master statute dimension enriched with `coverage_tier` (`verified_statutory_text`, `unverified_articles_available`, `metadata_only_no_usable_text`), word counts, and open quality flags.
- `dim_law_version_scd2`: Effective-dated SCD Type 2 version intervals and duration metrics.
- `fct_article_warehouse`: Searchable article grain linked to latest `SHA-256` snapshot and source tier.
- `bridge_law_relation`: Directed graph edges (`amends`, `has_regulation`, `repeals`) between statutes.
- `fct_pipeline_observability`: Daily ingestion throughput and quality-gate failure rates.

### Singular Invariant Tests (`dbt/tests/`)
1. `assert_no_invented_start_dates.sql`
2. `assert_no_invented_end_dates.sql`
3. `assert_one_current_known_version_per_chain.sql`
4. `assert_scd2_windows_non_overlapping.sql`
5. `assert_law_natural_key_unique.sql`
6. `assert_verified_versions_have_effective_from.sql`
