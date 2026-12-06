"""IBGE — SIDRA API.

Docs: https://apisidra.ibge.gov.br/. The catalog's `source_code` holds the table/level/variable
path (e.g. `t/6381/n1/all/v/4099`). The first row of every response is a header row that maps
dimension codes (D1C, D2C, ...) to labels; the period dimension is located from it.
Period codes are kept raw (`YYYYMM` or `YYYYQQ`) and parsed in dbt staging.
"""

from __future__ import annotations

from datetime import date

import httpx

from latam_lakehouse.catalog import Indicator
from latam_lakehouse.http import get
from latam_lakehouse.sources import FetchResult, RawRecord

BASE_URL = "https://apisidra.ibge.gov.br/values/{path}/p/all"
PERIOD_LABEL_PREFIXES = ("Trimestre", "Mês", "Ano")


def period_column(header: dict[str, str]) -> str:
    for key, label in header.items():
        if key.startswith("D") and key.endswith("C") and label.startswith(PERIOD_LABEL_PREFIXES):
            return key
    raise ValueError(f"No period dimension found in SIDRA header: {header}")


def period_start(period_raw: str, period_format: str) -> date:
    year, sub = int(period_raw[:4]), int(period_raw[4:6])
    month = (sub - 1) * 3 + 1 if period_format == "yyyyqq" else sub
    return date(year, month, 1)


def fetch(client: httpx.Client, indicator: Indicator, start: date, end: date) -> FetchResult:
    url = BASE_URL.format(path=indicator.source_code)
    rows = get(client, url).json()
    if not rows:
        return FetchResult(records=[], source_url=url)
    header, data = rows[0], rows[1:]
    key = period_column(header)
    lower = date(start.year, start.month, 1)
    records = [
        RawRecord(period_raw=row[key], value_raw=row.get("V"))
        for row in data
        if lower <= period_start(row[key], indicator.period_format) <= end
    ]
    return FetchResult(records=records, source_url=url)
