-- BCB dates come as dd/mm/yyyy strings; values use "." as decimal separator.
select
    indicator_id,
    make_date(
        cast(substr(period_raw, 7, 4) as int),
        cast(substr(period_raw, 4, 2) as int),
        cast(substr(period_raw, 1, 2) as int)
    ) as observation_date,
    try_cast(value_raw as double) as value,
    source,
    source_url,
    cast(ingested_at as timestamp) as ingested_at
from {{ source('bronze', 'bcb') }}
