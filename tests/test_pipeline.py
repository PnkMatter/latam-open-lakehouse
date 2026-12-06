from datetime import date

import httpx
import pyarrow.parquet as pq
import pytest
import respx

from latam_lakehouse import pipeline
from latam_lakehouse.sources import fred


def test_list_indicator_ids_filters_by_source():
    all_ids = pipeline.list_indicator_ids()
    fred_ids = pipeline.list_indicator_ids("fred")
    assert set(fred_ids) < set(all_ids)
    assert all(i.startswith(("us_", "glb_")) for i in fred_ids)


def test_get_indicator_unknown_raises():
    with pytest.raises(KeyError, match="Unknown indicator_id"):
        pipeline.get_indicator("does_not_exist")


def test_ingest_fixture_writes_every_indicator(tmp_path):
    for indicator_id in pipeline.list_indicator_ids():
        report = pipeline.ingest_fixture(indicator_id, tmp_path)
        assert report.rows > 0
        assert pq.ParquetFile(report.path).metadata.num_rows == report.rows


@respx.mock
def test_ingest_indicator_end_to_end(tmp_path):
    respx.get(fred.BASE_URL).mock(
        return_value=httpx.Response(200, text="observation_date,FEDFUNDS\n2026-11-01,3.88\n")
    )
    report = pipeline.ingest_indicator(
        "us_fed_funds", date(2026, 1, 1), date(2026, 12, 31), tmp_path
    )
    assert report.to_dict()["rows"] == 1
    assert "indicator_id=us_fed_funds" in report.path
