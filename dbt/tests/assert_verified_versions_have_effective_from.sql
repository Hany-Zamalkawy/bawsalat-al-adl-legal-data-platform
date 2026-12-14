-- Invariant 6: Any version marked legally verified in operational law_versions must have an explicit effective_from date.
select
    version_id,
    law_id,
    article_number
from {{ ref('stg_law_versions') }}
where is_verified = true
  and effective_from is null
