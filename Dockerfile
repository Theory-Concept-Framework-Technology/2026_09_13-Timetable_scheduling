# Diet roster alert worker. Build from the repo root:  docker build -t diet-roster .
# One small process: every 5 min it runs `roster tick` (sends the alerts that are due, once) and
# every 15 min rebuilds the status page. Sends Telegram cards (Pillow) and reads replies. ~50-65 MB RAM.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=Asia/Kolkata \
    ROSTER_STATE_FILE=/data/state.json \
    SUGAR_LOG_FILE=/data/sugar_log.csv

WORKDIR /build
COPY roster/pyproject.toml ./roster/pyproject.toml
COPY roster/roster ./roster/roster
RUN pip install "./roster[cards]" && rm -rf /build

RUN useradd --create-home --uid 10001 app && mkdir -p /data && chown app:app /data
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod 755 /usr/local/bin/entrypoint.sh

USER app
WORKDIR /data
VOLUME /data

# Healthy = the loop touched this file within the last 15 minutes
HEALTHCHECK --interval=5m --timeout=10s --start-period=2m --retries=2 \
  CMD test -n "$(find /data/.heartbeat -mmin -15 2>/dev/null)" || exit 1

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
