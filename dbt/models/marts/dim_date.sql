with spine as (
    {{ dbt_utils.date_spine(
        datepart="day",
        start_date="cast('" ~ var('date_spine_start') ~ "' as date)",
        end_date="cast('" ~ var('date_spine_end') ~ "' as date)"
    ) }}
)

select
    cast(date_day as date) as date_day,
    cast(extract(year from date_day) as int) as year,
    cast(extract(quarter from date_day) as int) as quarter,
    cast(extract(month from date_day) as int) as month,
    cast(date_trunc('month', date_day) as date) as month_start,
    cast(extract(dayofweek from date_day) as int) as day_of_week
from spine
