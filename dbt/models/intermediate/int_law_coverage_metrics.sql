with article_agg as (
    select
        law_id,
        count(*) as parsed_article_count,
        sum(word_count) as total_article_words,
        round(avg(word_count), 1) as avg_article_words
    from {{ ref('stg_articles') }}
    group by law_id
),

version_agg as (
    select
        law_id,
        count(*) as version_snapshot_count,
        count(*) filter (where is_verified) as verified_snapshot_count,
        max(coalesce(retrieved_on, retrieved_at::date)) as latest_retrieved_date
    from {{ ref('stg_law_versions') }}
    group by law_id
),

quality_agg as (
    select
        law_id,
        count(*) filter (where not passed) as open_quality_issues
    from {{ ref('stg_quality_results') }}
    where law_id is not null
    group by law_id
)

select
    l.law_id,
    l.natural_law_key,
    coalesce(a.parsed_article_count, 0) as parsed_article_count,
    coalesce(a.total_article_words, 0) as total_article_words,
    coalesce(a.avg_article_words, 0) as avg_article_words,
    coalesce(v.version_snapshot_count, 0) as version_snapshot_count,
    coalesce(v.verified_snapshot_count, 0) as verified_snapshot_count,
    v.latest_retrieved_date,
    coalesce(q.open_quality_issues, 0) as open_quality_issues,
    case
        when coalesce(v.verified_snapshot_count, 0) > 0 then 'verified_statutory_text'
        when coalesce(a.parsed_article_count, 0) > 0 then 'unverified_articles_available'
        else 'metadata_only_no_usable_text'
    end as coverage_tier
from {{ ref('stg_laws') }} l
left join article_agg a using (law_id)
left join version_agg v using (law_id)
left join quality_agg q using (law_id)
