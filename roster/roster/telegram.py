"""Telegram Bot API client (httpx only, no extra library) and the `telegram` notification channel.

The bot token is part of every request URL, so it is treated like a password: every error text is scrubbed with
`redact()` before it can reach a log, the `status` command or an exception message.

Settings (env / Airflow Variables):
  TELEGRAM_BOT_TOKEN         from @BotFather
  TELEGRAM_CHAT_ID           the family group (negative number) or a private chat id
  TELEGRAM_ALLOWED_USER_IDS  optional comma list; if set only these people may log readings / use commands
  TELEGRAM_SILENT_MEALS      true -> meal alerts arrive without sound (sugar checks always ring). Default false
  STATUS_URL                 optional https link; adds an "Open status page" button under each card
  TELEGRAM_API_URL           default https://api.telegram.org (override only for tests)
"""
from __future__ import annotations

import html
import json
import logging
import re
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import httpx

    from .messages import Message

log = logging.getLogger(__name__)
API = "https://api.telegram.org"
CAPTION_MAX, TEXT_MAX = 1024, 4096
_TOKEN_RE = re.compile(r"\d{6,}:[A-Za-z0-9_-]{20,}")


class TelegramError(RuntimeError):
    """A Telegram API/transport failure. The message never contains the bot token."""

    def __init__(self, message: str, *, retry_after: int | None = None, migrate_to: int | None = None):
        super().__init__(message)
        self.retry_after = retry_after
        self.migrate_to = migrate_to


def redact(text: str, token: str = "") -> str:
    """Remove the bot token (and anything shaped like one) from `text`."""
    if token:
        text = text.replace(token, "<token>")
    return _TOKEN_RE.sub("<token>", text)


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def caption_for(msg: Message) -> str:
    """Bold title + the alert text as HTML. Telegram's 1024-character limit counts characters AFTER parsing, so the
    cut is made on the raw text *before* escaping; cutting finished HTML could split a tag or an entity (&amp;)."""
    room = CAPTION_MAX - len(msg.title) - 1
    return f"<b>{esc(msg.title)}</b>\n" + esc(truncate(msg.body, room))


class Bot:
    def __init__(self, token: str, client: httpx.Client, base: str = API):
        if not token:
            raise ValueError("TELEGRAM_BOT_TOKEN is not set")
        self.token, self.client, self.base = token, client, base.rstrip("/")

    # ---- low level -------------------------------------------------------------------------------
    def call(self, method: str, data: dict | None = None, files: dict | None = None, *, _retried: bool = False) -> dict | list:
        import httpx

        url = f"{self.base}/bot{self.token}/{method}"
        try:
            resp = self.client.post(url, data=data or {}, files=files, timeout=30)
        except httpx.HTTPError as exc:  # the exception text contains the URL, hence the token
            raise TelegramError(f"{method}: {redact(str(exc) or type(exc).__name__, self.token)}") from None
        try:
            body = resp.json()
        except ValueError:
            raise TelegramError(f"{method}: HTTP {resp.status_code}, not JSON") from None
        if body.get("ok"):
            return body["result"]
        params = body.get("parameters") or {}
        desc = redact(str(body.get("description", f"HTTP {resp.status_code}")), self.token)
        if resp.status_code == 429 and not _retried and (params.get("retry_after") or 0) <= 10:
            time.sleep(int(params.get("retry_after") or 1) + 0.2)
            return self.call(method, data, files, _retried=True)
        if params.get("migrate_to_chat_id"):
            raise TelegramError(f"{method}: the group was upgraded to a supergroup; set TELEGRAM_CHAT_ID="
                                f"{params['migrate_to_chat_id']}", migrate_to=params["migrate_to_chat_id"])
        raise TelegramError(f"{method}: {desc}", retry_after=params.get("retry_after"))

    # ---- messages ----------------------------------------------------------------------------------
    @staticmethod
    def _common(chat_id, silent: bool, reply_to: int | None, button_url: str | None, button_text: str) -> dict:
        d: dict = {"chat_id": str(chat_id), "parse_mode": "HTML"}
        if silent:
            d["disable_notification"] = "true"
        if reply_to:
            d["reply_parameters"] = json.dumps({"message_id": reply_to, "allow_sending_without_reply": True})
        if button_url:
            d["reply_markup"] = json.dumps({"inline_keyboard": [[{"text": button_text, "url": button_url}]]})
        return d

    def send_message(self, chat_id, text: str, *, silent=False, reply_to=None, button_url=None,
                     button_text="Open status page") -> dict:
        d = self._common(chat_id, silent, reply_to, button_url, button_text)
        d["text"] = text            # callers pass well-formed HTML within TEXT_MAX (see caption_for)
        d["link_preview_options"] = json.dumps({"is_disabled": True})
        return self.call("sendMessage", d)

    def send_photo(self, chat_id, png: bytes, caption: str = "", *, silent=False, reply_to=None, button_url=None,
                   button_text="Open status page") -> dict:
        d = self._common(chat_id, silent, reply_to, button_url, button_text)
        d["caption"] = caption
        return self.call("sendPhoto", d, files={"photo": ("card.png", png, "image/png")})

    def send_album(self, chat_id, pngs: list[bytes], caption: str = "", *, silent=False) -> list:
        """Up to 10 images in one swipeable group (the caption goes on the first one)."""
        media, files = [], {}
        for i, png in enumerate(pngs[:10]):
            item = {"type": "photo", "media": f"attach://p{i}"}
            if i == 0 and caption:
                item.update(caption=caption, parse_mode="HTML")
            media.append(item)
            files[f"p{i}"] = (f"card{i}.png", png, "image/png")
        d = {"chat_id": str(chat_id), "media": json.dumps(media)}
        if silent:
            d["disable_notification"] = "true"
        return self.call("sendMediaGroup", d, files=files)  # type: ignore[return-value]

    def send_document(self, chat_id, name: str, content: bytes, caption: str = "", *, silent=False) -> dict:
        d = self._common(chat_id, silent, None, None, "")
        d["caption"] = caption
        return self.call("sendDocument", d, files={"document": (name, content, "application/octet-stream")})

    def get_updates(self, offset: int | None = None, limit: int = 100) -> list[dict]:
        d: dict = {"timeout": "0", "limit": str(limit), "allowed_updates": json.dumps(["message"])}
        if offset is not None:
            d["offset"] = str(offset)
        return self.call("getUpdates", d)  # type: ignore[return-value]


