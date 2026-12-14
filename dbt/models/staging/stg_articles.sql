select
    article_id,
    law_id,
    trim(article_number) as article_number,
    content as article_text,
    length(content) as char_count,
    coalesce(array_length(regexp_split_to_array(trim(content), '\s+'), 1), 0) as word_count,
    created_at
from {{ source('operational', 'articles') }}
where length(trim(coalesce(content, ''))) > 0
