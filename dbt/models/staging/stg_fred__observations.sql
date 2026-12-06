-- FRED dates are ISO; missing observations are "." and become NULL.
select
    indicator_id,
    cast(period_raw as date) as observation_date,
    try_cast(value_raw as double) as value,
    source,
    source_url,
    cast(ingested_at as timestamp) as ingested_at
from {{ source('bronze', 'fred') }}
