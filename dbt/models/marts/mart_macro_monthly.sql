-- Wide monthly table that powers the public dashboard. Grain: one row per month.
-- Derived metrics:
--   * br_ipca_12m: IPCA compounded over the trailing 12 months (needs 12 observations)
--   * us_cpi_yoy: CPI change versus the same month one year earlier
--   * br_real_rate / us_real_rate: policy rate minus trailing inflation (ex-post real rate)
with pivoted as (
    select
        month_start,
        max(case when indicator_id = 'br_selic_target' then end_of_period_value end) as br_selic,
        max(case when indicator_id = 'br_ipca_monthly' then avg_value end) as br_ipca_mom,
        max(case when indicator_id = 'br_usd_brl' then avg_value end) as usd_brl,
        max(case when indicator_id = 'br_unemployment' then avg_value end) as br_unemployment,
        max(case when indicator_id = 'br_gdp_qoq' then avg_value end) as br_gdp_qoq,
        max(case when indicator_id = 'us_fed_funds' then avg_value end) as us_fed_funds,
        max(case when indicator_id = 'us_cpi' then avg_value end) as us_cpi_index,
        max(case when indicator_id = 'us_treasury_10y' then avg_value end) as us_treasury_10y,
        max(case when indicator_id = 'glb_brent' then avg_value end) as brent_usd
    from {{ ref('fct_indicator_monthly') }}
    group by month_start
),

windowed as (
    select
        *,
        count(br_ipca_mom) over trailing_12m as ipca_obs_12m,
        sum(ln(1 + br_ipca_mom / 100)) over trailing_12m as ipca_log_12m,
        lag(us_cpi_index, 12) over (order by month_start) as us_cpi_index_12m_ago
    from pivoted
    window trailing_12m as (order by month_start rows between 11 preceding and current row)
),

derived as (
    select
        month_start,
        br_selic,
        br_ipca_mom,
        case when ipca_obs_12m = 12 then (exp(ipca_log_12m) - 1) * 100 end as br_ipca_12m,
        usd_brl,
        br_unemployment,
        br_gdp_qoq,
        us_fed_funds,
        us_cpi_index,
        (us_cpi_index / nullif(us_cpi_index_12m_ago, 0) - 1) * 100 as us_cpi_yoy,
        us_treasury_10y,
        brent_usd
    from windowed
)

select
    *,
    br_selic - br_ipca_12m as br_real_rate,
    us_fed_funds - us_cpi_yoy as us_real_rate,
    (br_selic - br_ipca_12m) - (us_fed_funds - us_cpi_yoy) as real_rate_differential
from derived
