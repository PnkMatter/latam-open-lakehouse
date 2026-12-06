"""
### LATAM Open Lakehouse — daily pipeline

1. **list_indicators**: read the catalog (`dbt/seeds/indicators.csv`).
2. **ingest**: one mapped task per indicator, fetching it and writing Bronze. Each is retried
   independently with exponential backoff, so one flaky API doesn't block the others.
3. **validate_ingestion**: completeness gate; fails if any indicator returned zero rows.
4. **dbt_build**: Silver + Gold models and all data tests (`--fail-fast`).
5. **dbt_source_freshness**: warns when Bronze is stale.

**Params**
- `mode`: `live` calls the public APIs; `fixtures` loads the offline test slice (CI and demos).
- `full_refresh`: `live` mode normally re-pulls a 400-day lookback window, enough to capture
  source revisions. Set this to `true` on the first run to backfill history since 2015.

**Environment**
- `LAKEHOUSE_HOME` (repo root), `BRONZE_PATH`, `DBT_BIN` (dbt runs in its own virtualenv),
  `DBT_TARGET` (`duckdb` or `databricks`), `ALERT_WEBHOOK_URL` (optional Slack/Teams webhook).
"""

from __future__ import annotations

import logging
import os
from datetime import date, timedelta
from pathlib import Path

import pendulum
from airflow.exceptions import AirflowFailException
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import Param, dag, get_current_context, task

log = logging.getLogger(__name__)

PROJECT_ROOT = Path(os.environ.get("LAKEHOUSE_HOME", Path(__file__).resolve().parents[1]))
BRONZE_PATH = Path(os.environ.get("BRONZE_PATH", PROJECT_ROOT / "data" / "bronze"))
DBT_DIR = PROJECT_ROOT / "dbt"
DBT_BIN = os.environ.get("DBT_BIN", "dbt")
HISTORY_START = date(2015, 1, 1)
LOOKBACK_DAYS = 400


def notify_failure(context: dict) -> None:
    """Post a short message to a webhook (Slack/Teams compatible) when a task fails."""
    url = os.environ.get("ALERT_WEBHOOK_URL")
    ti = context.get("task_instance")
    message = (
        f":red_circle: latam_lakehouse_daily failed at task `{getattr(ti, 'task_id', '?')}` "
        f"(try {getattr(ti, 'try_number', '?')}). Log: {getattr(ti, 'log_url', '-')}"
    )
    log.error(message)
    if not url:
        return
    import httpx

    try:
        httpx.post(url, json={"text": message}, timeout=10)
    except httpx.HTTPError:
        log.exception("Could not deliver failure alert")


DEFAULT_ARGS = {
    "owner": "data-engineering",
    "retries": 3,
    "retry_delay": timedelta(minutes=2),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=30),
    "execution_timeout": timedelta(minutes=20),
    "on_failure_callback": notify_failure,
}

DBT_ENV = {
    "DBT_PROFILES_DIR": str(DBT_DIR),
    "BRONZE_PATH": str(BRONZE_PATH),
    "DBT_TARGET": os.environ.get("DBT_TARGET", "duckdb"),
    "DUCKDB_PATH": os.environ.get("DUCKDB_PATH", str(PROJECT_ROOT / "data" / "latam.duckdb")),
}


@dag(
    dag_id="latam_lakehouse_daily",
    description="Ingest LATAM economic indicators to Bronze, then build Silver/Gold with dbt.",
    schedule="0 9 * * *",  # 06:00 in Brasília, after BCB/FRED overnight publication
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    dagrun_timeout=timedelta(hours=1),
    default_args=DEFAULT_ARGS,
    tags=["lakehouse", "dbt", "latam"],
    params={
        "mode": Param("live", enum=["live", "fixtures"], description="Data source mode."),
        "full_refresh": Param(False, type="boolean", description="Backfill since 2015."),
    },
    doc_md=__doc__,
)
def latam_lakehouse_daily():
    @task
    def list_indicators() -> list[str]:
        from latam_lakehouse.pipeline import list_indicator_ids

        return list_indicator_ids()

    @task(max_active_tis_per_dagrun=4)
    def ingest(indicator_id: str) -> dict:
        from latam_lakehouse import pipeline

        params = get_current_context()["params"]
        if params["mode"] == "fixtures":
            return pipeline.ingest_fixture(indicator_id, BRONZE_PATH).to_dict()

        end = pendulum.now("UTC").date()
        start = HISTORY_START if params["full_refresh"] else end - timedelta(days=LOOKBACK_DAYS)
        return pipeline.ingest_indicator(indicator_id, start, end, BRONZE_PATH).to_dict()

    @task(retries=0)
    def validate_ingestion(reports: list[dict]) -> dict:
        reports = list(reports)
        empty = [r["indicator_id"] for r in reports if r["rows"] == 0]
        if empty:
            raise AirflowFailException(f"Indicators returned no rows: {', '.join(empty)}")
        summary = {"indicators": len(reports), "rows": sum(r["rows"] for r in reports)}
        log.info("Ingestion summary: %s", summary)
        return summary

    dbt_build = BashOperator(
        task_id="dbt_build",
        bash_command=f"cd {DBT_DIR} && {DBT_BIN} deps --quiet && {DBT_BIN} build --fail-fast",
        env=DBT_ENV,
        append_env=True,
        retries=1,
    )

    dbt_source_freshness = BashOperator(
        task_id="dbt_source_freshness",
        bash_command=f"cd {DBT_DIR} && {DBT_BIN} source freshness",
        env=DBT_ENV,
        append_env=True,
        retries=0,
    )

    reports = ingest.expand(indicator_id=list_indicators())
    validate_ingestion(reports) >> dbt_build >> dbt_source_freshness


latam_lakehouse_daily()
