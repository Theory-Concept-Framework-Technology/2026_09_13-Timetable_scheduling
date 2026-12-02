from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fake_telegram import SETTINGS, FakeTG, update

from roster import inbox, sugarlog, telegram
from roster.model import load

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 2, 15, 30, tzinfo=IST)


@pytest.fixture(scope="module")
def r():
    return load()


@pytest.fixture()
def env(tmp_path):
    state: dict = {}
    inbox.register_alert(state, 700, "post_lunch_check", "post_lunch", "2026-12-02")     # the card people reply to
    inbox.register_alert(state, 701, "lunch", None, "2026-12-02")                        # a meal card: no reading expected
    return {"state": state, "log": tmp_path / "sugar.csv", "tg": FakeTG()}


def run(r, env, updates, settings=None):
    env["tg"].updates = updates
    return inbox.poll(r, {**SETTINGS, **(settings or {})}, env["state"], NOW, env["tg"], env["log"])


def replies(env):
    return [d["text"] for d in env["tg"].sent("sendMessage")]


# ---------------------------------------------------------------- classification
@pytest.mark.parametrize("check,value,expected", [
    ("fasting", 69, "low"), ("fasting", 70, "below_target"), ("fasting", 79, "below_target"), ("fasting", 80, "in_range"),
    ("fasting", 130, "in_range"), ("fasting", 131, "high"), ("fasting", 250, "high"), ("fasting", 251, "very_high"),
    ("post_lunch", 69, "low"), ("post_lunch", 70, "in_range"), ("post_lunch", 180, "in_range"), ("post_lunch", 181, "high"),
    ("post_dinner", 251, "very_high")])
def test_classify_at_the_range_edges(r, check, value, expected):
    assert sugarlog.classify(r, check, value) == expected


def test_default_check_by_time_of_day():
    f = lambda h: sugarlog.default_check(datetime(2026, 12, 2, h, 0))  # noqa: E731
    assert (f(6), f(9), f(10), f(16), f(17), f(22)) == ("fasting", "fasting", "post_lunch", "post_lunch", "post_dinner", "post_dinner")


def test_parse_and_number():
    assert inbox.parse_text("/sugar@MyBot 112 fasting") == ("cmd", "sugar 112 fasting")
    assert inbox.parse_text("112") == ("num", "112") and inbox.parse_text("hello everyone") == ("ignore", "")
    assert inbox.number_in("112 mg/dl") == 112 and inbox.number_in("6.2") is None and inbox.number_in("7") is None


# ---------------------------------------------------------------- replying to a card
def test_reply_to_sugar_card_logs_and_answers(r, env):
    n = run(r, env, [update(10, "112", reply_to=700)])
    (reading,) = sugarlog.read(env["log"])
    assert n == 1 and (reading.mg_dl, reading.check, reading.status, reading.logged_by) == (112, "post_lunch", "in_range", "Asha")
    (sent,) = env["tg"].sent("sendMessage")
    assert "112 mg/dL" in sent["text"] and "in range" in sent["text"]
    assert '"message_id": 100' in sent["reply_parameters"]          # answered as a reply to the person's message
    assert env["state"]["_telegram"]["offset"] == 11


def test_same_update_is_never_logged_twice(r, env):
    run(r, env, [update(10, "112", reply_to=700)])
    env["state"]["_telegram"]["offset"] = None                       # simulate a retried poll that returns it again
    run(r, env, [update(10, "112", reply_to=700)])
    assert len(sugarlog.read(env["log"])) == 1 and len(replies(env)) == 1


def test_reply_to_a_meal_card_or_unknown_message_is_ignored(r, env):
    assert run(r, env, [update(10, "112", reply_to=701), update(11, "112", reply_to=999), update(12, "112")]) == 0
    assert sugarlog.read(env["log"]) == [] and replies(env) == []
    assert env["state"]["_telegram"]["offset"] == 13               # still consumed, so they are not re-read forever


