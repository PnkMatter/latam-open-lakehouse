# LATAM Open Lakehouse

[![CI](https://github.com/PnkMatter/latam-open-lakehouse/actions/workflows/ci.yml/badge.svg)](https://github.com/PnkMatter/latam-open-lakehouse/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![dbt](https://img.shields.io/badge/dbt-1.9-orange)
![License](https://img.shields.io/badge/license-MIT-green)

End-to-end lakehouse for Latin American economic data. It ingests public series from
**Banco Central do Brasil**, **IBGE** and **FRED**, keeps them raw in a **Bronze** layer, and
models them with **dbt** into tested **Silver** and **Gold** layers, orchestrated daily by
**Airflow 3**. The same models run on **DuckDB** (local and CI) and **Databricks** (production).

> Status: ingestion, dbt models, Airflow orchestration and CI are done. The Databricks
> production run and a public dashboard are next (see the [roadmap](#roadmap)).

## Why

Macroeconomic data for Latin America is spread across APIs with different date formats,
frequencies, units and missing-value markers. This project turns them into one analytics
layer with explicit data contracts, so a question like *"how did Brazil's real interest rate
compare with the US over the last 10 years?"* is one query.

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        BCB[BCB SGS API]
        IBGE[IBGE SIDRA API]
        FRED[FRED CSV]
    end
    subgraph Bronze["Bronze — raw, append per day"]
        B[(Parquet<br/>source / indicator_id / ingest_date)]
    end
    subgraph Silver["Silver — dbt"]
        S1[stg_bcb / stg_ibge / stg_fred<br/>parse dates, cast, nulls]
        S2[int_observations__deduplicated<br/>latest ingestion wins]
    end
    subgraph Gold["Gold — dbt star schema"]
        F1[fct_indicator_observation]
        F2[fct_indicator_monthly]
        D[dim_indicator · dim_country · dim_date]
    end
    BCB & IBGE & FRED -->|Python ingestion<br/>retries · 10y windows| B
    B --> S1 --> S2 --> F1 --> F2
    D --- F1
    CAT[indicators.csv<br/>single catalog] -.drives.-> BCB & IBGE & FRED
    CAT -.seed.-> D
```

| Layer | Where | Contents |
|---|---|---|
| Bronze | `data/bronze/<source>/indicator_id=…/ingest_date=…/data.parquet` | Values exactly as delivered (strings) plus lineage (`source_url`, `ingested_at`) |
| Silver | schema `silver` | Typed, parsed, deduplicated observations |
| Gold | schema `gold` | Star schema: `fct_indicator_observation`, `fct_indicator_monthly`, `dim_indicator`, `dim_country`, `dim_date` |

## Indicators

| id | Source | Description | Frequency |
|---|---|---|---|
| `br_selic_target` | BCB 432 | Selic target rate (% p.a.) | daily |
| `br_ipca_monthly` | BCB 433 | IPCA inflation (% m/m) | monthly |
| `br_usd_brl` | BCB 1 | USD/BRL exchange rate | daily |
| `br_unemployment` | IBGE 6381 | Unemployment rate (PNAD) | monthly |
| `br_gdp_qoq` | IBGE 5932 | GDP growth (% q/q) | quarterly |
| `us_fed_funds` | FRED FEDFUNDS | Effective federal funds rate | monthly |
| `us_cpi` | FRED CPIAUCSL | US CPI (index) | monthly |
| `us_treasury_10y` | FRED DGS10 | 10-year Treasury yield | daily |
| `glb_brent` | FRED DCOILBRENTEU | Brent crude (USD/bbl) | daily |

Adding an indicator is **one row** in [`dbt/seeds/indicators.csv`](dbt/seeds/indicators.csv),
which drives both ingestion and `dim_indicator` ([ADR 0003](docs/adr/0003-catalog-as-single-source-of-truth.md)).

## Data quality

`dbt build` runs **42 tests**, and a failure stops downstream models and fails CI:
- `not_null` / `unique` / `unique_combination_of_columns` on every grain
- `relationships` from facts to every dimension
- `accepted_values` and `accepted_range`
- **Plausibility bounds per indicator** (from the catalog): catches unit changes and parsing bugs
- **Staleness** check per frequency (warning)

Plus 17 Python unit tests for the connectors: 10-year window splitting, leap days, empty
windows, missing-value markers, retries on 5xx, and idempotent Bronze writes.

## Quickstart

```bash
git clone https://github.com/PnkMatter/latam-open-lakehouse.git
cd latam-open-lakehouse
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev,dbt]"

# 1. Ingest real data (or `latam-lakehouse sample` for offline fixtures)
latam-lakehouse ingest --start 2015-01-01

# 2. Build Silver + Gold and run all tests on DuckDB
cd dbt
export DBT_PROFILES_DIR=.          # Windows PowerShell: $env:DBT_PROFILES_DIR="."
dbt deps && dbt build

# 3. Explore
dbt docs generate && dbt docs serve
```

Example query (DuckDB):

```sql
select month_start, indicator_id, end_of_period_value
from gold.fct_indicator_monthly
where indicator_id in ('br_selic_target', 'us_fed_funds')
order by month_start desc;
```

### Running on Databricks

```bash
export DBT_TARGET=databricks
export DATABRICKS_HOST=... DATABRICKS_HTTP_PATH=... DATABRICKS_TOKEN=... DATABRICKS_CATALOG=latam
dbt build
```

## Orchestration (Airflow 3)

```mermaid
flowchart LR
    L[list_indicators] --> I["ingest ×9<br/>(dynamic mapping, retries)"]
    I --> V[validate_ingestion<br/>completeness gate]
    V --> B[dbt_build<br/>models + 42 tests]
    B --> F[dbt_source_freshness]
```

DAG [`latam_lakehouse_daily`](dags/latam_lakehouse_daily.py) runs daily at 09:00 UTC:
- **One mapped task per indicator.** Failures are isolated and retried independently
  (exponential backoff), and a new catalog row becomes a new task with no code change.
- **400-day lookback** on every run to capture source revisions; `full_refresh=true` backfills from 2015.
- **Completeness gate** before dbt; `dbt build --fail-fast` stops on the first broken test.
- dbt runs from its **own virtualenv** (no dependency conflicts with Airflow).
- Optional **Slack/Teams alert** on failure via `ALERT_WEBHOOK_URL`.
- `mode=fixtures` runs the same DAG offline. **CI builds the Docker image and executes the
  whole DAG on every push.**

Run it locally (requires Docker):

```bash
docker compose up --build      # UI at http://localhost:8080 (password in the container logs)
# Trigger "latam_lakehouse_daily" with {"full_refresh": true} the first time.
```

## Design decisions

- [ADR 0001](docs/adr/0001-dual-target-duckdb-databricks.md): same dbt models on DuckDB (dev/CI) and Databricks (prod)
- [ADR 0002](docs/adr/0002-raw-bronze-and-idempotent-partitions.md): raw Bronze in idempotent daily partitions
- [ADR 0003](docs/adr/0003-catalog-as-single-source-of-truth.md): one catalog drives ingestion, dimensions and data contracts
- [ADR 0004](docs/adr/0004-airflow-orchestration.md): Airflow with dynamic task mapping, lookback ingestion, dbt in its own virtualenv

## Project structure

```
├── dags/                    # Airflow 3 DAG
├── docker/airflow/          # Airflow image (dbt in a separate venv)
├── src/latam_lakehouse/     # ingestion: catalog, HTTP client, connectors, Bronze writer, CLI
├── tests/                   # unit tests + fixture slice of real data
├── dbt/
│   ├── seeds/               # indicators.csv (catalog), countries.csv
│   ├── models/staging/      # Silver: per-source parsing
│   ├── models/intermediate/ # Silver: union + dedup
│   ├── models/marts/        # Gold: star schema
│   └── tests/               # singular data-quality tests
├── scripts/make_fixtures.py # refresh CI fixtures from a real Bronze snapshot
├── docs/adr/                # architecture decision records
└── .github/workflows/ci.yml # lint + unit tests + offline dbt build
```

## Roadmap

- [x] Ingestion for BCB, IBGE and FRED with retries, windowing and idempotent Bronze
- [x] dbt Silver/Gold star schema with 42 tests
- [x] CI: lint, unit tests, offline `dbt build`, dbt docs artifact
- [x] Airflow 3 DAG (dynamic task mapping, retries, completeness gate, alerts) tested end-to-end in CI
- [ ] Production run on Databricks (Unity Catalog, Auto Loader for Bronze)
- [ ] Incremental models
- [ ] Public dashboard
- [ ] dbt docs on GitHub Pages

## License

MIT — data belongs to its respective publishers (BCB, IBGE, Federal Reserve Bank of St. Louis).

Built by [Gabriel Resende](https://pnkmatter.github.io/Gabriel-Resende-Portfolio/) with AI-assisted development.
