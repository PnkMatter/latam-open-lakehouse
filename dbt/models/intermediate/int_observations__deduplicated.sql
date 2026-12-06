-- Bronze keeps one partition per ingestion day, so the same observation can appear several
-- times (and sources sometimes revise past values). Keep the most recent ingestion.
with unioned as (
    select * from {{ ref('stg_bcb__observations') }}
    union all
    select * from {{ ref('stg_ibge__observations') }}
    union all
    select * from {{ ref('stg_fred__observations') }}
),

ranked as (
    select
        *,
        row_number() over (
            partition by indicator_id, observation_date
            order by ingested_at desc
        ) as recency_rank
    from unioned
)

select
    indicator_id,
    observation_date,
    value,
    source,
    source_url,
    ingested_at
from ranked
where recency_rank = 1
