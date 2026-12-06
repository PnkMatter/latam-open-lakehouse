select
    indicator_id,
    name as indicator_name,
    source,
    source_code,
    country_code,
    unit,
    frequency,
    min_value,
    max_value
from {{ ref('indicators') }}
