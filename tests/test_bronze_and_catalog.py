from datetime import UTC, datetime

import pyarrow.parquet as pq
import pytest

from latam_lakehouse import bronze
from latam_lakehouse.catalog import load_catalog
from latam_lakehouse.sources import FetchResult, RawRecord


def test_catalog_loads_and_is_consistent():
    catalog = load_catalog()
    assert len(catalog) >= 9
    assert {i.source for i in catalog} == {"bcb", "ibge", "fred"}
    assert all(i.frequency in {"daily", "monthly", "quarterly"} for i in catalog)


def test_catalog_rejects_duplicates(tmp_path):
    csv = tmp_path / "indicators.csv"
    header = "indicator_id,source,source_code,country_code,name,unit,frequency,period_format\n"
    row = "x,bcb,1,BR,X,%,daily,dd/mm/yyyy\n"
    csv.write_text(header + row + row, encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate"):
        load_catalog(csv)


def _result(n: int) -> FetchResult:
    return FetchResult(
        records=[
            RawRecord(period_raw=f"2026-11-{d:02d}", value_raw=str(d)) for d in range(1, n + 1)
        ],
        source_url="https://example.test",
    )


def test_bronze_write_layout_and_schema(tmp_path):
    ind = next(i for i in load_catalog() if i.indicator_id == "us_fed_funds")
    ts = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)
    path = bronze.write(tmp_path, ind, _result(3), ingested_at=ts)
    expected_dir = tmp_path / "fred" / "indicator_id=us_fed_funds" / "ingest_date=2026-12-01"
    assert path == expected_dir / "data.parquet"
    file = pq.ParquetFile(path)  # read the file itself, without Hive partition inference
    assert file.schema_arrow.equals(bronze.SCHEMA)
    assert file.metadata.num_rows == 3


def test_bronze_rerun_same_day_overwrites_partition(tmp_path):
    ind = next(i for i in load_catalog() if i.indicator_id == "us_fed_funds")
    ts = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)
    bronze.write(tmp_path, ind, _result(5), ingested_at=ts)
    path = bronze.write(tmp_path, ind, _result(2), ingested_at=ts.replace(hour=9))
    assert pq.ParquetFile(path).metadata.num_rows == 2
    assert len(list(path.parent.iterdir())) == 1  # no leftover temp files
