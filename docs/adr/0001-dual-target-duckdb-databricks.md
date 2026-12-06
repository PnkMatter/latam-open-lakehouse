# ADR 0001 — Same dbt models on two targets: DuckDB (dev/CI) and Databricks (prod)

**Status:** Accepted · 2026-12-06

## Context
The production warehouse is Databricks (Unity Catalog, Delta Lake). CI must run the full
dbt project on every pull request, but storing Databricks credentials in CI and paying for a
SQL warehouse per PR is unnecessary for a project of this size.

## Decision
- `profiles.yml` has two outputs: `duckdb` (default) and `databricks`, selected by `DBT_TARGET`.
- On DuckDB, Bronze sources read the Parquet files directly through `external_location`.
  On Databricks, the same sources are Delta tables in the `bronze` schema.
- Models only use SQL that both engines support (`make_date`, `try_cast`, `max_by`,
  `date_trunc`, `row_number()`), so no adapter-specific branches are needed.
- CI loads deterministic fixtures (a real data slice) and runs `dbt build` on DuckDB.

## Consequences
- PRs get a full build plus 35 data tests in about a minute, with no secrets and no cost.
- Any SQL that one engine lacks will fail locally or in CI first; if that happens, put the
  difference behind an `adapter.dispatch` macro instead of forking models.
- A scheduled production run on Databricks is still required to catch warehouse-specific
  issues (permissions, Delta behavior). See the Airflow DAG milestone.
