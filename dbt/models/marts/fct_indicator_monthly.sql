-- Grain: one row per indicator per month. Daily series are aggregated (average and
-- end-of-month value); monthly series pass through; quarterly series stay on the quarter's
-- first month. Makes series with different frequencies comparable on one chart.
select
    indicator_id,
    country_code,
    cast(date_trunc('month', observation_date) as date) as month_start,
    frequency,
    unit,
    avg(value) as avg_value,
    max_by(value, observation_date) as end_of_period_value,
    min(value) as min_value,
    max(value) as max_value,
    count(*) as observation_count
from {{ ref('fct_indicator_observation') }}
group by indicator_id, country_code, cast(date_trunc('month', observation_date) as date), frequency, unit
