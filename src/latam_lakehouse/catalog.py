"""Indicator catalog.

The dbt seed `dbt/seeds/indicators.csv` is the single source of truth: ingestion reads it
to know what to fetch, and dbt loads it as `dim_indicator`. Adding an indicator is one row.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CATALOG = Path(__file__).resolve().parents[2] / "dbt" / "seeds" / "indicators.csv"

SUPPORTED_SOURCES = {"bcb", "ibge", "fred"}


@dataclass(frozen=True)
class Indicator:
    indicator_id: str
    source: str
    source_code: str
    country_code: str
    name: str
    unit: str
    frequency: str
    period_format: str


def load_catalog(path: Path = DEFAULT_CATALOG) -> list[Indicator]:
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    indicators = [
        Indicator(
            indicator_id=r["indicator_id"],
            source=r["source"],
            source_code=r["source_code"],
            country_code=r["country_code"],
            name=r["name"],
            unit=r["unit"],
            frequency=r["frequency"],
            period_format=r["period_format"],
        )
        for r in rows
    ]
    unknown = {i.source for i in indicators} - SUPPORTED_SOURCES
    if unknown:
        raise ValueError(f"Unsupported sources in catalog: {sorted(unknown)}")
    ids = [i.indicator_id for i in indicators]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate indicator_id in catalog")
    return indicators
