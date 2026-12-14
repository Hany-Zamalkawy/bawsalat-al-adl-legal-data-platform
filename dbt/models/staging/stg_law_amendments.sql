select
    amendment_id,
    amended_law_id,
    amending_law_id,
    nullif(trim(amended_article_number), '') as amended_article_number,
    nullif(trim(amending_article_number), '') as amending_article_number,
    relationship,
    change_type,
    published_on,
    effective_date,
    source_url,
    coalesce(nullif(trim(source_tier), ''), 'unclassified') as source_tier,
    coalesce(nullif(trim(text_status), ''), 'unverified') as text_status,
    evidence_note,
    currentness_note,
    is_verified,
    recorded_at
from {{ source('operational', 'law_amendments') }}
