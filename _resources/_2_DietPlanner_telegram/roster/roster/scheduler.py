"""Self-contained scheduler: run `python -m roster tick` every 5 minutes (cron / Task Scheduler / Airflow).

Each tick sends every alert that is DUE (its IST time has passed) and NOT YET SENT today, as long as it is
not stale (default: within 45 minutes of its time). That gives:
  * timezone independence: times come from targets.yaml (Asia/Kolkata), whatever the server clock says
  * retries: a failed send is not recorded, so the next tick tries again until it goes stale
  * per-channel memory: with ntfy + Telegram, if one fails only that one is retried (never a duplicate on the other)
  * catch-up after a reboot, but no meal reminders hours late
  * no duplicates: sent alerts are recorded per channel in a small JSON state file
A tick also reads Telegram replies (sugar readings, /today, /week) when Telegram is configured, 06:00-23:00 IST.

State file shape: {"2026-12-02": {"lunch": {"ntfy": "<iso>", "telegram": "<iso>"}}, "_telegram": {offset, msgs}}.
An old-style entry (one timestamp string) means "all channels done" and still loads.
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
WEEKLY = "weekly_trend"
INBOX_HOURS = (6, 23)          # poll Telegram replies only while people are awake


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
    state = {d: v for d, v in state.items() if d >= cutoff}      # "_telegram" sorts after digits, so it is kept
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


# ---- per-channel bookkeeping ----------------------------------------------------------------------------
def channels_done(entry) -> set[str] | None:
    """Channels already served for an alert; None = old-style entry meaning every channel."""
    return None if isinstance(entry, str) else set(entry or {})


def is_done(entry, channels: list[str]) -> bool:
    if entry is None:
        return False
    done = channels_done(entry)
    return done is None or set(channels) <= done


def entry_time(entry) -> str:
    return entry if isinstance(entry, str) else min(entry.values())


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
    w = r.targets.get("weekly_trend")
    if w and today.weekday() == int(w["weekday"]):
        hh, mm = map(int, w["time"].split(":"))
        out.append(Due(WEEKLY, datetime(today.year, today.month, today.day, hh, mm, tzinfo=tz)))
    return sorted(out, key=lambda d: d.due_at)


def pending(r: Roster, now: datetime, state: dict, grace_min: int = DEFAULT_GRACE_MIN,
            channels: list[str] | None = None) -> list[Due]:
    done = state.get(now.date().isoformat(), {})
    chans = channels or ["ntfy"]
    return [d for d in schedule_for(r, now.date(), now.tzinfo)
            if not is_done(done.get(d.key), chans) and d.due_at <= now <= d.due_at + timedelta(minutes=grace_min)]


def _weekly_message(r: Roster, today: date) -> messages.Message | None:
    from . import sugarlog
    readings = sugarlog.read()
    recent = sugarlog.last_days(readings, today, 7)
    if not recent:
        return None                                   # nothing logged this week: stay quiet
    ok = sum(1 for x in recent if x.status == "in_range")
    fast = [x.mg_dl for x in recent if x.check == "fasting"]
    lines = [f"{len(recent)} readings in the last 7 days, {ok} in range ({ok / len(recent):.0%})."]
    if fast:
        lines.append(f"Average fasting: {sum(fast) / len(fast):.0f} mg/dL.")
    lines.append("Share the Sugar Log with your doctor at the next visit.")

    def draw() -> bytes:
        from . import cards
        return cards.trend_card(r, readings, today)

    return messages.Message("Weekly sugar summary", "\n".join(lines), ["chart_with_upwards_trend"], alert=WEEKLY,
                            card="trend", card_fn=draw)


def _send(r: Roster, key: str, now: datetime, settings: dict, out_dir: Path,
          channels: list[str]) -> tuple[dict[str, str], messages.Message | None]:
    """Send one alert to `channels`. Returns ({channel: 'ok' | 'error: ...'}, the message that was sent)."""
    attach = None
    if key == MONTHLY:
        from . import workbook  # lazy: openpyxl is only needed once a month
        attach = workbook.build(r, out_dir / f"diet_roster_{now:%Y-%m}.xlsx")

        def pages() -> list[bytes]:
            from . import cards
            return cards.grocery_pages(r)

        msg = messages.Message("Monthly grocery list + diet roster",
                               "New month: place the online order from the cards (full list in the Excel file). "
                               "Start a fresh Sugar Log and share last month's with your doctor.", ["shopping_cart"],
                               alert=MONTHLY, album_fn=pages)
    elif key == WEEKLY:
        msg = _weekly_message(r, now.date())
        if msg is None:
            return {c: "ok" for c in channels}, None
    else:
        msg = messages.compose(r, now.date(), key)
    try:
        return notify.dispatch(msg, settings, attach=attach, only=channels), msg
    except notify.DispatchError as exc:
        return exc.results, msg


def tick(r: Roster, now: datetime | None = None, *, grace_min: int = DEFAULT_GRACE_MIN, dry_run: bool = False,
         sender=None, path: Path | None = None, out_dir: Path | None = None) -> dict[str, str]:
    """Send what is due. Returns {alert: 'sent' | 'dry-run' | 'error: ...'} (empty when nothing was due).
    `sender(key)` (tests) replaces the real send and is all-or-nothing for every channel."""
    tz = ZoneInfo(r.targets.get("timezone", "Asia/Kolkata"))
    now = (now or datetime.now(tz)).astimezone(tz)
    path = path or state_path()
    out_dir = out_dir or Path("output")
    settings = notify.settings_from_env()
    channels = notify.enabled_channels(settings)
    day = now.date().isoformat()

    def run(key: str, need: list[str]):
        if sender is None:
            return _send(r, key, now, settings, out_dir, need)
        try:
            sender(key)
            return {c: "ok" for c in need}, None
        except Exception as exc:  # noqa: BLE001
            return {c: f"error: {exc}" for c in need}, None

    results: dict[str, str] = {}
    with Lock(path) as got:
        if not got:
            log.warning("another tick is running, skipping")
            return {"_": "locked"}
        state = load_state(path)
        for d in pending(r, now, state, grace_min, channels):
            if dry_run:
                results[d.key] = "dry-run"
                continue
            entry = state.get(day, {}).get(d.key)
            need = [c for c in channels if c not in (channels_done(entry) or set())]
            per_channel, msg = run(d.key, need)
            stamp = datetime.now(tz).isoformat(timespec="seconds")
            ok = {c: stamp for c, res in per_channel.items() if res == "ok"}
            errors = {c: res for c, res in per_channel.items() if res != "ok"}
            if ok:                                     # remember each success immediately, one alert at a time
                merged = dict(entry) if isinstance(entry, dict) else {}
                merged.update(ok)
                state.setdefault(day, {})[d.key] = merged
                if msg is not None and msg.check and msg.sent.get("telegram"):
                    from . import inbox
                    inbox.register_alert(state, msg.sent["telegram"], d.key, msg.check, day)
                save_state(path, state, now.date())
            if errors:
                text = "; ".join(f"{c}: {e.removeprefix('error: ')}" for c, e in errors.items())
                log.error("%s failed on %s", d.key, ", ".join(errors))
                results[d.key] = f"error: {text}"
            else:
                results[d.key] = "sent"
        if not dry_run and "telegram" in channels and INBOX_HOURS[0] <= now.hour < INBOX_HOURS[1]:
            _poll_inbox(r, settings, state, now, path, results)
    return results


def _poll_inbox(r: Roster, settings: dict, state: dict, now: datetime, path: Path, results: dict) -> None:
    from . import inbox, telegram
    if not telegram.configured(settings):
        return
    try:
        import httpx
        with httpx.Client(timeout=20) as client:
            n = inbox.poll(r, settings, state, now, client, path.with_name("sugar_log.csv")
                           if not os.environ.get("SUGAR_LOG_FILE") else None, path)
        save_state(path, state, now.date())           # persists the update offset and the reply map
        if n:
            results["inbox"] = f"{n} handled"
    except Exception as exc:  # noqa: BLE001 - replies must never break the alerts; message is scrubbed of the token
        log.error("telegram inbox failed: %s", telegram.redact(str(exc), settings.get("TELEGRAM_BOT_TOKEN", "")))
        results["inbox"] = "failed: " + telegram.redact(str(exc), settings.get("TELEGRAM_BOT_TOKEN", ""))[:120]


def status(r: Roster, now: datetime | None = None, path: Path | None = None,
           grace_min: int = DEFAULT_GRACE_MIN) -> list[tuple[str, str, str]]:
    """(time, alert, state) for today: sent HH:MM / partial / due now / missed / upcoming."""
    tz = ZoneInfo(r.targets.get("timezone", "Asia/Kolkata"))
    now = (now or datetime.now(tz)).astimezone(tz)
    channels = notify.enabled_channels(notify.settings_from_env())
    done = load_state(path or state_path()).get(now.date().isoformat(), {})
    rows = []
    for d in schedule_for(r, now.date(), tz):
        entry = done.get(d.key)
        if entry is not None and is_done(entry, channels):
            st = "sent " + datetime.fromisoformat(entry_time(entry)).strftime("%H:%M")
        elif entry is not None and channels_done(entry):
            st = "partial: " + ", ".join(sorted(channels_done(entry))) + " ok, retrying the rest"
        elif now < d.due_at:
            st = "upcoming"
        elif now <= d.due_at + timedelta(minutes=grace_min):
            st = "due now (will send on next tick)"
        else:
            st = "MISSED"
        rows.append((d.due_at.strftime("%H:%M"), d.key, st))
    return rows
