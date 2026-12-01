import json
import math
from datetime import date, timedelta

import httpx
import pytest
from openpyxl import load_workbook

from roster import grocery, messages, notify, workbook
from roster.model import BACKUP_KINDS, BACKUP_SLOTS, SLOTS, load
from roster.nutrition import _NONVEG_RE, day_totals, validate


@pytest.fixture(scope="module")
def r():
    return load()


def test_plan_is_valid(r):
    assert validate(r) == []


def test_every_day_meets_targets(r):
    t = r.targets["nutrition"]
    for d in r.days:
        tot = day_totals(d)
        assert t["kcal"][0] <= tot["kcal"] <= t["kcal"][1], d.day
        assert t["carbs_g"][0] <= tot["carbs_g"] <= t["carbs_g"][1], d.day
        assert tot["protein_g"] >= t["protein_g_min"], d.day
        assert tot["fibre_g"] >= t["fibre_g_min"], d.day


def test_vegetarian_no_egg(r):
    for f in r.foods.values():
        assert not _NONVEG_RE.search(f.name), f.id
    assert _NONVEG_RE.search("Masala omelette") and _NONVEG_RE.search("egg bhurji")
    assert not _NONVEG_RE.search("eggplant") and not _NONVEG_RE.search("vegetable")  # word boundaries


def test_validator_catches_problems(r):
    import copy
    bad = copy.deepcopy(r)
    bad.days[0].meals["lunch"] = r.foods["brownrice_sambar"]  # rice on a millet/roti day
    bad.foods["x"] = r.foods["besan_chilla"].model_copy(update={"id": "x", "name": "Egg bhurji"})
    errs = validate(bad)
    assert any("millet/roti day but lunch is a rice meal" in e for e in errs)
    assert any("Non-vegetarian" in e for e in errs)


def test_backups_complete_and_carb_safe(r):
    ratio = r.targets["backup_max_carb_ratio"]
    for d in r.days:
        for s in BACKUP_SLOTS:
            assert set(d.backups[s]) == set(BACKUP_KINDS), (d.day, s)
            for f in d.backups[s].values():
                assert s in f.slots
                assert f.carbs_g <= d.meals[s].carbs_g * ratio + 1e-9


def test_backups_rotate(r):
    seen = {d.backups["lunch"]["outside"].id for d in r.days}
    assert len(seen) > 1


def test_alternate_day_carb_base(r):
    for d in r.days:
        if d.type == "rice_light":
            assert d.meals["lunch"].carb_base == "rice"
        elif d.type == "millet_roti":
            assert d.meals["lunch"].carb_base in ("roti", "millet")


def test_grocery_totals_scale_correctly(r):
    rows = {g["id"]: g for g in grocery.monthly_list(r, 30)}
    expected = sum(d.meals[s].ingredients.get("paneer", 0) for d in r.days for s in SLOTS) * 2
    assert rows["paneer"]["plan_qty"] == pytest.approx(expected)
    assert rows["paneer"]["packs_plan"] == math.ceil(expected / rows["paneer"]["pack"])
    assert rows["asparagus"]["plan_qty"] == 0 and rows["asparagus"]["backup_qty"] > 0  # backup-only veg listed


def test_day_index_wraps(r, monkeypatch):
    monkeypatch.setenv("ROSTER_START_DATE", "2026-12-01")
    start = date(2026, 12, 1)
    assert r.day_index(start) == 1
    assert r.day_index(start + timedelta(days=14)) == 15
    assert r.day_index(start + timedelta(days=15)) == 1
    assert r.day_index(start - timedelta(days=1)) == 15


def test_every_alert_composes(r):
    for alert in r.targets["alerts"]:
        m = messages.compose(r, date(2026, 12, 3), alert)
        assert m.title.startswith("Day 3/15") and m.body


def test_message_content(r):
    wake = messages.compose(r, date(2026, 12, 1), "wake")
    assert "FASTING" in wake.body and "not medical advice" in wake.body and "Do:" in wake.body
    lunch = messages.compose(r, date(2026, 12, 1), "lunch")
    assert "B1:" in lunch.body and "B4:" in lunch.body and "10-minute walk" in lunch.body
    night = messages.compose(r, date(2026, 12, 15), "night_check")
    assert "Tomorrow (Day 1" in night.body  # wraps to the next cycle


