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
    valid_to,
    is_current_known,
    date_status,
    text_available,
    text_source,
    source_note,
    case
        when date_status = 'unknown' then null::integer
        when valid_to is not null then (valid_to - valid_from) + 1
        else (current_date - valid_from)
    end as effective_duration_days
from {{ ref('int_law_scd2_windows') }}
