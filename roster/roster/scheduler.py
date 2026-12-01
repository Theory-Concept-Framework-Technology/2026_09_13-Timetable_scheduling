"""Self-contained scheduler: run `python -m roster tick` every 5 minutes (cron / Task Scheduler / Airflow).

Each tick sends every alert that is DUE (its IST time has passed) and NOT YET SENT today, as long as it is
not stale (default: within 45 minutes of its time). That gives:
  * timezone independence: times come from targets.yaml (Asia/Kolkata), whatever the server clock says
  * retries: a failed send is not recorded, so the next tick tries again until it goes stale
  * catch-up after a reboot, but no meal reminders hours late
  * no duplicates: sent alerts are recorded in a small JSON state file
"""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import messages, notify
from .model import Roster

log = logging.getLogger("roster.tick")
DEFAULT_GRACE_MIN = 45
KEEP_DAYS = 10
LOCK_STALE_S = 600
MONTHLY = "monthly_grocery"


def state_path() -> Path:
    return Path(os.environ.get("ROSTER_STATE_FILE", Path.home() / ".diet-roster-state.json"))


def load_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError:
        log.error("state file %s is corrupt, starting empty", path)
        return {}


def save_state(path: Path, state: dict, today: date) -> None:
    cutoff = (today - timedelta(days=KEEP_DAYS)).isoformat()
    state = {d: v for d, v in state.items() if d >= cutoff}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")
    # On Windows, antivirus/indexers can briefly hold the file and os.replace raises PermissionError (~1 in 150
    # in a stress test). Losing the write right after a successful send would cause a duplicate, so retry.
    for attempt in range(8):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(0.05 * (attempt + 1))


class Lock:
    """Single-instance guard so two overlapping ticks never double-send."""

    def __init__(self, path: Path):
        self.path = path.with_suffix(".lock")
        self.fd = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if self.path.exists() and time.time() - self.path.stat().st_mtime > LOCK_STALE_S:
                self.path.unlink()  # crashed run
            self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            self.fd = None
        return self.fd is not None

    def __exit__(self, *exc):
        if self.fd is not None:
            os.close(self.fd)
            try:
                self.path.unlink()
            except FileNotFoundError:
                pass


@dataclass
class Due:
    key: str
    due_at: datetime


def schedule_for(r: Roster, today: date, tz: ZoneInfo) -> list[Due]:
    out = []
    for name, cfg in r.targets["alerts"].items():
        hh, mm = map(int, cfg["time"].split(":"))
        out.append(Due(name, datetime(today.year, today.month, today.day, hh, mm, tzinfo=tz)))
    m = r.targets.get("monthly_grocery")
    if m and today.day == int(m["day"]):
        hh, mm = map(int, m["time"].split(":"))
        out.append(Due(MONTHLY, datetime(today.year, today.month, today.day, hh, mm, tzinfo=tz)))
    return sorted(out, key=lambda d: d.due_at)


def pending(r: Roster, now: datetime, state: dict, grace_min: int = DEFAULT_GRACE_MIN) -> list[Due]:
    done = state.get(now.date().isoformat(), {})
    return [d for d in schedule_for(r, now.date(), now.tzinfo)
            if d.key not in done and d.due_at <= now <= d.due_at + timedelta(minutes=grace_min)]


def _send(r: Roster, key: str, now: datetime, settings: dict, out_dir: Path) -> None:
    if key == MONTHLY:
        from . import workbook  # lazy: openpyxl is only needed once a month
        path = workbook.build(r, out_dir / f"diet_roster_{now:%Y-%m}.xlsx")
        msg = messages.Message("Monthly grocery list + diet roster",
                               "New month: open the 'Grocery (Month)' sheet and place the online order. "
                               "Start a fresh Sugar Log and share last month's with your doctor.", ["shopping_cart"])
        notify.dispatch(msg, settings, attach=path)
    else:
        notify.dispatch(messages.compose(r, now.date(), key), settings)


def tick(r: Roster, now: datetime | None = None, *, grace_min: int = DEFAULT_GRACE_MIN, dry_run: bool = False,
         sender=None, path: Path | None = None, out_dir: Path | None = None) -> dict[str, str]:
    """Send what is due. Returns {alert: 'sent' | 'dry-run' | 'error: ...'} (empty when nothing was due)."""
    tz = ZoneInfo(r.targets.get("timezone", "Asia/Kolkata"))
    now = (now or datetime.now(tz)).astimezone(tz)
    path = path or state_path()
    out_dir = out_dir or Path("output")
    settings = notify.settings_from_env()
    sender = sender or (lambda key: _send(r, key, now, settings, out_dir))
    results: dict[str, str] = {}
    with Lock(path) as got:
        if not got:
            log.warning("another tick is running, skipping")
            return {"_": "locked"}
        state = load_state(path)
        for d in pending(r, now, state, grace_min):
            if dry_run:
                results[d.key] = "dry-run"
                continue
            try:
                sender(d.key)
            except Exception as exc:  # noqa: BLE001 - leave unrecorded so the next tick retries
                log.error("%s failed: %s", d.key, exc)
                results[d.key] = f"error: {exc}"
                continue
            state.setdefault(now.date().isoformat(), {})[d.key] = datetime.now(tz).isoformat(timespec="seconds")
            save_state(path, state, now.date())  # record immediately, one alert at a time
            results[d.key] = "sent"
    return results


def status(r: Roster, now: datetime | None = None, path: Path | None = None,
           grace_min: int = DEFAULT_GRACE_MIN) -> list[tuple[str, str, str]]:
    """(time, alert, state) for today: sent HH:MM / due now / missed / upcoming."""
    tz = ZoneInfo(r.targets.get("timezone", "Asia/Kolkata"))
    now = (now or datetime.now(tz)).astimezone(tz)
    done = load_state(path or state_path()).get(now.date().isoformat(), {})
    rows = []
    for d in schedule_for(r, now.date(), tz):
        if d.key in done:
            st = "sent " + datetime.fromisoformat(done[d.key]).strftime("%H:%M")
        elif now < d.due_at:
            st = "upcoming"
        elif now <= d.due_at + timedelta(minutes=grace_min):
            st = "due now (will send on next tick)"
        else:
            st = "MISSED"
        rows.append((d.due_at.strftime("%H:%M"), d.key, st))
    return rows
