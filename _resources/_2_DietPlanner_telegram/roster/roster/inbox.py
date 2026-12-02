"""Read Telegram replies and commands, called once per 5-minute tick (no resident process).

Who may talk to the bot: only the configured chat (TELEGRAM_CHAT_ID), and, when TELEGRAM_ALLOWED_USER_IDS is set,
only those people. Everyone else is ignored silently (and their text is never logged).

With bot privacy mode ON (recommended) a group bot only receives replies to its own messages and /commands, so:
  * reply to a sugar-check card with the number           ->  "112"
  * or anywhere:  /sugar 112 [fasting|lunch|dinner]
  * /today (today's board)   /week (7-day trend)   /help
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from pathlib import Path

from . import sugarlog
from .model import Roster
from .telegram import Bot, TelegramError, bot_from, esc, parse_ids

log = logging.getLogger("roster.inbox")
MSG_KEEP_DAYS = 3
CHECK_ALIASES = {"fasting": "fasting", "fast": "fasting", "lunch": "post_lunch", "post_lunch": "post_lunch",
                 "dinner": "post_dinner", "post_dinner": "post_dinner"}
HELP = ("<b>Diet roster bot</b>\n"
        "Reply to a sugar-check card with your number, e.g. <code>112</code>\n"
        "<code>/sugar 112 fasting|lunch|dinner</code>: log a reading\n"
        "<code>/today</code>: today's alerts   <code>/week</code>: 7-day trend\n"
        "Values are in mg/dL. General guidance, not medical advice.")


def tstate(state: dict) -> dict:
    t = state.setdefault("_telegram", {})
    t.setdefault("offset", None)
    t.setdefault("msgs", {})
    return t


def register_alert(state: dict, message_id: int, alert: str, check: str | None, day: str) -> None:
    """Remember a sent alert so a reply to it can be matched to its sugar check. Old entries are pruned."""
    t = tstate(state)
    t["msgs"][str(message_id)] = {"alert": alert, "check": check, "date": day}
    cutoff = (datetime.fromisoformat(day) - timedelta(days=MSG_KEEP_DAYS)).date().isoformat()
    t["msgs"] = {k: v for k, v in t["msgs"].items() if v["date"] >= cutoff}


def parse_text(text: str) -> tuple[str, str]:
    """('cmd', 'sugar 112 fasting') for /commands, ('num', '112') for a short number, else ('ignore', '')."""
    text = (text or "").strip()
    if text.startswith("/"):
        cmd, _, rest = text[1:].partition(" ")
        return "cmd", (cmd.split("@")[0].lower() + " " + rest).strip()
    if len(text) <= 30 and re.search(r"\d", text):
        return "num", text
    return "ignore", ""


def number_in(text: str) -> int | None:
    """A whole mg/dL number in `text`; None for things like '6.2' (mmol/L) or no number at all."""
    if re.search(r"\d+[.,]\d", text):
        return None
    m = re.search(r"\b(\d{2,3})\b", text)
    return int(m.group(1)) if m else None


def allowed(msg: dict, settings: dict) -> bool:
    chat = msg.get("chat") or {}
    if str(chat.get("id")) != str(settings.get("TELEGRAM_CHAT_ID", "")).strip():
        return False
    users = parse_ids(settings.get("TELEGRAM_ALLOWED_USER_IDS", ""))
    return not users or (msg.get("from") or {}).get("id") in users


def status_reply(r: Roster, value: int, check: str, status: str) -> str:
    safety = r.targets["safety"]
    label = sugarlog.CHECK_LABEL[check].lower()
    head = f"<b>{value} mg/dL</b> logged ({label})"
    if status == "in_range":
        return f"✅ {head}: in range. Well done."
    if status == "below_target":
        lo = r.targets["sugar"]["fasting"][0]
        return f"ℹ️ {head}: a little under the {lo} target but not low. Eat on schedule."
    if status == "high":
        return (f"⚠️ {head}: above target. One reading is information, not a failure: keep to the plan, "
                "take a 10-minute walk if you can, and tell your doctor if it keeps happening.")
    if status == "low":
        return f"\U0001f534 {head}: <b>LOW</b>.\n{esc(safety[1])}"
    return f"\U0001f534 {head}: <b>VERY HIGH</b>.\n{esc(safety[2])}\n{esc(safety[3])}"


def _reading(r: Roster, bot: Bot, msg: dict, update_id: int, value: int, check: str, now: datetime, path: Path | None) -> None:
    chat_id, mid = msg["chat"]["id"], msg["message_id"]
    if not sugarlog.plausible(value):
        bot.send_message(chat_id, f"{value} does not look like a mg/dL reading. Please send it again, e.g. <code>112</code>.",
                         reply_to=mid)
        return
    who = (msg.get("from") or {}).get("first_name", "")
    status = sugarlog.classify(r, check, value)
    new = sugarlog.append(sugarlog.Reading(now, check, value, status, who, f"tg:{update_id}"), path)
    if new:
        bot.send_message(chat_id, status_reply(r, value, check, status), reply_to=mid)


def _command(r: Roster, bot: Bot, msg: dict, update_id: int, arg: str, now: datetime, path: Path | None,
             state_path=None) -> None:
    chat_id, mid = msg["chat"]["id"], msg["message_id"]
    name, _, rest = arg.partition(" ")
    if name in ("start", "help"):
        bot.send_message(chat_id, HELP, reply_to=mid)
    elif name == "sugar":
        value = number_in(rest)
        if value is None:
            bot.send_message(chat_id, "Usage: <code>/sugar 112 fasting|lunch|dinner</code> (mg/dL, whole number)", reply_to=mid)
            return
        words = [CHECK_ALIASES[w] for w in re.findall(r"[a-z_]+", rest.lower()) if w in CHECK_ALIASES]
        _reading(r, bot, msg, update_id, value, words[0] if words else sugarlog.default_check(now), now, path)
    elif name in ("today", "week"):
        try:
            from . import cards
            if name == "today":
                png, cap = cards.today_card(r, now, state_path), "Today's alerts"
            else:
                readings = sugarlog.read(path)
                png, cap = cards.trend_card(r, readings, now.date()), "Your last 7 days"
            bot.send_photo(chat_id, png, f"<b>{cap}</b>", reply_to=mid)
        except ImportError:
            bot.send_message(chat_id, "Pillow is not installed on the server, so cards cannot be drawn.", reply_to=mid)


def poll(r: Roster, settings: dict, state: dict, now: datetime, client, sugar_path: Path | None = None,
         state_path: Path | None = None) -> int:
    """Handle new Telegram updates. Mutates `state` (offset, message map). Returns how many were acted on."""
    bot = bot_from(settings, client)
    t = tstate(state)
    updates = bot.get_updates(t["offset"])
    handled = 0
    for u in updates:
        t["offset"] = u["update_id"] + 1                     # advance first: a poison update can never wedge the loop
        msg = u.get("message")
        if not msg or not allowed(msg, settings):
            continue
        kind, arg = parse_text(msg.get("text", ""))
        try:
            if kind == "cmd":
                _command(r, bot, msg, u["update_id"], arg, now, sugar_path, state_path)
                handled += 1
            elif kind == "num":
                reply_to = (msg.get("reply_to_message") or {}).get("message_id")
                known = t["msgs"].get(str(reply_to)) if reply_to else None
                value = number_in(arg)
                if known and known.get("check"):                            # only replies to a sugar-check card
                    if value is None:                                       # e.g. "6.2" (mmol/L): say so, log nothing
                        bot.send_message(msg["chat"]["id"], "Please send the reading in mg/dL as a whole number, e.g. "
                                         "<code>112</code>.", reply_to=msg["message_id"])
                    else:
                        _reading(r, bot, msg, u["update_id"], value, known["check"], now, sugar_path)
                    handled += 1
        except TelegramError as exc:
            log.error("could not answer update %s: %s", u["update_id"], exc)    # already scrubbed of the token
    return handled
