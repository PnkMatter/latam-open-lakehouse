"""Bronze writer.

Layout (Hive-style, readable by DuckDB, Spark and Databricks Auto Loader):

    <bronze_path>/<source>/indicator_id=<id>/ingest_date=<YYYY-MM-DD>/data.parquet

Bronze keeps values exactly as delivered (strings), plus lineage columns. Re-running the same
day overwrites that day's partition, so ingestion is idempotent.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from latam_lakehouse.catalog import Indicator
from latam_lakehouse.sources import FetchResult

SCHEMA = pa.schema(
    [
        ("source", pa.string()),
        ("source_code", pa.string()),
        ("period_raw", pa.string()),
        ("value_raw", pa.string()),
        ("source_url", pa.string()),
        ("ingested_at", pa.timestamp("us", tz="UTC")),
    ]
)


def partition_path(bronze_path: Path, indicator: Indicator, ingest_date: str) -> Path:
    return (
        bronze_path
        / indicator.source
        / f"indicator_id={indicator.indicator_id}"
        / f"ingest_date={ingest_date}"
    )


def write(
    bronze_path: Path,
    indicator: Indicator,
    result: FetchResult,
    ingested_at: datetime | None = None,
) -> Path:
    ingested_at = ingested_at or datetime.now(UTC)
    n = len(result.records)
    table = pa.Table.from_pydict(
        {
            "source": [indicator.source] * n,
            "source_code": [indicator.source_code] * n,
            "period_raw": [r.period_raw for r in result.records],
            "value_raw": [r.value_raw for r in result.records],
            "source_url": [result.source_url] * n,
            "ingested_at": [ingested_at] * n,
        },
        schema=SCHEMA,
    )
    target_dir = partition_path(bronze_path, indicator, ingested_at.date().isoformat())
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "data.parquet"
    tmp = target.with_suffix(".parquet.tmp")
    pq.write_table(table, tmp)
    tmp.replace(target)  # atomic swap: readers never see a half-written file
    return target
