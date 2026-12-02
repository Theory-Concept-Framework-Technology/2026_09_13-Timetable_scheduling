import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from roster import scheduler
from roster.model import load

IST = ZoneInfo("Asia/Kolkata")


def at(day, hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime(2026, 12, day, h, m, tzinfo=IST)


@pytest.fixture()
def env(tmp_path):
    sent = []
    return {"r": load(), "path": tmp_path / "state.json", "out_dir": tmp_path, "sent": sent,
            "sender": lambda k: sent.append(k)}


def run(env, now, **kw):
    return scheduler.tick(env["r"], now, path=env["path"], out_dir=env["out_dir"], sender=env["sender"], **kw)


def test_sends_due_alert_once(env):
    assert run(env, at(2, "13:02")) == {"lunch": "sent"}
    assert run(env, at(2, "13:07")) == {}          # next tick: nothing, no duplicate
    assert run(env, at(2, "13:12")) == {}
    assert env["sent"] == ["lunch"]


def test_nothing_due_before_time(env):
    assert run(env, at(2, "13:00").replace(minute=0, hour=12)) == {}
    assert env["sent"] == []


def test_stale_alert_is_skipped_not_sent_late(env):
    # lunch was 13:00; at 14:00 (60 min late, grace 45) it must NOT be sent
    assert run(env, at(2, "14:00")) == {}
    assert run(env, at(2, "13:45")) == {"lunch": "sent"}   # still inside grace


def test_catch_up_sends_all_recent_after_downtime(env):
    # box was down; back at 17:40: only alerts within 45 min are sent (snack 17:30), not dinner-of-yesterday etc.
    assert run(env, at(2, "17:40")) == {"snack_workout": "sent"}


def test_failure_is_retried_until_grace_then_dropped(env):
    calls = []

    def flaky(k):
        calls.append(k)
        raise RuntimeError("ntfy down")
    env["sender"] = flaky
    assert run(env, at(2, "20:00"))["dinner"].startswith("error")
    assert run(env, at(2, "20:05"))["dinner"].startswith("error")     # retried
    env["sender"] = lambda k: env["sent"].append(k)
    assert run(env, at(2, "20:10")) == {"dinner": "sent"}              # recovered
    assert run(env, at(2, "20:15")) == {}
    assert len(calls) == 2 and env["sent"] == ["dinner"]


def test_one_failure_does_not_block_others_due_together(env):
    def sender(k):
        if k == "wake":
            raise RuntimeError("boom")
        env["sent"].append(k)
    env["sender"] = sender
    res = run(env, at(2, "07:50"))     # wake (06:30) is stale anyway; breakfast due
    assert res == {"breakfast": "sent"}
    res = run(env, at(2, "06:40"))
    assert res["wake"].startswith("error")


def test_state_is_per_day(env):
    run(env, at(2, "13:00"))
    assert run(env, at(3, "13:00")) == {"lunch": "sent"}               # a new day sends again
    assert env["sent"] == ["lunch", "lunch"]


def test_monthly_grocery_only_on_day_one(env):
    assert run(env, at(1, "09:03")) == {"monthly_grocery": "sent"}
    assert run(env, at(2, "09:03")) == {}


def test_dry_run_records_nothing(env):
    assert run(env, at(2, "13:00"), dry_run=True) == {"lunch": "dry-run"}
    assert not env["path"].exists() and env["sent"] == []


def test_timezone_independent(env):
    # 13:00 IST == 07:30 UTC: a UTC server clock must still fire at the IST time
    utc = datetime(2026, 12, 2, 7, 31, tzinfo=ZoneInfo("UTC"))
    assert run(env, utc) == {"lunch": "sent"}


def test_corrupt_state_recovers(env):
    env["path"].write_text("{not json", encoding="utf-8")
    assert run(env, at(2, "13:00")) == {"lunch": "sent"}
    assert "2026-12-02" in json.loads(env["path"].read_text())


def test_old_state_is_pruned(env):
    env["path"].write_text(json.dumps({"2026-11-01": {"lunch": "x"}, "2026-12-01": {}}), encoding="utf-8")
    run(env, at(2, "13:00"))
    assert set(json.loads(env["path"].read_text())) == {"2026-12-01", "2026-12-02"}


def test_lock_prevents_overlap(env):
    with scheduler.Lock(env["path"]) as got:
        assert got
        assert run(env, at(2, "13:00")) == {"_": "locked"}   # a second tick while one runs does nothing
    assert run(env, at(2, "13:00")) == {"lunch": "sent"}


def test_status_labels(env):
    run(env, at(2, "13:00"))
    st = {n: s for _, n, s in scheduler.status(env["r"], at(2, "15:20"), env["path"])}
    assert st["lunch"].startswith("sent") and st["post_lunch_check"].startswith("due now")
    assert st["wake"] == "MISSED" and st["dinner"] == "upcoming"


def test_real_dispatch_path_composes_and_sends(env, monkeypatch):
    """No fake sender: goes through messages.compose + notify.dispatch with a mocked HTTP client."""
    import httpx
    from roster import notify
    seen = []
    real = notify.dispatch
    monkeypatch.setenv("NTFY_TOPIC", "t")
    monkeypatch.setattr(notify, "dispatch", lambda msg, s=None, client=None, attach=None, only=None: real(
        msg, s, httpx.Client(transport=httpx.MockTransport(lambda req: (seen.append(req), httpx.Response(200))[1])), attach, only))
    res = scheduler.tick(env["r"], at(2, "13:00"), path=env["path"], out_dir=env["out_dir"])
    assert res == {"lunch": "sent"} and seen and b"Lunch" in seen[0].content


def test_report_today_panel_reflects_state(env, tmp_path):
    from roster import report
    run(env, at(2, "13:00"))                                   # lunch recorded as sent
    out = report.build_report(env["r"], tmp_path / "index.html", now=at(2, "15:20"), state_path=env["path"])
    html = out.read_text(encoding="utf-8")
    assert "Day 2 of 15" in html and "Rice-light day" in html
    assert "st sent'>sent " in html          # lunch
    assert "st due'>due now" in html         # 15:00 post-lunch check, not yet sent
    assert "st missed'>MISSED" in html       # 06:30 wake
    assert "st upcoming'>upcoming" in html   # dinner
    assert 'http-equiv="refresh"' in html


# ================================================================ two channels (ntfy + Telegram)
TG_TOKEN = "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi"


@pytest.fixture()
def two(env, monkeypatch):
    """ntfy + telegram enabled; both channel functions replaced by recorders, inbox polling stubbed (no network)."""
    from roster import inbox, notify, telegram
    for k, v in {"ROSTER_CHANNELS": "ntfy,telegram", "NTFY_TOPIC": "t", "TELEGRAM_BOT_TOKEN": TG_TOKEN,
                 "TELEGRAM_CHAT_ID": "-100"}.items():
        monkeypatch.setenv(k, v)
    rec = {"ntfy": [], "telegram": [], "tg_fail": False, "polls": []}
    monkeypatch.setattr(notify, "send_ntfy", lambda msg, s, client, attach=None: rec["ntfy"].append(msg.alert))

    def tg(msg, s, client, attach=None):
        rec["telegram"].append(msg.alert)
        if rec["tg_fail"]:
            raise telegram.TelegramError("sendPhoto: Telegram is down")
        return 777

    monkeypatch.setattr(telegram, "send_telegram", tg)
    monkeypatch.setattr(inbox, "poll", lambda *a, **k: rec["polls"].append(1) or 0)
    return {**env, "rec": rec, "sender": None}      # None = the real per-channel dispatch path


def test_one_failing_channel_never_resends_the_other(two):
    rec = two["rec"]
    rec["tg_fail"] = True
    res = run(two, at(2, "13:00"))
    assert res["lunch"].startswith("error: telegram: ") and "Telegram is down" in res["lunch"]
    entry = json.loads(two["path"].read_text())["2026-12-02"]["lunch"]
    assert set(entry) == {"ntfy"}                                       # ntfy remembered, telegram not
    rec["tg_fail"] = False
    assert run(two, at(2, "13:05")) == {"lunch": "sent"}
    assert rec["ntfy"] == ["lunch"] and rec["telegram"] == ["lunch", "lunch"]   # ntfy sent once, telegram retried
    assert set(json.loads(two["path"].read_text())["2026-12-02"]["lunch"]) == {"ntfy", "telegram"}
    assert run(two, at(2, "13:10")) == {}


def test_old_style_state_means_all_channels_done(two):
    two["path"].write_text(json.dumps({"2026-12-02": {"lunch": "2026-12-02T13:00:30+05:30"}}), encoding="utf-8")
    assert run(two, at(2, "13:05")) == {}                                # enabling telegram later must not resend history
    st = {n: s for _, n, s in scheduler.status(two["r"], at(2, "13:20"), two["path"])}
    assert st["lunch"].startswith("sent")


def test_status_shows_partial_when_one_channel_is_pending(two):
    two["rec"]["tg_fail"] = True
    run(two, at(2, "13:00"))
    st = {n: s for _, n, s in scheduler.status(two["r"], at(2, "13:02"), two["path"])}
    assert st["lunch"].startswith("partial: ntfy ok")


def test_sugar_check_message_id_is_remembered_for_replies(two):
    run(two, at(2, "15:00"))
    msgs = json.loads(two["path"].read_text())["_telegram"]["msgs"]
    assert msgs["777"] == {"alert": "post_lunch_check", "check": "post_lunch", "date": "2026-12-02"}
    run(two, at(2, "13:00"))                                             # a meal card has no sugar check to reply to
    assert "lunch" not in {v["alert"] for v in json.loads(two["path"].read_text())["_telegram"]["msgs"].values() if v["check"]}


def test_inbox_is_polled_only_while_people_are_awake(two):
    run(two, at(2, "05:30"))
    run(two, at(2, "23:30"))
    assert two["rec"]["polls"] == []
    run(two, at(2, "12:00"))
    assert two["rec"]["polls"] == [1]


def test_inbox_not_polled_without_telegram(env, monkeypatch):
    from roster import inbox
    calls = []
    monkeypatch.setattr(inbox, "poll", lambda *a, **k: calls.append(1) or 0)
    run(env, at(2, "12:00"))
    assert calls == []


def test_inbox_failure_is_reported_without_the_token_and_does_not_fail_alerts(two, monkeypatch):
    from roster import inbox
    monkeypatch.setattr(inbox, "poll", lambda *a, **k: (_ for _ in ()).throw(RuntimeError(f"boom bot{TG_TOKEN}/getUpdates")))
    res = run(two, at(2, "13:00"))
    assert res["lunch"] == "sent" and res["inbox"].startswith("failed") and TG_TOKEN not in res["inbox"]


def test_inbox_handled_count_is_reported(two, monkeypatch):
    from roster import inbox
    monkeypatch.setattr(inbox, "poll", lambda *a, **k: 3)
    assert run(two, at(2, "12:00")) == {"inbox": "3 handled"}


def test_weekly_trend_sends_only_when_readings_exist(two, tmp_path, monkeypatch):
    from datetime import datetime as dt

    from roster import sugarlog
    monkeypatch.setenv("SUGAR_LOG_FILE", str(tmp_path / "sugar.csv"))
    sunday = datetime(2026, 12, 6, 21, 2, tzinfo=IST)
    assert scheduler.tick(two["r"], sunday, path=two["path"], out_dir=tmp_path) == {"weekly_trend": "sent"}
    assert two["rec"]["ntfy"] == [] and two["rec"]["telegram"] == []         # nothing logged: stays quiet, but is recorded
    two["path"].unlink()
    sugarlog.append(sugarlog.Reading(dt(2026, 12, 5, 7, 0, tzinfo=IST), "fasting", 118, "in_range", "t", "x1"))
    assert scheduler.tick(two["r"], sunday, path=two["path"], out_dir=tmp_path) == {"weekly_trend": "sent"}
    assert two["rec"]["ntfy"] == ["weekly_trend"] and two["rec"]["telegram"] == ["weekly_trend"]
    assert scheduler.tick(two["r"], datetime(2026, 12, 7, 21, 2, tzinfo=IST), path=two["path"], out_dir=tmp_path) == {}   # Monday
