"""Notification channels: ntfy (open source push), Telegram (rich image cards) and WhatsApp via WAHA (unofficial).

Settings come from a dict (Airflow Variables) or environment variables:
  ROSTER_CHANNELS   comma list: ntfy,telegram,waha   (default: ntfy)
  NTFY_URL          e.g. https://ntfy.sh or http://your-server:8090
  NTFY_TOPIC        a hard-to-guess topic name (anyone who knows it can read it on public ntfy.sh)
  NTFY_TOKEN        optional access token for a protected self-hosted server
  WAHA_URL          e.g. http://your-server:3000
  WAHA_API_KEY      WAHA X-Api-Key
  WAHA_SESSION      default: default
  WAHA_CHAT_IDS     comma list of phone numbers in international format (919812345678) or full chat ids
  TELEGRAM_*        see roster/telegram.py (bot token, chat id, allowed users, silent meals), STATUS_URL for the button
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING

from .messages import Message

if TYPE_CHECKING:  # httpx is imported lazily in dispatch(): idle ticks never need it
    import httpx

log = logging.getLogger(__name__)
KEYS = ["ROSTER_CHANNELS", "NTFY_URL", "NTFY_TOPIC", "NTFY_TOKEN", "WAHA_URL", "WAHA_API_KEY", "WAHA_SESSION",
        "WAHA_CHAT_IDS", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_ALLOWED_USER_IDS", "TELEGRAM_SILENT_MEALS",
        "TELEGRAM_API_URL", "STATUS_URL"]


class DispatchError(RuntimeError):
    """At least one channel failed. `.results` maps every attempted channel to "ok" or "error: ...",
    so the caller can remember which channels already succeeded and retry only the others."""

    def __init__(self, message: str, results: dict[str, str]):
        super().__init__(message)
        self.results = results


def settings_from_env(overrides: dict | None = None) -> dict:
    s = {k: os.environ.get(k, "") for k in KEYS}
    s.update({k: v for k, v in (overrides or {}).items() if v not in (None, "")})
    s["ROSTER_CHANNELS"] = s["ROSTER_CHANNELS"] or "ntfy"
    s["NTFY_URL"] = (s["NTFY_URL"] or "https://ntfy.sh").rstrip("/")
    s["WAHA_SESSION"] = s["WAHA_SESSION"] or "default"
    return s


def enabled_channels(s: dict) -> list[str]:
    return [c.strip().lower() for c in s["ROSTER_CHANNELS"].split(",") if c.strip()]


def send_ntfy(msg: Message, s: dict, client: httpx.Client, attach: Path | None = None) -> None:
    if not s["NTFY_TOPIC"]:
        raise ValueError("NTFY_TOPIC is not set")
    headers = {"Authorization": f"Bearer {s['NTFY_TOKEN']}"} if s["NTFY_TOKEN"] else {}
    if attach:
        # File upload: body is the file; text goes in headers, which must be ASCII.
        headers.update({"Filename": attach.name, "Title": msg.title.encode("ascii", "ignore").decode(),
                        "Message": msg.body.encode("ascii", "ignore").decode().replace("\n", " | "),
                        "Tags": ",".join(msg.tags)})
        r = client.put(f"{s['NTFY_URL']}/{s['NTFY_TOPIC']}", content=attach.read_bytes(), headers=headers)
    else:
        # JSON publishing keeps emoji/unicode intact.
        r = client.post(s["NTFY_URL"], headers=headers, json={
            "topic": s["NTFY_TOPIC"], "title": msg.title, "message": msg.body,
            "tags": msg.tags, "priority": msg.priority})
    r.raise_for_status()


def _chat_id(v: str) -> str:
    v = v.strip().lstrip("+").replace(" ", "")
    return v if "@" in v else f"{v}@c.us"


def send_waha(msg: Message, s: dict, client: httpx.Client) -> None:
    if not (s["WAHA_URL"] and s["WAHA_CHAT_IDS"]):
        raise ValueError("WAHA_URL and WAHA_CHAT_IDS must be set")
    headers = {"X-Api-Key": s["WAHA_API_KEY"]} if s["WAHA_API_KEY"] else {}
    text = f"*{msg.title}*\n\n{msg.body}"
    for chat in [c for c in s["WAHA_CHAT_IDS"].split(",") if c.strip()]:
        r = client.post(f"{s['WAHA_URL'].rstrip('/')}/api/sendText", headers=headers,
                        json={"session": s["WAHA_SESSION"], "chatId": _chat_id(chat), "text": text})
        r.raise_for_status()


def dispatch(msg: Message, settings: dict | None = None, client: httpx.Client | None = None,
             attach: Path | None = None, only: list[str] | set[str] | None = None) -> dict[str, str]:
    """Send to every enabled channel (or only those in `only`). One failing channel doesn't stop the others.
    Raises DispatchError (a RuntimeError) at the end if any channel failed, carrying the per-channel results."""
    import httpx

    s = settings or settings_from_env()
    own = client is None
    client = client or httpx.Client(timeout=20)
    results: dict[str, str] = {}
    try:
        for ch in enabled_channels(s):
            if only is not None and ch not in only:
                continue
            try:
                if ch == "ntfy":
                    send_ntfy(msg, s, client, attach)
                elif ch == "waha":
                    send_waha(msg, s, client)  # WAHA core: text only; the attachment goes via ntfy
                elif ch == "telegram":
                    from . import telegram

                    mid = telegram.send_telegram(msg, s, client, attach)
                    if mid:
                        msg.sent["telegram"] = mid
                else:
                    raise ValueError(f"unknown channel '{ch}'")
                results[ch] = "ok"
            except Exception as exc:  # noqa: BLE001 - report every channel's error
                log.error("channel %s failed: %s", ch, exc)
                results[ch] = f"error: {exc}"
    finally:
        if own:
            client.close()
    failed = {k: v for k, v in results.items() if v != "ok"}
    if failed:
        raise DispatchError(f"notification failed: {failed}", results)
    return results
