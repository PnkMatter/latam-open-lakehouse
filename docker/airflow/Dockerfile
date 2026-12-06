FROM apache/airflow:3.4.0-python3.12

ARG AIRFLOW_CONSTRAINTS=https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.12.txt

USER airflow

# dbt lives in its own virtualenv so its dependency pins never fight Airflow's constraints.
RUN python -m venv /home/airflow/dbt-venv \
    && /home/airflow/dbt-venv/bin/pip install --no-cache-dir \
       "dbt-core>=1.9,<1.10" "dbt-duckdb>=1.9,<1.10"

# Ingestion package installed into Airflow's environment, pinned to Airflow's constraints.
COPY --chown=airflow:root pyproject.toml README.md /opt/lakehouse/
COPY --chown=airflow:root src /opt/lakehouse/src
RUN pip install --no-cache-dir -e /opt/lakehouse --constraint "${AIRFLOW_CONSTRAINTS}"

ENV LAKEHOUSE_HOME=/opt/lakehouse \
    DBT_BIN=/home/airflow/dbt-venv/bin/dbt \
    BRONZE_PATH=/opt/lakehouse/data/bronze \
    DUCKDB_PATH=/opt/lakehouse/data/latam.duckdb \
    AIRFLOW__CORE__DAGS_FOLDER=/opt/lakehouse/dags \
    AIRFLOW__CORE__LOAD_EXAMPLES=false
