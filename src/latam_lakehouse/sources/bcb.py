"""Banco Central do Brasil — SGS time series API.

Docs: https://dadosabertos.bcb.gov.br/ (SGS). Daily series reject ranges longer than 10 years,
so requests are split into windows. A window with no observations answers HTTP 404
("Value(s) not found"), which is treated as an empty window, not an error.
"""

from __future__ import annotations

from datetime import date, timedelta

import httpx

from latam_lakehouse.catalog import Indicator
from latam_lakehouse.http import get
from latam_lakehouse.sources import FetchResult, RawRecord

BASE_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"
MAX_WINDOW_YEARS = 10


def _add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # Feb 29 -> Feb 28
        return d.replace(year=d.year + years, day=28)


def windows(start: date, end: date) -> list[tuple[date, date]]:
    """Split [start, end] into consecutive windows shorter than MAX_WINDOW_YEARS."""
    result: list[tuple[date, date]] = []
    cursor = start
    while cursor <= end:
        window_end = min(_add_years(cursor, MAX_WINDOW_YEARS) - timedelta(days=1), end)
        result.append((cursor, window_end))
        cursor = window_end + timedelta(days=1)
    return result


def fetch(client: httpx.Client, indicator: Indicator, start: date, end: date) -> FetchResult:
    url = BASE_URL.format(code=indicator.source_code)
    records: list[RawRecord] = []
    for w_start, w_end in windows(start, end):
        params = {
            "formato": "json",
            "dataInicial": w_start.strftime("%d/%m/%Y"),
            "dataFinal": w_end.strftime("%d/%m/%Y"),
        }
        try:
            payload = get(client, url, params=params).json()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                continue
            raise
        records.extend(
            RawRecord(period_raw=row["data"], value_raw=row.get("valor")) for row in payload
        )
    return FetchResult(records=records, source_url=url)
