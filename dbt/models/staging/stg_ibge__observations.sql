-- SIDRA periods are YYYYMM (monthly / moving quarter) or YYYYQQ (quarter).
-- Both map to the first day of the period. Non-numeric markers ("...", "-") become NULL.
with source as (
    select b.*, i.period_format
    from {{ source('bronze', 'ibge') }} as b
    inner join {{ ref('indicators') }} as i
        on b.indicator_id = i.indicator_id
)

select
    indicator_id,
    make_date(
        cast(substr(period_raw, 1, 4) as int),
        case
            when period_format = 'yyyyqq' then (cast(substr(period_raw, 5, 2) as int) - 1) * 3 + 1
            else cast(substr(period_raw, 5, 2) as int)
        end,
        1
    ) as observation_date,
    try_cast(value_raw as double) as value,
    source,
    source_url,
    cast(ingested_at as timestamp) as ingested_at
from source
