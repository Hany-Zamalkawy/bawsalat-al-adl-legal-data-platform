select
    quality_id,
    run_id,
    law_id,
    check_name,
    passed,
    details,
    checked_at,
    checked_at::date as checked_date
from {{ source('operational', 'data_quality_results') }}
