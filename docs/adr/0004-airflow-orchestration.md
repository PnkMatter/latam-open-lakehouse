# ADR 0004 — Airflow orchestration: one mapped task per indicator, dbt in its own virtualenv

**Status:** Accepted · 2026-12-06

## Context
The pipeline must run daily, tolerate a flaky public API without losing the whole run, absorb
source revisions, and stay testable in CI without network access.

## Decision
- **Airflow 3.4** with the TaskFlow SDK (`airflow.sdk`). DAG `latam_lakehouse_daily`, daily at
  09:00 UTC, `catchup=False`, `max_active_runs=1`, `dagrun_timeout=1h`.
- **Dynamic task mapping:** `ingest.expand(indicator_id=list_indicators())` creates one task per
  catalog row (at most 4 in parallel). Each retries on its own with exponential backoff
  (3 retries, 2 to 30 min). Adding an indicator to the catalog needs no DAG change.
- **Lookback instead of full reload:** a normal run re-pulls the last 400 days, which covers
  BCB/IBGE/FRED revision windows. `full_refresh=true` backfills from 2015. The dedup model
  keeps the latest ingestion per date, so overlap is harmless (ADR 0002).
- **Completeness gate:** `validate_ingestion` fails the run before dbt if any indicator
  returned zero rows, so dashboards never silently lose a series.
- **dbt runs through `BashOperator` from a separate virtualenv** (`DBT_BIN`). dbt and Airflow
  pin conflicting dependencies, and isolating them is the documented best practice.
  `dbt build --fail-fast` runs the models and all tests; `dbt source freshness` follows.
- **Alerting:** `on_failure_callback` posts to `ALERT_WEBHOOK_URL` (Slack/Teams) when set.
- **`mode=fixtures` param:** the same DAG runs offline on the fixture slice. CI builds the real
  Docker image and executes the whole DAG with `airflow dags test`.

## Alternatives considered
- **Astronomer Cosmos** (one Airflow task per dbt model): finer retries and lineage in the UI,
  but heavier for 8 models. Revisit when the project grows.
- **One task ingesting everything:** simpler, but a single API outage would fail and retry
  every source.

## Consequences
- The first production run must use `full_refresh=true`; later runs are incremental.
- The `airflow` CI job takes several minutes (image build), traded for real end-to-end
  confidence on every PR.