def _client(log):
    def handler(req: httpx.Request):
        log.append(req)
        return httpx.Response(200, json={"ok": True})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_ntfy_json_payload():
    log = []
    s = notify.settings_from_env({"NTFY_TOPIC": "t-123", "NTFY_TOKEN": "tok"})
    notify.dispatch(messages.Message("Title ✓", "Body 🥗", ["green_salad"], 4), s, _client(log))
    req = log[0]
    assert str(req.url) == "https://ntfy.sh" and req.headers["Authorization"] == "Bearer tok"
    body = json.loads(req.content)
    assert body == {"topic": "t-123", "title": "Title ✓", "message": "Body 🥗", "tags": ["green_salad"], "priority": 4}


def test_ntfy_attachment(tmp_path):
    log = []
    f = tmp_path / "x.xlsx"
    f.write_bytes(b"data")
    s = notify.settings_from_env({"NTFY_TOPIC": "t", "NTFY_URL": "http://n:80/"})
    notify.dispatch(messages.Message("Grocery 🛒", "line1\nline2"), s, _client(log), attach=f)
    req = log[0]
    assert req.method == "PUT" and str(req.url) == "http://n/t" and req.content == b"data"
    assert req.headers["Filename"] == "x.xlsx" and req.headers["Message"] == "line1 | line2"


def test_waha_payload_per_recipient():
    log = []
    s = notify.settings_from_env({"ROSTER_CHANNELS": "waha", "WAHA_URL": "http://w:3000", "WAHA_API_KEY": "k",
                                  "WAHA_CHAT_IDS": "+91 98123 45678, 911234567890@c.us"})
    notify.dispatch(messages.Message("T", "B"), s, _client(log))
    assert [json.loads(q.content)["chatId"] for q in log] == ["919812345678@c.us", "911234567890@c.us"]
    assert all(q.headers["X-Api-Key"] == "k" and str(q.url) == "http://w:3000/api/sendText" for q in log)


def test_one_channel_failing_does_not_block_other():
    calls = []

    def handler(req):
        calls.append(str(req.url))
        return httpx.Response(500) if "ntfy" in str(req.url) else httpx.Response(201)
    s = notify.settings_from_env({"ROSTER_CHANNELS": "ntfy,waha", "NTFY_TOPIC": "t", "WAHA_URL": "http://w",
                                  "WAHA_CHAT_IDS": "91999"})
    with pytest.raises(RuntimeError, match="ntfy"):
        notify.dispatch(messages.Message("T", "B"), s, httpx.Client(transport=httpx.MockTransport(handler)))
    assert any("/api/sendText" in c for c in calls)


def test_workbook(r, tmp_path):
    out = workbook.build(r, tmp_path / "w.xlsx")
    wb = load_workbook(out)
    assert wb.sheetnames == ["README & Logic", "Roster", "Messages & Workout", "Sugar Log", "Grocery (Month)",
                             "Food Reference"]
    ws = wb["Roster"]
    assert ws.max_row == 1 + 15 * (len(SLOTS) + 1)
    total = ws.cell(1 + len(SLOTS) + 1, 7).value
    assert total == f"=SUM(G2:G{1 + len(SLOTS)})"
    assert [c.value for c in ws[1]][-4:] == list(BACKUP_KINDS.values())
    sugar = wb["Sugar Log"]
    assert sugar.max_row >= 31 and sugar["A3"].value == "=A2+1"
    g = wb["Grocery (Month)"]
    assert g["F2"].value.startswith("=IF(D2=0")


def test_env_file_loader(tmp_path):
    import os
    from unittest import mock

    from roster.__main__ import _load_env
    f = tmp_path / ".env"
    f.write_text("# comment\nNTFY_TOPIC=abc\nROSTER_CHANNELS='ntfy,waha'\nNTFY_URL=keep-real\n", encoding="utf-8")
    with mock.patch.dict(os.environ, {"NTFY_URL": "real"}):   # restored (incl. removed keys) on exit
        _load_env(f)
        assert os.environ["NTFY_TOPIC"] == "abc" and os.environ["ROSTER_CHANNELS"] == "ntfy,waha"
        assert os.environ["NTFY_URL"] == "real"  # real env wins
    assert "NTFY_TOPIC" not in os.environ
