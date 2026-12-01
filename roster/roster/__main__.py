"""CLI.
  python -m roster validate
  python -m roster build-xlsx [--out output/diet_roster.xlsx] [--days 30]
  python -m roster send --alert breakfast [--date 2026-12-01] [--dry-run]
  python -m roster send-grocery [--dry-run]          # monthly list as an ntfy attachment
  python -m roster report [--out output/results.html]
  python -m roster tick [--grace-min 45] [--dry-run]   # run every 5 min: sends what is due and not yet sent
  python -m roster status                            # today's alerts: sent / upcoming / MISSED + channel config
  python -m roster test-notify                       # one 'connected' message to the configured channels
  python -m roster schedule                          # print alert times (for cron / Task Scheduler)
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import messages, notify, scheduler
from .model import load
from .nutrition import validate

DEFAULT_OUT = Path("output") / "diet_roster.xlsx"


def _load_env(path: Path) -> None:
    """Minimal .env reader (KEY=VALUE lines); real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _today(r) -> date:
    return datetime.now(ZoneInfo(r.targets.get("timezone", "Asia/Kolkata"))).date()


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252; messages contain emoji
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="roster")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate")
    b = sub.add_parser("build-xlsx")
    b.add_argument("--out", type=Path, default=DEFAULT_OUT)
    b.add_argument("--days", type=int, default=30)
    s = sub.add_parser("send")
    s.add_argument("--alert", required=True)
    s.add_argument("--date", type=date.fromisoformat)
    s.add_argument("--dry-run", action="store_true")
    g = sub.add_parser("send-grocery")
    g.add_argument("--out", type=Path, default=DEFAULT_OUT)
    g.add_argument("--dry-run", action="store_true")
    rp = sub.add_parser("report")
    rp.add_argument("--out", type=Path, default=Path("output") / "results.html")
    rp.add_argument("--quiet", action="store_true", help="no output on success (for cron)")
    t = sub.add_parser("tick")
    t.add_argument("--grace-min", type=int, default=scheduler.DEFAULT_GRACE_MIN)
    t.add_argument("--dry-run", action="store_true")
    t.add_argument("--now", type=datetime.fromisoformat, help="pretend it is this time (ISO, with offset), for testing")
    sub.add_parser("status")
    sub.add_parser("test-notify")
    sub.add_parser("schedule")
    p.add_argument("--env-file", type=Path, default=Path(".env"), help="KEY=VALUE settings file (default .env)")
    a = p.parse_args(argv)
    _load_env(a.env_file)

    r = load()
    if a.cmd == "validate":
        errs = validate(r)
        print("\n".join(errs) or f"OK: {len(r.days)} days within targets, {len(r.foods)} dishes")
        return 1 if errs else 0
    if a.cmd == "build-xlsx":
        errs = validate(r)
        if errs:
            print("Refusing to build, plan is invalid:\n" + "\n".join(errs), file=sys.stderr)
            return 1
        from . import workbook
        try:
            print("wrote", workbook.build(r, a.out, a.days))
        except PermissionError:
            print(f"Cannot write {a.out}: the file is open in Excel (or another program). "
                  "Close it and run again.", file=sys.stderr)
            return 3
        return 0
    if a.cmd == "report":
        from . import report
        out = report.build_report(r, a.out)
        if not a.quiet:
            print("wrote", out)
        return 0
    if a.cmd == "tick":
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        logging.getLogger("httpx").setLevel(logging.WARNING)  # its INFO lines print full URLs (may contain the topic)
        res = scheduler.tick(r, a.now, grace_min=a.grace_min, dry_run=a.dry_run)
        for k, v in res.items():
            print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {k}: {v}")  # silent when nothing was due
        return 1 if any(v.startswith("error") for v in res.values()) else 0
    if a.cmd == "status":
        s = notify.settings_from_env()
        print(f"channels: {s['ROSTER_CHANNELS']}   ntfy: {s['NTFY_URL']}/{s['NTFY_TOPIC'] or '(NOT SET)'}   "
              f"start date: {r.start_date()}   today = plan day {r.day_index(_today(r))}/{r.cycle}")
        for when, name, st in scheduler.status(r):
            print(f"  {when}  {name:<18} {st}")
        return 0
    if a.cmd == "test-notify":
        msg = messages.Message("Diet roster connected ✔",
                               "If you can read this, alerts will arrive here every day: sugar checks, meals, "
                               f"workout and tomorrow's preview. Day 1 = {r.start_date():%d %b %Y}.", ["white_check_mark"])
        print(notify.dispatch(msg))
        return 0
    if a.cmd == "schedule":
        for name, cfg in r.targets["alerts"].items():
            print(f"{cfg['time']}  {name}")
        return 0
    if a.cmd == "send":
        if a.alert not in r.targets["alerts"]:
            print(f"unknown alert '{a.alert}'. Choose from: {', '.join(r.targets['alerts'])}", file=sys.stderr)
            return 2
        msg = messages.compose(r, a.date or _today(r), a.alert)
        if a.dry_run:
            print(f"--- {msg.title} (tags={msg.tags}, priority={msg.priority})\n{msg.body}")
            return 0
        print(notify.dispatch(msg))
        return 0
    if a.cmd == "send-grocery":
        from . import workbook
        path = workbook.build(r, a.out)
        msg = messages.Message(title="Monthly grocery list + roster",
                               body="Open the 'Grocery (Month)' sheet to order. The sugar log is in the same file.",
                               tags=["shopping_cart"])
        if a.dry_run:
            print(f"would send {path} with: {msg.title}")
            return 0
        print(notify.dispatch(msg, attach=path))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
