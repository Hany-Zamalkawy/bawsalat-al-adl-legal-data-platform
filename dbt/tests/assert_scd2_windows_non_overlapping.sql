-- Invariant 4: Known SCD2 windows for the same base document must not overlap on non-zero-day spans.
with known as (
    select
        base_doc_id,
        version_doc_id,
        valid_from,
        coalesce(valid_to, '9999-12-31'::date) as effective_end
    from {{ ref('dim_law_version_scd2') }}
    where date_status = 'known'
      and (valid_to is null or valid_to > valid_from)
)

select
    a.base_doc_id,
    a.version_doc_id as version_a,
    b.version_doc_id as version_b
from known a
join known b
  on a.base_doc_id = b.base_doc_id
 and a.version_doc_id < b.version_doc_id
 and a.valid_from <= b.effective_end
 and b.valid_from <= a.effective_end
