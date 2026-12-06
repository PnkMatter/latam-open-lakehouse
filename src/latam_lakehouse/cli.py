"""Command line entry point.

latam-lakehouse ingest --start 2015-01-01            # all indicators
latam-lakehouse ingest --source bcb --indicator br_selic_target
latam-lakehouse sample                               # offline fixtures (CI)
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime
from pathlib import Path

import typer

from latam_lakehouse import bronze
from latam_lakehouse.catalog import load_catalog
from latam_lakehouse.http import make_client
from latam_lakehouse.sources import FetchResult, RawRecord, get_fetcher

app = typer.Typer(add_completion=False, help="LATAM Open Lakehouse ingestion.")
log = logging.getLogger("latam_lakehouse")

DEFAULT_BRONZE = Path("data/bronze")
FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "sample_bronze.json"


@app.callback()
def _setup(verbose: bool = typer.Option(False, "--verbose", "-v")) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


@app.command()
def ingest(
    start: str = typer.Option("2015-01-01", help="First date to fetch (YYYY-MM-DD)."),
    end: str = typer.Option(None, help="Last date to fetch (YYYY-MM-DD). Defaults to today."),
    source: str = typer.Option("all", help="bcb, ibge, fred or all."),
    indicator: list[str] = typer.Option(None, help="Restrict to these indicator ids."),
    bronze_path: Path = typer.Option(DEFAULT_BRONZE, help="Bronze root folder."),
) -> None:
    """Fetch indicators from public APIs and write them to Bronze."""
    start_d = date.fromisoformat(start)
    end_d = date.fromisoformat(end) if end else date.today()
    selected = [
        i
        for i in load_catalog()
        if (source == "all" or i.source == source)
        and (not indicator or i.indicator_id in indicator)
    ]
    if not selected:
        raise typer.BadParameter("No indicators match the filters.")

    failures: list[str] = []
    with make_client() as client:
        for ind in selected:
            try:
                result = get_fetcher(ind.source)(client, ind, start_d, end_d)
                path = bronze.write(bronze_path, ind, result)
                log.info("%-18s %6d rows -> %s", ind.indicator_id, len(result.records), path)
            except Exception:  # keep going; report all failures at the end
                log.exception("Failed to ingest %s", ind.indicator_id)
                failures.append(ind.indicator_id)

    if failures:
        log.error("Failed indicators: %s", ", ".join(failures))
        raise typer.Exit(code=1)


@app.command()
def sample(bronze_path: Path = typer.Option(DEFAULT_BRONZE, help="Bronze root folder.")) -> None:
    """Write deterministic fixture data to Bronze (no network). Used by CI and local demos."""
    fixtures = json.loads(FIXTURES.read_text(encoding="utf-8"))
    catalog = {i.indicator_id: i for i in load_catalog()}
    ingested_at = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)
    for indicator_id, rows in fixtures.items():
        ind = catalog[indicator_id]
        result = FetchResult(
            records=[RawRecord(period_raw=p, value_raw=v) for p, v in rows],
            source_url="fixture",
        )
        path = bronze.write(bronze_path, ind, result, ingested_at=ingested_at)
        log.info("%-18s %6d rows -> %s", indicator_id, len(rows), path)


if __name__ == "__main__":
    app()
