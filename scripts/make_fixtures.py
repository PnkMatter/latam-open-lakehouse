"""Build `tests/fixtures/sample_bronze.json` from a real Bronze snapshot.

Keeps a small, deterministic slice of real data so CI can run the whole dbt project offline.
Run after `latam-lakehouse ingest`:

    python scripts/make_fixtures.py --bronze-path data/bronze
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import date
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "sample_bronze.json"

# Monthly/quarterly series keep ~2 years; daily series keep ~4 months to stay small.
WINDOWS = {"daily": date(2026, 8, 1), "monthly": date(2024, 11, 1), "quarterly": date(2023, 1, 1)}


def parse(period_raw: str, period_format: str) -> date:
    if period_format == "dd/mm/yyyy":
        d, m, y = period_raw.split("/")
        return date(int(y), int(m), int(d))
    if period_format == "yyyy-mm-dd":
        return date.fromisoformat(period_raw)
    year, sub = int(period_raw[:4]), int(period_raw[4:6])
    return date(year, (sub - 1) * 3 + 1 if period_format == "yyyyqq" else sub, 1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bronze-path", default="data/bronze")
    parser.add_argument("--until", default="2026-11-30")
    args = parser.parse_args()
    until = date.fromisoformat(args.until)

    with (ROOT / "dbt" / "seeds" / "indicators.csv").open(newline="", encoding="utf-8") as f:
        catalog = {r["indicator_id"]: r for r in csv.DictReader(f)}
    rows = duckdb.sql(
        f"""
        select indicator_id, period_raw, value_raw
        from read_parquet('{args.bronze_path}/**/*.parquet', hive_partitioning = true)
        qualify ingest_date = max(ingest_date) over (partition by indicator_id)
        """
    ).fetchall()

    fixtures: dict[str, list[list[str | None]]] = {}
    for indicator_id, period_raw, value_raw in rows:
        meta = catalog[indicator_id]
        d = parse(period_raw, meta["period_format"])
        if WINDOWS[meta["frequency"]] <= d <= until:
            fixtures.setdefault(indicator_id, []).append([period_raw, value_raw])

    for values in fixtures.values():
        values.sort(key=lambda pv: pv[0])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(dict(sorted(fixtures.items())), indent=0), encoding="utf-8")
    print({k: len(v) for k, v in fixtures.items()})


if __name__ == "__main__":
    main()
