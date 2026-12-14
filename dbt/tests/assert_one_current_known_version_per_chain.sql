-- Invariant 3: Every base statute/regulation with at least one known date must have exactly one current open version.
select
    base_doc_id,
    count(*) filter (where is_current_known) as current_count
from {{ ref('dim_law_version_scd2') }}
where date_status = 'known'
group by base_doc_id
having count(*) filter (where is_current_known) <> 1