def test_low_and_very_high_show_the_safety_rules(r, env):
    run(r, env, [update(10, "62", reply_to=700), update(11, "280", reply_to=700)])
    low, vhigh = replies(env)
    assert "LOW" in low and "15 g fast sugar" in low
    assert "VERY HIGH" in vhigh and "Do not exercise" in vhigh and "300" in vhigh


def test_implausible_and_mmol_values_are_not_logged_and_the_person_is_told(r, env):
    run(r, env, [update(10, "5", reply_to=700), update(11, "6.2", reply_to=700), update(12, "999", reply_to=700)])
    assert sugarlog.read(env["log"]) == []                       # nothing is ever logged for these
    t = replies(env)
    assert len(t) == 3
    assert "mg/dL as a whole number" in t[0] and "mg/dL as a whole number" in t[1]     # "5" and "6.2": not a whole mg/dL number
    assert "does not look like" in t[2]                                                # 999: a number, but implausible


# ---------------------------------------------------------------- commands
def test_sugar_command_with_type_and_bot_suffix(r, env):
    run(r, env, [update(10, "/sugar@DietBot 140 lunch")])
    (x,) = sugarlog.read(env["log"])
    assert (x.mg_dl, x.check, x.status) == (140, "post_lunch", "in_range")


def test_sugar_command_without_type_uses_time_of_day(r, env):
    run(r, env, [update(10, "/sugar 118")])
    assert sugarlog.read(env["log"])[0].check == "post_lunch"          # NOW is 15:30


def test_sugar_command_usage_help_and_unknown(r, env):
    run(r, env, [update(10, "/sugar"), update(11, "/help"), update(12, "/nonsense")])
    t = replies(env)
    assert "Usage" in t[0] and "Diet roster bot" in t[1] and len(t) == 2


def test_week_command_without_pillow_or_data_still_answers(r, env):
    pytest.importorskip("PIL")
    run(r, env, [update(10, "/week"), update(11, "/today")])
    assert len(env["tg"].sent("sendPhoto")) == 2


# ---------------------------------------------------------------- who is allowed
def test_other_chats_and_users_are_ignored(r, env):
    ups = [update(10, "112", chat=-999, reply_to=700), update(11, "/sugar 120", chat=-999)]
    assert run(r, env, ups) == 0 and sugarlog.read(env["log"]) == [] and env["tg"].sent("sendMessage") == []


def test_allowlist_restricts_people(r, env):
    s = {"TELEGRAM_ALLOWED_USER_IDS": "42"}
    run(r, env, [update(10, "/sugar 120 fasting", user=7, name="Stranger"), update(11, "/sugar 121 fasting", user=42)], s)
    (x,) = sugarlog.read(env["log"])
    assert x.mg_dl == 121


def test_empty_allowlist_means_any_group_member(r, env):
    run(r, env, [update(10, "/sugar 120 fasting", user=7, name="Cousin")])
    assert sugarlog.read(env["log"])[0].logged_by == "Cousin"


# ---------------------------------------------------------------- robustness
def test_a_failing_reply_does_not_wedge_or_lose_the_offset(r, env):
    env["tg"].script = [("sendMessage", telegram_resp_error())]
    run(r, env, [update(10, "/sugar 120 fasting"), update(11, "/sugar 121 fasting")])
    assert env["state"]["_telegram"]["offset"] == 12 and len(sugarlog.read(env["log"])) == 2


def telegram_resp_error():
    from fake_telegram import Resp
    return Resp(500, {"ok": False, "description": "Internal Server Error"})


def test_message_map_is_pruned(r):
    state: dict = {}
    inbox.register_alert(state, 1, "lunch", None, "2026-11-20")
    inbox.register_alert(state, 2, "lunch", None, "2026-12-02")
    assert set(state["_telegram"]["msgs"]) == {"2"}
