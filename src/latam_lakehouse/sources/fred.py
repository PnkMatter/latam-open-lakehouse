"""Federal Reserve Bank of St. Louis — FRED public CSV endpoint (no API key required).

Missing observations come as "." and are kept raw; dbt staging turns them into NULL.
"""

from __future__ import annotations

import csv
import io
from datetime import date

import httpx

from latam_lakehouse.catalog import Indicator
from latam_lakehouse.http import get
from latam_lakehouse.sources import FetchResult, RawRecord

BASE_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"


def fetch(client: httpx.Client, indicator: Indicator, start: date, end: date) -> FetchResult:
    params = {"id": indicator.source_code, "cosd": start.isoformat(), "coed": end.isoformat()}
    response = get(client, BASE_URL, params=params)
    reader = csv.reader(io.StringIO(response.text))
    header = next(reader, None)
    if header is None:
        return FetchResult(records=[], source_url=BASE_URL)
    records = [
        RawRecord(period_raw=row[0], value_raw=row[1] if len(row) > 1 else None)
        for row in reader
        if row and start.isoformat() <= row[0] <= end.isoformat()
    ]
    return FetchResult(records=records, source_url=f"{BASE_URL}?id={indicator.source_code}")
