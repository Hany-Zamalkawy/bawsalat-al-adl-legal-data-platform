-- Additive Migration 003: Arabic Normalization Search Function, Trigram Indexes, and SCD2 Version Chains
-- Preserves all operational records and never invents unknown effective dates.
BEGIN;

CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Deterministic SQL Arabic normalizer matching Python text_utils.normalize_arabic_search_query
CREATE OR REPLACE FUNCTION mizan_normalize_arabic(input_text TEXT)
RETURNS TEXT
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
AS $$
    SELECT trim(
        regexp_replace(
            translate(
                regexp_replace(
                    coalesce(input_text, ''),
                    '[\u064B-\u065F\u0670\u0640]',
                    '',
                    'g'
                ),
                'إأآٱةى٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹',
                'اااااهي01234567890123456789'
            ),
            '\s+',
            ' ',
            'g'
        )
    );
$$;

-- Trigram & FTS indexes on normalized Arabic article version text and law titles
CREATE INDEX IF NOT EXISTS idx_law_versions_norm_trgm
    ON law_versions USING GIN (mizan_normalize_arabic(content) gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_law_versions_norm_fts
    ON law_versions USING GIN (to_tsvector('simple', mizan_normalize_arabic(content)));

CREATE INDEX IF NOT EXISTS idx_laws_norm_title_trgm
    ON laws USING GIN (mizan_normalize_arabic(title) gin_trgm_ops);

-- Documented SCD Type 2 legislative version chain registry (for point-in-time "in-force" queries)
CREATE TABLE IF NOT EXISTS law_version_chains (
    chain_entry_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    base_doc_id         TEXT NOT NULL,
    version_doc_id      TEXT NOT NULL,
    base_law_id         UUID REFERENCES laws(law_id) ON DELETE SET NULL,
    version_law_id      UUID REFERENCES laws(law_id) ON DELETE SET NULL,
    doc_type            TEXT NOT NULL CHECK (doc_type IN ('law', 'regulation', 'decree')),
    doc_number          TEXT NOT NULL,
    doc_year            SMALLINT NOT NULL CHECK (doc_year BETWEEN 1800 AND 2100),
    title_ar            TEXT NOT NULL,
    role                TEXT NOT NULL,
    issued_on           DATE,
    valid_from          DATE,
    valid_to            DATE,
    date_status         TEXT NOT NULL DEFAULT 'unknown' CHECK (date_status IN ('known', 'unknown')),
    is_current_known    BOOLEAN NOT NULL DEFAULT FALSE,
    text_available      BOOLEAN NOT NULL DEFAULT FALSE,
    text_source         TEXT,
    source_note         TEXT,
    recorded_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_version_chain_pair UNIQUE (base_doc_id, version_doc_id),
    CONSTRAINT ck_chain_date_order CHECK (
        valid_to IS NULL OR valid_from IS NULL OR valid_to >= valid_from
    ),
    CONSTRAINT ck_chain_known_requires_start CHECK (
        (date_status = 'known' AND valid_from IS NOT NULL)
        OR (date_status = 'unknown' AND valid_from IS NULL AND valid_to IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_law_version_chains_base_dates
    ON law_version_chains (base_doc_id, date_status, valid_from, valid_to);

INSERT INTO schema_migrations(version) VALUES ('003_arabic_search_and_scd2_warehouse')
ON CONFLICT (version) DO NOTHING;

COMMIT;
