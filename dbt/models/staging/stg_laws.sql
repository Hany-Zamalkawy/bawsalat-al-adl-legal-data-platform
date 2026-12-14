with raw_laws as (
    select
        law_id,
        trim(law_number) as law_number,
        year::integer as publish_year,
        trim(title) as title_ar,
        category::text as legal_category,
        status::text as legal_status,
        issue_date,
        published_on,
        effective_from,
        effective_to,
        nullif(trim(source_url), '') as source_url,
        coalesce(nullif(trim(source_tier), ''), 'unclassified') as source_tier,
        coalesce(nullif(trim(text_status), ''), 'unverified') as text_status,
        raw_text,
        length(coalesce(raw_text, '')) as raw_char_length,
        created_at,
        updated_at,
        last_verified_at
    from {{ source('operational', 'laws') }}
)

select
    *,
    concat(law_number, '/', publish_year::text) as natural_law_key,
    (source_url is not null) as has_source_url,
    (length(trim(coalesce(raw_text, ''))) > 0) as has_raw_text
from raw_laws
