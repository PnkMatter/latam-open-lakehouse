# ADR 0003 — The indicator catalog (dbt seed) drives both ingestion and modeling

**Status:** Accepted · 2026-12-06

## Context
Adding an indicator usually means touching several places: the ingestion config, the
dimension table, and the validation rules. They drift apart.

## Decision
`dbt/seeds/indicators.csv` is the only place an indicator is declared. It holds the source,
source code, unit, frequency, period format and plausibility bounds (`min_value`/`max_value`).
- Python ingestion reads it to decide what to fetch.
- dbt loads it as a seed, which becomes `dim_indicator`.
- The singular test `assert_values_within_indicator_bounds` uses its bounds.

## Consequences
- Adding a series is one CSV row (plus a fixture refresh for CI).
- The bounds act as a lightweight data contract: a unit change at the source (e.g. a rate
  switching from % to basis points) fails the build instead of reaching dashboards.
