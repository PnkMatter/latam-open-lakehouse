"""Reusable ingestion steps, shared by the CLI and the Airflow DAG.

Each function handles exactly one indicator, so an orchestrator can fan out one task per
indicator and retry them independently.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from latam_lakehouse import bronze
from latam_lakehouse.catalog import Indicator, load_catalog
from latam_lakehouse.http import make_client
from latam_lakehouse.sources import FetchResult, RawRecord, get_fetcher

log = logging.getLogger(__name__)

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "sample_bronze.json"
FIXTURE_INGESTED_AT = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)


@dataclass(frozen=True)
class IngestionReport:
    indicator_id: str
    rows: int
    path: str

    def to_dict(self) -> dict:
        return asdict(self)


def get_indicator(indicator_id: str) -> Indicator:
    catalog = {i.indicator_id: i for i in load_catalog()}
    try:
        return catalog[indicator_id]
    except KeyError:
        raise KeyError(f"Unknown indicator_id: {indicator_id}") from None


def list_indicator_ids(source: str = "all") -> list[str]:
    return [i.indicator_id for i in load_catalog() if source in ("all", i.source)]


def ingest_indicator(
    indicator_id: str, start: date, end: date, bronze_path: Path
) -> IngestionReport:
    """Fetch one indicator from its API and write it to Bronze."""
    indicator = get_indicator(indicator_id)
    with make_client() as client:
        result = get_fetcher(indicator.source)(client, indicator, start, end)
    path = bronze.write(bronze_path, indicator, result)
    log.info("%s: %d rows -> %s", indicator_id, len(result.records), path)
    return IngestionReport(indicator_id, len(result.records), str(path))


def ingest_fixture(indicator_id: str, bronze_path: Path) -> IngestionReport:
    """Write the fixture slice of one indicator to Bronze (no network)."""
    indicator = get_indicator(indicator_id)
    rows = json.loads(FIXTURES.read_text(encoding="utf-8")).get(indicator_id, [])
    result = FetchResult(
        records=[RawRecord(period_raw=p, value_raw=v) for p, v in rows],
        source_url="fixture",
    )
    path = bronze.write(bronze_path, indicator, result, ingested_at=FIXTURE_INGESTED_AT)
    log.info("%s: %d fixture rows -> %s", indicator_id, len(rows), path)
    return IngestionReport(indicator_id, len(rows), str(path))
