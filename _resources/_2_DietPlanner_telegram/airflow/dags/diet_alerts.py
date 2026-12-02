"""One DAG per alert slot from roster/data/targets.yaml (wake, breakfast, ..., night_check).

Each run composes the day's message for the run's date (Asia/Kolkata) and sends it with one mapped task
per channel, so a WhatsApp retry never re-sends the ntfy push (and vice versa).

Config (Airflow Variables, falling back to container env from .env):
  ROSTER_START_DATE, ROSTER_CHANNELS, NTFY_URL, NTFY_TOPIC, NTFY_TOKEN,
  WAHA_URL, WAHA_API_KEY, WAHA_SESSION, WAHA_CHAT_IDS
"""
from __future__ import annotations

from datetime import date, timedelta

import pendulum
from _common import settings as _settings
from airflow.sdk import DAG, get_current_context, task
from airflow.timetables.trigger import CronTriggerTimetable

from roster import messages, notify
from roster.model import load

ROSTER = load()
TZ = ROSTER.targets.get("timezone", "Asia/Kolkata")
DEFAULTS = {"owner": "diet-roster", "retries": 2, "retry_delay": timedelta(minutes=5)}


def _make(alert: str, cfg: dict) -> DAG:
    hh, mm = cfg["time"].split(":")
    with DAG(
        dag_id=f"diet_alert_{alert}",
        description=f"Daily diet roster alert '{alert}' at {cfg['time']} {TZ}",
        schedule=CronTriggerTimetable(f"{int(mm)} {int(hh)} * * *", timezone=TZ),
        start_date=pendulum.datetime(2026, 11, 1, tz=TZ),
        catchup=False,
        max_active_runs=1,
        default_args=DEFAULTS,
        tags=["diet-roster", "alerts"],
    ) as dag:

        @task
        def compose() -> dict:
            s = _settings()
            ctx = get_current_context()
            # Airflow 3 manual runs may have no logical_date; run_after is always set.
            when = ctx.get("logical_date") or ctx["dag_run"].run_after
            run_date = pendulum.instance(when).in_timezone(TZ).date()
            msg = messages.compose(load(), run_date, alert)
            channels = [c.strip() for c in s["ROSTER_CHANNELS"].split(",") if c.strip()]
            return {"title": msg.title, "body": msg.body, "tags": msg.tags, "priority": msg.priority,
                    "channels": channels, "date": run_date.isoformat()}

        @task
        def channels_of(payload: dict) -> list[str]:
            return payload["channels"]

        @task(retries=3, retry_delay=timedelta(minutes=3))
        def send(channel: str, payload: dict) -> str:
            s = _settings()
            s["ROSTER_CHANNELS"] = channel
            # Rebuild the full message (not just its text) so the Telegram channel can draw the picture card.
            # NOTE: reply-to-log (sugar readings) is handled by `python -m roster tick`, not by Airflow.
            msg = messages.compose(load(), date.fromisoformat(payload["date"]), alert)
            return notify.dispatch(msg, s)[channel]

        payload = compose()
        send.partial(payload=payload).expand(channel=channels_of(payload))
    return dag


for _alert, _cfg in ROSTER.targets["alerts"].items():
    globals()[f"diet_alert_{_alert}"] = _make(_alert, _cfg)
