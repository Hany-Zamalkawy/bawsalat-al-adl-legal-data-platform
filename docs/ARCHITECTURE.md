# System Architecture & Software Engineering Design

## 1. Architectural Principles

**Mizan / بوصلة العدل (`mizan-egyptian-laws`)** is architected as an end-to-end Legal Data & Software Engineering system governed by four strict engineering invariants:

1. **Zero Hallucinated Dates or Law Effect:** Publication dates, issue dates, and effective-from dates (`effective_from`) are stored in separate columns. Unknown effective dates remain `NULL` (`date_status = 'unknown'`) and are never synthesized from scraping or promulgation timestamps.
2. **Immutable Content-Addressed Snapshots:** Every ingested statutory article version is hashed with exact UTF-8 `SHA-256` (`content_sha256`). Upserts are idempotent across reruns.
3. **Human-in-the-Loop Legal Verification:** Scraped and seeded statutes land as `is_verified = FALSE`. Grounded RAG answers and public procedures only draw from records explicitly verified by an editor via constant-time `X-Admin-Token` authentication.
4. **Decoupled Operational & Analytical Planes:** Operational FastAPI traffic runs over a thread-safe `ThreadedConnectionPool` on indexed PostgreSQL + `pgvector` tables, while analytical star-schema marts (`wh_marts.*`) and SCD Type 2 effective windows are materialized and contract-tested by **dbt** and orchestrated by **Apache Airflow**.

---

## 2. Layered Backend Architecture (`api/`)

```mermaid
flowchart LR
    Client["React 18 RTL Workbench"] --> MW["Observability & Rate-Limit Middleware\n(X-Request-ID, Sliding Window, Security Headers)"]
    MW --> R1["routers/laws.py\nRegistry + SCD2 In-Force"]
    MW --> R2["routers/search.py\nArabic Hybrid RRF + Grounded RAG"]
    MW --> R3["routers/compare.py\nNatural Article Diff Engine"]
    MW --> R4["routers/governance.py\nGraph + Procedures + Analytics"]
    MW --> R5["routers/admin.py\nHMAC X-Admin-Token Review Queue"]

    R1 & R2 & R3 & R4 & R5 --> SVC["api/services.py + text_utils.py\nPure Deterministic Domain Logic"]
    R1 & R2 & R3 & R4 & R5 --> POOL["api/db.py\nThreadedConnectionPool"]
    POOL --> PG[("PostgreSQL 16 + pgvector + pg_trgm")]
```

### Key Software Engineering Highlights
- **Arabic-Aware Hybrid Retrieval (`Reciprocal Rank Fusion`):** Combines PostgreSQL `mizan_normalize_arabic()` full-text/trigram lexical search (handling `أ/إ/آ -> ا`, `ة -> ه`, `ى -> ي`, Tashkeel removal, and Eastern Arabic digits `١٤٧ -> 147`) with `pgvector` HNSW cosine similarity (`1 - (embedding <=> query_vec)`) fused via $RRF(d) = \sum_{r \in R} \frac{1}{60 + \text{rank}_r(d)}$.
- **Natural Legal Article Ordering:** Statutory comparison aligns and sorts articles numerically and ordinally (`الأولى`, `1`, `1 مكرر`, `1 مكرر ب`, `2`, `10`, `100`) rather than naive ASCII sorting (`1`, `10`, `100`, `2`).
- **Privacy-Preserving Query Telemetry:** `POST /api/assistant` never logs raw user questions; only a one-way `SHA-256` query digest, requested date key, retrieved source count, and abstention status are recorded in `fact_legal_queries`.
- **Cross-Cutting Security & Observability:** Every HTTP response carries `X-Request-ID`, `X-RateLimit-Remaining`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and emits structured JSON logs.

---

## 3. Frontend Design System (`frontend/`)

Built with **React 18 + Vite** in strict Arabic Right-to-Left (`dir="rtl"`) implementing the **Bawsalat Al-Adl Institutional Design System**:
- **Color Architecture:** Native CSS `color-scheme: light dark` with FOUC-free `<meta name="color-scheme">` synchronization, `@media (prefers-color-scheme: dark)` fallbacks, and CSS `light-dark()` tokens anchored in institutional Forest Teal (`#00352F` / `#98D2C7`).
- **Accessibility & Responsive Tables:** Semantic `<table>` regions with `@container` query responsive card stacking, sticky headers, `aria-current="page"` navigation landmarks, and UTF-8 BOM CSV exports compatible with Arabic Microsoft Excel.
