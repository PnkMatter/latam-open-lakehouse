"""Source connectors. Each returns raw records exactly as the API delivers them."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

import httpx

from latam_lakehouse.catalog import Indicator


@dataclass(frozen=True)
class RawRecord:
    period_raw: str
    value_raw: str | None


@dataclass(frozen=True)
class FetchResult:
    records: list[RawRecord]
    source_url: str


Fetcher = Callable[[httpx.Client, Indicator, date, date], FetchResult]


def get_fetcher(source: str) -> Fetcher:
    from latam_lakehouse.sources import bcb, fred, ibge

    return {"bcb": bcb.fetch, "ibge": ibge.fetch, "fred": fred.fetch}[source]
