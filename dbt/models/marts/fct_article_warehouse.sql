with latest_version_meta as (
    select distinct on (law_id, article_number)
        law_id,
        article_number,
        version_id,
        content_sha256,
        source_url,
        source_tier,
        text_status,
        published_on,
        effective_from,
        effective_to,
        is_verified
    from {{ ref('stg_law_versions') }}
    where article_number is not null
    order by law_id, article_number, is_verified desc, retrieved_at desc
)

select
    a.article_id,
    a.law_id,
    l.natural_law_key,
    l.law_number,
    l.publish_year,
    l.title_ar as law_title_ar,
    l.legal_category,
    a.article_number,
    a.article_text,
    a.char_count,
    a.word_count,
    v.version_id as latest_version_id,
    v.content_sha256,
    coalesce(v.source_url, l.source_url) as source_url,
    coalesce(v.source_tier, l.source_tier) as source_tier,
    coalesce(v.text_status, l.text_status) as text_status,
    v.published_on,
    v.effective_from,
    v.effective_to,
    coalesce(v.is_verified, false) as is_verified,
    a.created_at
from {{ ref('stg_articles') }} a
join {{ ref('stg_laws') }} l using (law_id)
left join latest_version_meta v
    on v.law_id = a.law_id and v.article_number = a.article_number
