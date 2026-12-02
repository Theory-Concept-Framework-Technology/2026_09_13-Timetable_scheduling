"""Shared helpers for the diet-roster DAGs (no DAG defined here)."""
from __future__ import annotations

import os

from airflow.sdk import Variable

from roster import notify


def settings() -> dict:
    """Channel settings: Airflow Variables win, then container env (.env). Call inside tasks only."""
    over = {k: Variable.get(k, default="") for k in notify.KEYS + ["ROSTER_START_DATE"]}
    if over.get("ROSTER_START_DATE"):
        os.environ["ROSTER_START_DATE"] = over["ROSTER_START_DATE"]
    return notify.settings_from_env(over)
