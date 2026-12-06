{{ config(severity='warn') }}

-- Publication-lag check: the latest observation of each indicator must be recent relative to
-- when it was ingested. Thresholds reflect each source's normal release lag.
with latest as (
    select
        indicator_id,
        frequency,
        max(observation_date) as last_observation,
        max(cast(ingested_at as date)) as last_ingestion
    from {{ ref('fct_indicator_observation') }}
    group by indicator_id, frequency
)

select *
from latest
where (frequency = 'daily' and last_observation < last_ingestion - interval 14 day)
   or (frequency = 'monthly' and last_observation < last_ingestion - interval 75 day)
   or (frequency = 'quarterly' and last_observation < last_ingestion - interval 200 day)
