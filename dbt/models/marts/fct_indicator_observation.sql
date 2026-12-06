-- Grain: one row per indicator per observation date, missing values removed.
select
    o.indicator_id,
    i.country_code,
    o.observation_date,
    o.value,
    i.frequency,
    i.unit,
    o.source,
    o.ingested_at
from {{ ref('int_observations__deduplicated') }} as o
inner join {{ ref('dim_indicator') }} as i
    on o.indicator_id = i.indicator_id
where o.value is not null
