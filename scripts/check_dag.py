"""Parse the DAGs folder and fail on import errors or an unexpected DAG shape.

Runs inside the Airflow image in CI:  python scripts/check_dag.py
"""

from __future__ import annotations

import os
import sys

from airflow.models import DagBag

EXPECTED_TASKS = {
    "list_indicators",
    "ingest",
    "validate_ingestion",
    "dbt_build",
    "dbt_source_freshness",
}


def main() -> int:
    # Examples are disabled via AIRFLOW__CORE__LOAD_EXAMPLES=false in the image.
    bag = DagBag(dag_folder=os.environ["AIRFLOW__CORE__DAGS_FOLDER"])
    if bag.import_errors:
        for path, error in bag.import_errors.items():
            print(f"IMPORT ERROR in {path}:\n{error}", file=sys.stderr)
        return 1

    dag = bag.dags.get("latam_lakehouse_daily")  # in-memory parse result; no metadata DB needed
    if dag is None:
        print("DAG latam_lakehouse_daily not found", file=sys.stderr)
        return 1

    task_ids = set(dag.task_ids)
    if task_ids != EXPECTED_TASKS:
        print(f"Unexpected tasks: {sorted(task_ids)}", file=sys.stderr)
        return 1

    ingest = dag.get_task("ingest")
    assert ingest.retries == 3, "ingest must retry 3 times"
    assert dag.catchup is False and dag.max_active_runs == 1
    print(f"OK: {dag.dag_id} with tasks {sorted(task_ids)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
