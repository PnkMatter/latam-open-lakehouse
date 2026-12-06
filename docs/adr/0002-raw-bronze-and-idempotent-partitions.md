# ADR 0002 — Bronze stores raw strings in daily, overwritable partitions

**Status:** Accepted · 2026-12-06

## Context
The sources disagree on formats: BCB uses `dd/mm/yyyy`, IBGE uses period codes
(`YYYYMM` / `YYYYQQ`), and FRED uses ISO dates with `.` for missing values. Sources also
revise past values, and jobs get retried.

## Decision
- Bronze keeps `period_raw` and `value_raw` **exactly as delivered** (strings), plus lineage
  (`source_url`, `ingested_at`). All parsing happens in dbt staging, where it is versioned
  and tested.
- Layout: `bronze/<source>/indicator_id=<id>/ingest_date=<date>/data.parquet` (Hive-style).
- A re-run on the same day **overwrites** that day's partition through an atomic
  write-then-rename, so retries never duplicate data or leave partial files.
- Each day's full pull is kept. `int_observations__deduplicated` keeps the latest ingestion per
  indicator and date, so source revisions win and history stays auditable.

## Consequences
- A parsing bug can be fixed and replayed from Bronze without calling the APIs again.
- Storage grows with every ingestion day (small here: about 15k rows per day). A retention or
  compaction policy can be added later.
- Readable by DuckDB, Spark and Databricks Auto Loader with no conversion.
