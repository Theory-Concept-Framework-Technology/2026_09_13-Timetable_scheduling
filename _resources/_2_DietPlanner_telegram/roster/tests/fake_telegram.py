"""A scripted stand-in for httpx.Client that speaks just enough of the Telegram Bot API for the tests."""
from __future__ import annotations

TOKEN = "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi"
SETTINGS = {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_CHAT_ID": "-100123", "TELEGRAM_ALLOWED_USER_IDS": "",
            "TELEGRAM_SILENT_MEALS": "", "STATUS_URL": "", "TELEGRAM_API_URL": ""}


class Resp:
    def __init__(self, status: int, body: dict):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


class FakeTG:
    def __init__(self, updates: list | None = None):
        self.calls: list[tuple[str, dict, dict | None]] = []
        self.updates = updates or []
        self.fail: Exception | None = None
        self.script: list = []                # queued Resp (any method) or (method, Resp), used before normal behaviour

    def post(self, url, data=None, files=None, timeout=None):
        method = url.rsplit("/", 1)[1]
        self.calls.append((method, dict(data or {}), files))
        if self.fail is not None:
            raise self.fail
        if self.script:
            item = self.script[0]
            want, resp = item if isinstance(item, tuple) else (None, item)
            if want in (None, method):
                self.script.pop(0)
                return resp
        if method == "getUpdates":
            return Resp(200, {"ok": True, "result": self.updates})
        if method == "sendMediaGroup":
            return Resp(200, {"ok": True, "result": [{"message_id": 5000}]})
        return Resp(200, {"ok": True, "result": {"message_id": 1000 + len(self.calls)}})

    def sent(self, method: str) -> list[dict]:
        return [d for m, d, _ in self.calls if m == method]


def update(uid: int, text: str, *, chat=-100123, user=42, name="Asha", reply_to: int | None = None) -> dict:
    msg = {"message_id": uid * 10, "chat": {"id": chat, "type": "supergroup"}, "from": {"id": user, "first_name": name},
           "text": text}
    if reply_to is not None:
        msg["reply_to_message"] = {"message_id": reply_to}
    return {"update_id": uid, "message": msg}
