-- Invariant 1: Unknown-date chain entries must never be assigned a synthetic valid_from date.
select *
from {{ ref('dim_law_version_scd2') }}
where date_status = 'unknown'
  and valid_from is not null
