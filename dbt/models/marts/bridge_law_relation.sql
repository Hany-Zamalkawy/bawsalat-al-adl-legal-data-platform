select
    rel.amendment_id,
    rel.amended_law_id as target_law_id,
    target_law.natural_law_key as target_law_key,
    target_law.title_ar as target_law_title,
    rel.amending_law_id as source_law_id,
    source_law.natural_law_key as source_law_key,
    source_law.title_ar as source_law_title,
    rel.amended_article_number,
    rel.amending_article_number,
    rel.relationship,
    rel.change_type,
    rel.published_on,
    rel.effective_date,
    rel.source_url,
    rel.source_tier,
    rel.text_status,
    rel.evidence_note,
    rel.currentness_note,
    rel.is_verified,
    rel.recorded_at
from {{ ref('stg_law_amendments') }} rel
join {{ ref('stg_laws') }} target_law on target_law.law_id = rel.amended_law_id
join {{ ref('stg_laws') }} source_law on source_law.law_id = rel.amending_law_id
