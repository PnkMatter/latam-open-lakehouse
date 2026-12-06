# Interview notes — LATAM Open Lakehouse

Short answers to the questions this project tends to raise. Read the linked file for detail.

**1. Why dbt for the transformations instead of plain PySpark?**
The transformations are relational (parse, cast, deduplicate, join, aggregate). dbt gives
version-controlled SQL, a dependency graph, built-in tests, documentation and lineage, and
it runs unchanged on DuckDB and Databricks (ADR 0001). PySpark is still the right tool for
ingestion or for logic that does not fit SQL.

**2. How is ingestion idempotent?**
Each run writes `ingest_date=<today>` with an atomic write-then-rename. Re-running the same day
replaces that partition instead of appending (ADR 0002, `bronze.py`, and the test
`test_bronze_rerun_same_day_overwrites_partition`).

**3. What happens when a source revises past values?**
Every daily pull is kept in Bronze. `int_observations__deduplicated` ranks rows by
`ingested_at` and keeps the newest per indicator and date, so revisions win and older versions
remain auditable.

**4. Where do data quality checks run, and what do they block?**
42 dbt tests (not_null, unique, unique combinations, relationships to the dimensions,
accepted values, accepted ranges, plausibility bounds per indicator) run in `dbt build`. A
failing test stops downstream models and fails CI. Staleness is a warning-level test because
publication lags vary.

**5. How do you handle an API schema change?**
Bronze stores raw strings, so ingestion rarely breaks. If a field is renamed, the connector
test fails. If a unit or format changes, the staging parse or the bounds test fails the build
before dashboards are affected. The fix happens in staging, and the data is replayed from Bronze.

**6. Why keep raw strings in Bronze instead of typed values?**
Parsing is a business rule (date formats, missing markers like `.` or `...`). Keeping it in
versioned SQL means a bug can be fixed and replayed without calling the APIs again.

**7. How does CI run dbt without warehouse credentials?**
It loads a fixture slice of real data into Bronze and builds on DuckDB (ADR 0001).

**8. BCB limits daily series to 10-year ranges. How do you handle it?**
`bcb.windows()` splits the range into contiguous windows shorter than 10 years, including the
Feb 29 edge case, and treats the API's 404 "no values" response as an empty window
(tests in `test_sources.py`).

**9. How would this scale to hundreds of series?**
The ingestion loop is per indicator, so it parallelizes trivially (Airflow dynamic task
mapping). The intermediate model could become incremental (`is_incremental`, keyed on
`ingested_at`), and Bronze could move to Auto Loader with a compaction policy.

**10. What would you add next?**
Airflow orchestration with retries and SLAs, incremental models, a production run on
Databricks, freshness alerts, and a public dashboard.
