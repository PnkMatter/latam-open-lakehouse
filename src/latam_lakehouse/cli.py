"""Command line entry point.

latam-lakehouse ingest --start 2015-01-01            # all indicators
latam-lakehouse ingest --source bcb --indicator br_selic_target
latam-lakehouse sample                               # offline fixtures (CI)
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

import typer

from latam_lakehouse import pipeline

app = typer.Typer(add_completion=False, help="LATAM Open Lakehouse ingestion.")
log = logging.getLogger("latam_lakehouse")

DEFAULT_BRONZE = Path("data/bronze")


@app.callback()
def _setup(verbose: bool = typer.Option(False, "--verbose", "-v")) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _select(source: str, indicator: list[str] | None) -> list[str]:
    ids = [i for i in pipeline.list_indicator_ids(source) if not indicator or i in indicator]
    if not ids:
        raise typer.BadParameter("No indicators match the filters.")
    return ids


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

    failures: list[str] = []
    for indicator_id in _select(source, indicator):
        try:
            pipeline.ingest_indicator(indicator_id, start_d, end_d, bronze_path)
        except Exception:  # keep going; report all failures at the end
            log.exception("Failed to ingest %s", indicator_id)
            failures.append(indicator_id)

    if failures:
        log.error("Failed indicators: %s", ", ".join(failures))
        raise typer.Exit(code=1)


@app.command()
def sample(bronze_path: Path = typer.Option(DEFAULT_BRONZE, help="Bronze root folder.")) -> None:
    """Write deterministic fixture data to Bronze (no network). Used by CI and local demos."""
    for indicator_id in pipeline.list_indicator_ids():
        pipeline.ingest_fixture(indicator_id, bronze_path)


if __name__ == "__main__":
    app()
