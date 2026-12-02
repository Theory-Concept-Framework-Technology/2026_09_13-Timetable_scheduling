# Build from the repo root:  docker compose -f airflow/docker-compose.yml build
FROM apache/airflow:3.4.0-python3.12
COPY --chown=airflow:root roster /tmp/roster
RUN pip install --no-cache-dir "/tmp/roster[cards]"
