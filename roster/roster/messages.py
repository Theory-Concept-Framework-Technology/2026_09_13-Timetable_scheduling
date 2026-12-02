"""Compose alert text for a given date and alert slot."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from .model import BACKUP_KINDS, SLOT_LABELS, Roster

SUGAR_LABEL = {"fasting": "FASTING sugar check (before water/tea)",
               "post_lunch": "2-hour POST-LUNCH sugar check",
               "post_dinner": "2-hour POST-DINNER sugar check"}


@dataclass
class Message:
    title: str
    body: str
    tags: list[str] = field(default_factory=list)
    priority: int = 3              # ntfy: 1 min .. 5 max (>= 4 = sugar checks: always notify on Telegram)
    alert: str = ""                # alert name from targets.yaml, e.g. "lunch"
    check: str | None = None       # fasting | post_lunch | post_dinner when the alert asks for a sugar reading
    card: str | None = None        # which Telegram card to draw: day | meal | sugar | workout | night
    card_fn: Callable[[], bytes] | None = field(default=None, repr=False, compare=False)  # draws the PNG on demand
    album_fn: Callable[[], list[bytes]] | None = field(default=None, repr=False, compare=False)  # several cards at once
    sent: dict = field(default_factory=dict, repr=False, compare=False)  # filled by channels, e.g. {"telegram": 123}


def _backups(day, slot: str) -> list[str]:
    b = day.backups.get(slot, {})
    return [f"  {BACKUP_KINDS[k].split(' ', 1)[0]}: {f.name}" + (f" (ask: {f.ask})" if f.ask else "")
            for k, f in b.items()]


def _sugar_lines(r: Roster, which: str) -> list[str]:
    s = r.targets["sugar"]
    target = (f"target {s['fasting'][0]}-{s['fasting'][1]} mg/dL" if which == "fasting"
              else f"target below {s['post_meal_max']} mg/dL")
    return [f"🩸 {SUGAR_LABEL[which]}: {target}. Log it in the Sugar Log sheet.",
            f"If below {s['hypo_below']}: take 15 g fast sugar, re-check in 15 min."]


def compose(r: Roster, on: date, alert: str) -> Message:
    cfg = r.targets["alerts"][alert]
    day = r.day_for(on)
    head = f"Day {day.day}/{r.cycle} · {day.type_info['label']}"
    lines: list[str] = []
    tags = ["green_salad"]
    priority = 3

    if alert == "wake":
        lines += [f"🌅 Good morning! {day.motivation}", ""]
    if cfg.get("sugar_check"):
        lines += _sugar_lines(r, cfg["sugar_check"]) + [""]
        tags, priority = ["drop_of_blood"], 4
    meal = cfg.get("meal")
    if meal:
        f = day.meals[meal]
        lines.append(f"🍽 {SLOT_LABELS[meal]}: {f.short()}")
        if f.note:
            lines.append(f"  Tip: {f.note}")
        if meal in day.backups:
            lines += ["Backups (same carbs or fewer):"] + _backups(day, meal)
    if alert == "wake":
        lines += ["", f"🏃 Today's workout: {day.type_info['workout']} (~{day.type_info['burn_kcal']} kcal)",
                  "✅ Do: " + "; ".join(day.do), "🚫 Avoid: " + "; ".join(day.avoid),
                  "", "⚠ " + r.targets["safety"][0]]
    if meal in ("lunch", "dinner"):
        lines.append("🚶 " + r.plan["daily_must"])
    if cfg.get("workout"):
        s = r.targets["sugar"]
        lines += ["", f"🏃 Workout time: {day.type_info['workout']}. Burn target ~{day.type_info['burn_kcal']} kcal.",
                  f"Why: {day.type_info['logic']}",
                  f"Check sugar first: skip if below {s['no_exercise_below']} or above {s['no_exercise_above']} mg/dL."]
        tags = ["running"]
    if cfg.get("preview_tomorrow"):
        t = r.day_for(on + timedelta(days=1))
        lines += ["", f"🔜 Tomorrow (Day {t.day}, {t.type_info['label']}):",
                  f"  Breakfast: {t.meals['breakfast'].name}", f"  Lunch: {t.meals['lunch'].name}",
                  f"  Dinner: {t.meals['dinner'].name}"]
        notes = [f.note for f in t.meals.values() if f.note and ("Soak" in f.note or "Sprout" in f.note or "soak" in f.note)]
        if notes:
            lines.append("  Prep tonight: " + "; ".join(dict.fromkeys(notes)))
    card = ("day" if alert == "wake" else "night" if cfg.get("preview_tomorrow") else "workout" if cfg.get("workout")
            else "sugar" if cfg.get("sugar_check") and not meal else "meal")

    def draw() -> bytes:  # imported lazily: Pillow is only needed when a Telegram card is actually sent
        from . import cards
        return cards.render(card, r, on, alert)

    return Message(title=f"{head} · {alert.replace('_', ' ').title()}", body="\n".join(lines).strip(),
                   tags=tags, priority=priority, alert=alert, check=cfg.get("sugar_check"), card=card, card_fn=draw)
