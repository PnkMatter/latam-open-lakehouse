-- Plausibility check: every value must fall inside the [min_value, max_value] range declared
-- for its indicator in the catalog. Catches unit changes, parsing bugs and bad source data.
select
    f.indicator_id,
    f.observation_date,
    f.value,
    i.min_value,
    i.max_value
from {{ ref('fct_indicator_observation') }} as f
inner join {{ ref('dim_indicator') }} as i
    on f.indicator_id = i.indicator_id
where f.value < i.min_value
   or f.value > i.max_value
