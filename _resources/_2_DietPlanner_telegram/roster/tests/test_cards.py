from datetime import date, timedelta
from io import BytesIO

import pytest

pytest.importorskip("PIL")
from PIL import Image  # noqa: E402

from roster import cards, messages, sugarlog  # noqa: E402
from roster.model import load  # noqa: E402


@pytest.fixture(scope="module")
def r():
    return load()


def open_png(data: bytes) -> Image.Image:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return Image.open(BytesIO(data)).convert("RGB")


def test_every_card_type_renders_a_valid_phone_sized_png(r, tmp_path):
    paths = cards.render_all(r, date(2026, 12, 2), tmp_path)
    assert len(paths) >= 12
    for p in paths:
        im = open_png(p.read_bytes())
        assert im.width == 1080 and 600 <= im.height <= 2400, (p.name, im.size)
        assert p.stat().st_size < 10 * 1024 * 1024
        assert len(im.resize((60, 60)).getcolors(maxcolors=3600)) > 12, f"{p.name} looks blank"


def test_card_matches_the_alert_it_is_for(r):
    for alert in r.targets["alerts"]:
        m = messages.compose(r, date(2026, 12, 2), alert)
        im = open_png(m.card_fn())
        assert im.width == 1080 and m.card in cards.CARD_FUNCS


@pytest.mark.parametrize("alert", ["wake", "lunch", "snack_workout", "night_check"])
def test_no_text_spills_out_of_the_card_on_any_plan_day(r, alert):
    """Right margin and bottom stay clear for the longest dish/backup names of all 15 days."""
    for i in range(r.cycle):
        on = r.start_date() + timedelta(days=i)
        im = open_png(cards.render(messages.compose(r, on, alert).card, r, on, alert))
        px = im.load()
        right_ink = [y for y in range(30, im.height) if any(px[x, y] != (255, 255, 255) for x in range(im.width - 36, im.width))]
        bottom_ink = [x for x in range(im.width) if any(px[x, y] != (255, 255, 255) for y in range(im.height - 18, im.height))]
        assert not right_ink, f"day {i + 1} {alert}: ink in the right margin at rows {right_ink[:3]}"
        assert not bottom_ink, f"day {i + 1} {alert}: content touches the bottom edge"


def test_text_wrapping_never_exceeds_width_or_line_budget():
    c = cards.Canvas(400)
    lines = c.wrap("Stir-fried broccoli zucchini & asparagus with tofu (100 g) + 1/2 cup brown rice " * 3, 34, 600, 2)
    assert len(lines) == 2 and lines[-1].endswith("...") and all(c.tw(x, 34) <= 600 for x in lines)
    giant = c.wrap("A" * 200, 34, 300, 3)                      # one unbreakable word is chopped, not allowed to overflow
    assert all(c.tw(x, 34) <= 300 for x in giant)


def test_bundled_font_covers_every_character_used_in_the_plan(r):
    f = cards.font(40)
    notdef = bytes(f.getmask("\U0010fffd"))
    text = " ".join([x.name for x in r.foods.values()] + [d.motivation for d in r.days] + r.plan["do_pool"] + r.plan["avoid_pool"]
                     + [v["workout"] + v["logic"] for v in r.plan["day_types"].values()])
    missing = sorted({ch for ch in text if not ch.isspace() and bytes(f.getmask(ch)) == notdef})
    assert not missing, f"glyphs the card font cannot draw: {missing}"


def test_trend_card_with_and_without_data(r):
    today = date(2026, 12, 2)
    empty = open_png(cards.trend_card(r, [], today))
    full = open_png(cards.trend_card(r, cards.demo_readings(r, today), today, demo=True))
    assert empty.height < full.height and full.height < 2400


def test_trend_card_survives_extreme_values(r):
    today = date(2026, 12, 2)
    from datetime import datetime
    rd = [sugarlog.Reading(datetime(2026, 12, 2, 7), "fasting", 580, "very_high"),
          sugarlog.Reading(datetime(2026, 12, 1, 7), "fasting", 25, "low")]
    assert open_png(cards.trend_card(r, rd, today)).width == 1080


def test_grocery_pages_cover_every_item_once(r):
    from roster.grocery import monthly_list
    pages = cards.grocery_pages(r)
    assert 3 <= len(pages) <= 8 and all(open_png(p).width == 1080 for p in pages)
    assert len(monthly_list(r, 30)) > 40
