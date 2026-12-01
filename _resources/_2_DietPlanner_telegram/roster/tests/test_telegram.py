import html
import json
import re
from datetime import date

import httpx
import pytest
from fake_telegram import SETTINGS, TOKEN, FakeTG, Resp

from roster import messages, notify, telegram
from roster.model import load


@pytest.fixture(scope="module")
def r():
    return load()


def msg_for(r, alert="lunch"):
    return messages.compose(r, date(2026, 12, 2), alert)


# ---------------------------------------------------------------- token hygiene
def test_redact_removes_token_and_token_shaped_text():
    assert TOKEN not in telegram.redact(f"POST https://api.telegram.org/bot{TOKEN}/sendMessage failed", TOKEN)
    assert "<token>" in telegram.redact("x 987654321:ZZZZZZZZZZZZZZZZZZZZZZZZZZZZ y")      # even an unknown token
    assert telegram.redact("plain text", TOKEN) == "plain text"


def test_transport_errors_never_contain_the_token():
    fake = FakeTG()
    fake.fail = httpx.ConnectError(f"All connection attempts failed for https://api.telegram.org/bot{TOKEN}/sendMessage")
    with pytest.raises(telegram.TelegramError) as ei:
        telegram.Bot(TOKEN, fake).send_message("-100", "hi")
    assert TOKEN not in str(ei.value) and "ConnectError" not in str(ei.value) or TOKEN not in str(ei.value)
    assert TOKEN not in repr(ei.value) and "<token>" in str(ei.value)


def test_api_error_description_is_scrubbed():
    fake = FakeTG()
    fake.script = [Resp(400, {"ok": False, "description": f"Bad Request: bad token {TOKEN}"})]
    with pytest.raises(telegram.TelegramError) as ei:
        telegram.Bot(TOKEN, fake).send_message("-100", "hi")
    assert TOKEN not in str(ei.value)


def test_error_through_dispatch_and_results_has_no_token(r, monkeypatch):
    fake = FakeTG()
    fake.fail = httpx.ConnectError(f"boom https://api.telegram.org/bot{TOKEN}/sendPhoto")
    s = {**notify.settings_from_env(SETTINGS), "ROSTER_CHANNELS": "telegram", **SETTINGS}
    with pytest.raises(notify.DispatchError) as ei:
        notify.dispatch(msg_for(r), s, client=fake)
    assert TOKEN not in str(ei.value) and TOKEN not in json.dumps(ei.value.results)


# ---------------------------------------------------------------- API behaviour
def test_caption_fits_and_escapes_html(r):
    m = messages.Message("A <b>&</b> title", "x < y & z > w\n" * 300)
    cap = telegram.caption_for(m)
    parsed = html.unescape(re.sub(r"</?b>", "", cap))                    # what Telegram counts: characters after parsing
    assert len(parsed) <= telegram.CAPTION_MAX
    assert "&lt;b&gt;" in cap and "&amp;" in cap and cap.startswith("<b>A")      # title bold, user text escaped
    assert not re.search(r"&[a-z]*$", cap) and cap.count("<b>") == cap.count("</b>") == 1   # never cut mid-entity/tag


def test_rate_limit_is_retried_once(monkeypatch):
    monkeypatch.setattr(telegram.time, "sleep", lambda s: None)
    fake = FakeTG()
    fake.script = [Resp(429, {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 1}})]
    out = telegram.Bot(TOKEN, fake).send_message("-100", "hi")
    assert out["message_id"] and len(fake.calls) == 2


def test_group_migration_error_names_the_new_chat_id():
    fake = FakeTG()
    fake.script = [Resp(400, {"ok": False, "description": "group chat was upgraded", "parameters": {"migrate_to_chat_id": -100999}})]
    with pytest.raises(telegram.TelegramError) as ei:
        telegram.Bot(TOKEN, fake).send_message("-100123", "hi")
    assert "TELEGRAM_CHAT_ID=-100999" in str(ei.value) and ei.value.migrate_to == -100999


def test_send_telegram_photo_with_caption_and_button(r):
    fake = FakeTG()
    m = msg_for(r, "lunch")
    m.card_fn = lambda: b"\x89PNG-fake"
    mid = telegram.send_telegram(m, {**SETTINGS, "STATUS_URL": "https://example.test/diet"}, fake)
    (call,) = [c for c in fake.calls if c[0] == "sendPhoto"]
    data, files = call[1], call[2]
    assert data["chat_id"] == "-100123" and data["parse_mode"] == "HTML" and "Lunch" in data["caption"]
    assert files["photo"][1] == b"\x89PNG-fake" and files["photo"][2] == "image/png"
    assert json.loads(data["reply_markup"])["inline_keyboard"][0][0]["url"] == "https://example.test/diet"
    assert mid == 1001


def test_silent_meals_but_sugar_checks_always_ring(r):
    fake = FakeTG()
    s = {**SETTINGS, "TELEGRAM_SILENT_MEALS": "true"}
    telegram.send_telegram(msg_for(r, "lunch"), s, fake)               # priority 3
    telegram.send_telegram(msg_for(r, "post_lunch_check"), s, fake)    # priority 4
    meal, sugar = [c[1] for c in fake.calls if c[0] in ("sendPhoto", "sendMessage")][:2]
    assert meal.get("disable_notification") == "true" and "disable_notification" not in sugar


def test_card_failure_falls_back_to_text_and_does_not_lose_the_alert(r):
    fake = FakeTG()
    m = msg_for(r, "dinner")

    def boom():
        raise RuntimeError("drawing bug")
    m.card_fn = boom
    telegram.send_telegram(m, SETTINGS, fake)
    assert fake.sent("sendPhoto") == [] and "Dinner" in fake.sent("sendMessage")[0]["text"]


def test_missing_pillow_falls_back_to_text(r):
    fake = FakeTG()
    m = msg_for(r)

    def no_pillow():
        raise ImportError("PIL")
    m.card_fn = no_pillow
    telegram.send_telegram(m, SETTINGS, fake)
    assert fake.sent("sendMessage")


def test_album_and_document(r, tmp_path):
    fake = FakeTG()
    f = tmp_path / "x.xlsx"
    f.write_bytes(b"xlsx")
    m = messages.Message("Monthly", "list", album_fn=lambda: [b"a", b"b", b"c"])
    telegram.send_telegram(m, SETTINGS, fake, attach=f)
    (album,) = [c for c in fake.calls if c[0] == "sendMediaGroup"]
    media = json.loads(album[1]["media"])
    assert len(media) == 3 and media[0]["caption"] and "caption" not in media[1] and set(album[2]) == {"p0", "p1", "p2"}
    assert [c[0] for c in fake.calls][-1] == "sendDocument"


def test_dispatch_records_telegram_message_id_on_the_message(r):
    fake = FakeTG()
    m = msg_for(r, "post_lunch_check")
    m.card_fn = None
    s = {**notify.settings_from_env(), **SETTINGS, "ROSTER_CHANNELS": "telegram"}
    notify.dispatch(m, s, client=fake)
    assert m.sent["telegram"] > 1000


def test_not_configured_is_a_clear_error(r):
    with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN"):
        telegram.send_telegram(msg_for(r), {"TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": ""}, FakeTG())


def test_parse_ids():
    assert telegram.parse_ids("1, 2 ,-3,abc, 4") == {1, 2, -3, 4}
    assert telegram.parse_ids("") == set()