def parse_ids(value: str) -> set[int]:
    return {int(x) for x in re.split(r"[,\s]+", value or "") if re.fullmatch(r"-?\d+", x)}


def configured(s: dict) -> bool:
    # chat id "0" is the Jenkins bootstrap placeholder: do not poll, so `telegram-whoami` can still see the updates
    return bool(s.get("TELEGRAM_BOT_TOKEN") and str(s.get("TELEGRAM_CHAT_ID", "")).strip() not in ("", "0"))


def bot_from(s: dict, client: httpx.Client) -> Bot:
    return Bot(s["TELEGRAM_BOT_TOKEN"], client, s.get("TELEGRAM_API_URL") or API)


def send_telegram(msg: Message, s: dict, client: httpx.Client, attach=None) -> int | None:
    """The `telegram` channel. Sends the card image with a caption (text only if no card can be drawn).
    Returns the Telegram message id so the scheduler can map replies to the sugar check it belongs to."""
    if not configured(s):
        raise ValueError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set")
    bot = bot_from(s, client)
    chat = s["TELEGRAM_CHAT_ID"]
    silent = str(s.get("TELEGRAM_SILENT_MEALS", "")).lower() in ("1", "true", "yes") and msg.priority < 4
    button = s.get("STATUS_URL") or None
    png = None
    if msg.album_fn is not None:
        try:
            pngs = msg.album_fn()
            sent = bot.send_album(chat, pngs, caption_for(msg), silent=silent)
            if attach is not None:
                bot.send_document(chat, attach.name, attach.read_bytes(), esc(msg.title), silent=True)
            return sent[0].get("message_id") if sent else None
        except ImportError:
            log.warning("Pillow is not installed: sending text only (pip install 'diet-roster[cards]')")
    if msg.card_fn is not None:
        try:
            png = msg.card_fn()
        except ImportError:
            log.warning("Pillow is not installed: sending text only (pip install 'diet-roster[cards]')")
        except Exception as exc:  # noqa: BLE001 - a drawing bug must never block the alert itself
            log.error("card %s could not be drawn (%s): sending text only", msg.card, exc)
    if png:
        sent = bot.send_photo(chat, png, caption_for(msg), silent=silent, button_url=button)
    else:
        sent = bot.send_message(chat, f"<b>{esc(msg.title)}</b>\n{esc(msg.body)}", silent=silent, button_url=button)
    if attach is not None:  # e.g. the monthly workbook
        bot.send_document(chat, attach.name, attach.read_bytes(), esc(msg.title), silent=True)
    return sent.get("message_id") if isinstance(sent, dict) else None
