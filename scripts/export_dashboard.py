"""Export Gold tables to the static dashboard's data file.

    python scripts/export_dashboard.py --duckdb dbt/latam.duckdb --out site/data/dashboard.json

Also reads dbt's `run_results.json` (if present) to publish pipeline-health numbers.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]

# (column in mart_macro_monthly, label, unit, country, decimals, delta_kind)
KPIS = [
    ("br_selic", "Selic target", "% p.a.", "BR", 2, "pp"),
    ("br_ipca_12m", "IPCA inflation, 12m", "%", "BR", 2, "pp"),
    ("br_real_rate", "Real policy rate", "%", "BR", 2, "pp"),
    ("usd_brl", "USD / BRL", "BRL", "BR", 3, "pct"),
    ("br_unemployment", "Unemployment", "%", "BR", 1, "pp"),
    ("us_fed_funds", "Fed funds rate", "% p.a.", "US", 2, "pp"),
    ("us_cpi_yoy", "US CPI inflation, YoY", "%", "US", 2, "pp"),
    ("brent_usd", "Brent crude", "USD/bbl", "GL", 2, "pct"),
]

SERIES_COLUMNS = [
    "br_selic",
    "br_ipca_12m",
    "br_real_rate",
    "usd_brl",
    "br_unemployment",
    "br_gdp_qoq",
    "us_fed_funds",
    "us_cpi_yoy",
    "us_real_rate",
    "us_treasury_10y",
    "brent_usd",
    "real_rate_differential",
]


def _clean(value):
    if value is None:
        return None
    if isinstance(value, float):
        return None if math.isnan(value) else round(value, 4)
    if isinstance(value, date | datetime):
        return value.isoformat()
    return value


def _kpis(rows: list[dict]) -> list[dict]:
    """Latest non-null value per KPI, with the change versus 12 months earlier."""
    by_month = {r["month_start"]: r for r in rows}
    out = []
    for column, label, unit, country, decimals, delta_kind in KPIS:
        latest = next((r for r in reversed(rows) if r[column] is not None), None)
        if latest is None:
            continue
        m: date = latest["month_start"]
        prior = by_month.get(date(m.year - 1, m.month, 1), {}).get(column)
        delta = None
        if prior is not None:
            delta = (
                latest[column] - prior if delta_kind == "pp" else (latest[column] / prior - 1) * 100
            )
        out.append(
            {
                "id": column,
                "label": label,
                "unit": unit,
                "country": country,
                "decimals": decimals,
                "value": _clean(latest[column]),
                "as_of": m.isoformat(),
                "delta_12m": _clean(delta),
                "delta_kind": delta_kind,
            }
        )
    return out


def _pipeline_health(con: duckdb.DuckDBPyConnection, run_results: Path) -> dict:
    stats = con.sql(
        """
        select count(*) as rows, count(distinct indicator_id) as indicators,
               max(ingested_at) as last_ingested_at
        from gold.fct_indicator_observation
        """
    ).fetchall()[0]
    health = {
        "gold_rows": stats[0],
        "indicators": stats[1],
        "last_ingested_at": _clean(stats[2]),
        "tests_passed": None,
        "tests_total": None,
        "models_built": None,
    }
    if run_results.exists():
        results = json.loads(run_results.read_text(encoding="utf-8"))["results"]
        tests = [r for r in results if r["unique_id"].startswith("test.")]
        models = [r for r in results if r["unique_id"].startswith(("model.", "seed."))]
        health.update(
            tests_total=len(tests),
            tests_passed=sum(r["status"] == "pass" for r in tests),
            models_built=sum(r["status"] == "success" for r in models),
        )
    return health


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--duckdb", default=str(ROOT / "dbt" / "latam.duckdb"))
    parser.add_argument("--run-results", default=str(ROOT / "dbt" / "target" / "run_results.json"))
    parser.add_argument("--out", default=str(ROOT / "site" / "data" / "dashboard.json"))
    args = parser.parse_args()

    con = duckdb.connect(args.duckdb, read_only=True)
    cols = ", ".join(["month_start", *SERIES_COLUMNS])
    cursor = con.execute(f"select {cols} from gold.mart_macro_monthly order by month_start")
    names = [d[0] for d in cursor.description]
    rows = [dict(zip(names, r, strict=True)) for r in cursor.fetchall()]

    catalog = con.sql(
        """
        select i.indicator_id, i.indicator_name, i.source, i.unit, i.frequency, i.country_code,
               max(f.observation_date) as last_observation, count(f.value) as observations
        from gold.dim_indicator i
        left join gold.fct_indicator_observation f using (indicator_id)
        group by all
        order by i.country_code, i.indicator_id
        """
    )
    catalog_names = [d[0] for d in catalog.description]

    payload = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "pipeline": _pipeline_health(con, Path(args.run_results)),
        "kpis": _kpis(rows),
        "series": {
            "months": [r["month_start"].isoformat() for r in rows],
            **{c: [_clean(r[c]) for r in rows] for c in SERIES_COLUMNS},
        },
        "indicators": [
            {k: _clean(v) for k, v in zip(catalog_names, r, strict=True)}
            for r in catalog.fetchall()
        ],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {out} ({out.stat().st_size / 1024:.1f} KB, {len(rows)} months)")


if __name__ == "__main__":
    main()
