-- Invariant 5: Natural statutory key (law_number, publish_year) must be strictly unique in dim_law_warehouse.
select
    law_number,
    publish_year,
    count(*) as duplicate_count
from {{ ref('dim_law_warehouse') }}
group by law_number, publish_year
having count(*) > 1
