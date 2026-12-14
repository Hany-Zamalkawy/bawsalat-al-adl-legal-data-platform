-- Intermediate SCD Type 2 effective-date windows derived from documented chains
-- Rule: Never invent valid_from or valid_to when date_status = 'unknown'.
with chain_rows as (
    select * from {{ ref('stg_version_chains') }}
),

known_ordered as (
    select
        chain_entry_id,
        base_doc_id,
        version_doc_id,
        base_law_id,
        version_law_id,
        doc_type,
        doc_number,
        doc_year,
        title_ar,
        role,
        issued_on,
        valid_from,
        lead(valid_from) over (
            partition by base_doc_id
            order by valid_from asc,
                     case when role like 'base%' then 0 else 1 end asc,
                     version_doc_id asc
        ) as next_valid_from,
        date_status,
        text_available,
        text_source,
        source_note
    from chain_rows
    where date_status = 'known' and valid_from is not null
),

known_windows as (
    select
        chain_entry_id,
        base_doc_id,
        version_doc_id,
        base_law_id,
        version_law_id,
        doc_type,
        doc_number,
        doc_year,
        title_ar,
        role,
        issued_on,
        valid_from,
        case
            when next_valid_from is null then null::date
            when next_valid_from > valid_from then (next_valid_from - interval '1 day')::date
            else next_valid_from
        end as valid_to,
        (next_valid_from is null) as is_current_known,
        'known'::text as date_status,
        text_available,
        text_source,
        source_note
    from known_ordered
),

unknown_windows as (
    select
        chain_entry_id,
        base_doc_id,
        version_doc_id,
        base_law_id,
        version_law_id,
        doc_type,
        doc_number,
        doc_year,
        title_ar,
        role,
        issued_on,
        null::date as valid_from,
        null::date as valid_to,
        false as is_current_known,
        'unknown'::text as date_status,
        text_available,
        text_source,
        source_note
    from chain_rows
    where date_status = 'unknown'
)

select * from known_windows
union all
select * from unknown_windows
