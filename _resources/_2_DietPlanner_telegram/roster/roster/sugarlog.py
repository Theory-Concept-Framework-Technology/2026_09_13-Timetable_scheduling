"""Blood-sugar readings logged from Telegram replies: a small CSV next to the state file.

Columns: ts, date, check, mg_dl, status, logged_by, ref
`ref` is "tg:<update_id>" so a reading is never logged twice if a poll is retried.
"""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from .model import Roster

CHECKS = ("fasting", "post_lunch", "post_dinner")
CHECK_LABEL = {"fasting": "Fasting", "post_lunch": "2 h after lunch", "post_dinner": "2 h after dinner"}
FIELDS = ["ts", "date", "check", "mg_dl", "status", "logged_by", "ref"]
MIN_PLAUSIBLE, MAX_PLAUSIBLE = 20, 600       # outside this it is almost certainly a typo


@dataclass
class Reading:
    ts: datetime
    check: str
    mg_dl: int
    status: str
    logged_by: str = ""
    ref: str = ""

    @property
    def day(self) -> date:
        return self.ts.date()


def log_path() -> Path:
    env = os.environ.get("SUGAR_LOG_FILE")
    if env:
        return Path(env)
    from .scheduler import state_path  # same folder as the sent-alert state
    return state_path().with_name("sugar_log.csv")


def classify(r: Roster, check: str, value: int) -> str:
    """low | below_target | in_range | high | very_high  (ranges come from targets.yaml `sugar:`)."""
    s = r.targets["sugar"]
    if value < s["hypo_below"]:
        return "low"
    if value > s["no_exercise_above"]:
        return "very_high"
    if check == "fasting":
        lo, hi = s["fasting"]
        return "below_target" if value < lo else "in_range" if value <= hi else "high"
    return "in_range" if value <= s["post_meal_max"] else "high"


def default_check(now: datetime) -> str:
    """Guess the check type from the time of day (used by /sugar without a type)."""
    h = now.hour
    return "fasting" if h < 10 else "post_lunch" if h < 17 else "post_dinner"


def plausible(value: int) -> bool:
    return MIN_PLAUSIBLE <= value <= MAX_PLAUSIBLE


def read(path: Path | None = None) -> list[Reading]:
    path = path or log_path()
    if not path.exists():
        return []
    out = []
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                out.append(Reading(datetime.fromisoformat(row["ts"]), row["check"], int(row["mg_dl"]), row["status"],
                                   row.get("logged_by", ""), row.get("ref", "")))
            except (KeyError, ValueError):
                continue  # skip a damaged line rather than lose the whole log
    return out


def append(reading: Reading, path: Path | None = None) -> bool:
    """Add a reading. Returns False (and writes nothing) if its `ref` is already in the log."""
    path = path or log_path()
    if reading.ref and any(x.ref == reading.ref for x in read(path)):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, FIELDS)
        if new:
            w.writeheader()
        w.writerow({"ts": reading.ts.isoformat(timespec="seconds"), "date": reading.day.isoformat(),
                    "check": reading.check, "mg_dl": reading.mg_dl, "status": reading.status,
                    "logged_by": reading.logged_by, "ref": reading.ref})
    return True


def last_days(readings: list[Reading], today: date, days: int = 7) -> list[Reading]:
    first = date.fromordinal(today.toordinal() - days + 1)
    return sorted((x for x in readings if first <= x.day <= today), key=lambda x: x.ts)


def daily_table(readings: list[Reading], today: date, days: int = 7) -> list[tuple[date, dict[str, Reading]]]:
    """[(date, {check: latest reading that day})] oldest first, one row per day (empty dict if nothing logged)."""
    rows = []
    for i in range(days - 1, -1, -1):
        d = date.fromordinal(today.toordinal() - i)
        per: dict[str, Reading] = {}
        for x in readings:
            if x.day == d and (x.check not in per or x.ts > per[x.check].ts):
                per[x.check] = x
        rows.append((d, per))
    return rows
