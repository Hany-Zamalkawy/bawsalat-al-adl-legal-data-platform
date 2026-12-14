-- Invariant 2: Unknown-date chain entries and open current versions must never invent a synthetic valid_to date.
select *
from {{ ref('dim_law_version_scd2') }}
where (date_status = 'unknown' and valid_to is not null)
   or (is_current_known = true and valid_to is not null)
