"""Monthly: validate the plan, rebuild the Excel roster (grocery list, sugar log) and push it.
ntfy gets the .xlsx as an attachment; WhatsApp (WAHA core) gets a text reminder."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pendulum
from _common import settings
from airflow.sdk import DAG, task
from airflow.timetables.trigger import CronTriggerTimetable

from roster import messages, notify, workbook
from roster.model import load
from roster.nutrition import validate

TZ = load().targets.get("timezone", "Asia/Kolkata")
OUT = Path("/opt/airflow/output")

with DAG(
    dag_id="diet_monthly_grocery",
    description="1st of every month 09:00: rebuild roster workbook and send the grocery list",
    schedule=CronTriggerTimetable("0 9 1 * *", timezone=TZ),
    start_date=pendulum.datetime(2026, 11, 1, tz=TZ),
    catchup=False,
    default_args={"owner": "diet-roster", "retries": 2, "retry_delay": timedelta(minutes=10)},
    tags=["diet-roster", "grocery"],
):

    @task
    def check_plan() -> None:
        errs = validate(load())
        if errs:
            raise ValueError("Plan invalid, fix roster/data/*.yaml:\n" + "\n".join(errs))

    @task
    def build_workbook() -> str:
        stamp = pendulum.now(TZ).format("YYYY-MM")
        return str(workbook.build(load(), OUT / f"diet_roster_{stamp}.xlsx"))

    @task
    def send(path: str) -> dict:
        msg = messages.Message(
            title="Monthly grocery list + diet roster",
            body="New month: open the 'Grocery (Month)' sheet and place the online order. "
                 "Start a fresh Sugar Log and share last month's with your doctor.",
            tags=["shopping_cart"])
        return notify.dispatch(msg, settings(), attach=Path(path))

    check_plan() >> send(build_workbook())
