"""Telegram image cards, drawn with Pillow (imported only when a card is actually needed).

Design rules (from the data-viz guidance used for the status page):
  * three day-type colours (blue / orange / aqua) validated for colour-blind separation; they are accents only,
    text is always the ink colour, never a series colour
  * status never relies on colour alone: every chip/zone also carries its word (LOW, TARGET, HIGH ...)
  * sizes are chosen for a phone: a 1080 px card is shown ~360 px wide, so body text is >= 34 px
  * the bundled DejaVu font covers the glyphs used (1/2, 3/4, <=, check marks); icons are drawn as shapes
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .grocery import monthly_list
from .model import BACKUP_KINDS, SLOT_LABELS, Roster
from .sugarlog import CHECK_LABEL, Reading, classify, daily_table, last_days

W = 1080
S = 2                      # supersampling: draw at 2x and scale down for smooth edges
PAD = 56
FONT_DIR = Path(__file__).parent / "assets" / "fonts"

INK, INK2, LINE, PANEL, BG = (25, 25, 25), (102, 102, 102), (227, 229, 232), (246, 247, 248), (255, 255, 255)
BAND = (230, 241, 252)
GOOD, GOOD_BG, WARN_BG, WARN, BAD_BG, BAD = (11, 90, 28), (198, 239, 206), (255, 235, 156), (92, 74, 0), (255, 199, 206), (122, 26, 26)
TYPE_COLOR = {"millet_roti": (37, 125, 224), "rice_light": (244, 114, 48), "active_rest": (0, 184, 148)}
CHECK_COLOR = {"fasting": (37, 125, 224), "post_lunch": (244, 114, 48), "post_dinner": (0, 184, 148)}
STATUS_STYLE = {"low": (BAD_BG, BAD, "LOW"), "below_target": (WARN_BG, WARN, "BELOW TARGET"),
                "in_range": (GOOD_BG, GOOD, "IN RANGE"), "high": (WARN_BG, WARN, "HIGH"),
                "very_high": (BAD_BG, BAD, "VERY HIGH")}


@lru_cache(maxsize=32)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size * S)


def tint(color: tuple, k: float = 0.18) -> tuple:
    return tuple(int(255 - (255 - c) * k) for c in color)


class Canvas:
    """Logical-pixel drawing surface (everything is scaled by S internally)."""

    def __init__(self, height: int = 1500, accent: tuple | None = None):
        self.img = Image.new("RGB", (W * S, height * S), BG)
        self.d = ImageDraw.Draw(self.img)
        self.y = 0
        if accent:
            self.rect(0, 0, W, 22, accent)
            self.y = 22

    # ---- primitives ---------------------------------------------------------------------------------
    def rect(self, x, y, w, h, fill, r=0, outline=None, width=2):
        box = [x * S, y * S, (x + w) * S, (y + h) * S]
        if r:
            self.d.rounded_rectangle(box, r * S, fill=fill, outline=outline, width=width * S)
        else:
            self.d.rectangle(box, fill=fill, outline=outline, width=width * S if outline else 0)

    def line(self, pts, fill, width=3):
        self.d.line([(px * S, py * S) for px, py in pts], fill=fill, width=int(width * S), joint="curve")

    def circle(self, cx, cy, r, fill=None, outline=None, width=3):
        self.d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=fill, outline=outline,
                       width=int(width * S))

    def text(self, x, y, s, size=38, bold=False, fill=INK, anchor="la"):
        self.d.text((x * S, y * S), s, font=font(size, bold), fill=fill, anchor=anchor)

    def tw(self, s, size=38, bold=False) -> float:
        return self.d.textlength(s, font=font(size, bold)) / S

    def wrap(self, s: str, size: int, maxw: float, maxlines: int, bold=False) -> list[str]:
        words, lines, cur = s.split(), [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            if self.tw(trial, size, bold) <= maxw:
                cur = trial
                continue
            if cur:
                lines.append(cur)
            cur = w
            while self.tw(cur, size, bold) > maxw and len(cur) > 1:     # a single over-long word
                cut = len(cur)
                while cut > 1 and self.tw(cur[:cut], size, bold) > maxw:
                    cut -= 1
                lines.append(cur[:cut])
                cur = cur[cut:]
        if cur:
            lines.append(cur)
        if len(lines) > maxlines:
            lines = lines[:maxlines]
            last = lines[-1]
            while last and self.tw(last + "...", size, bold) > maxw:
                last = last[:-1]
            lines[-1] = last.rstrip() + "..."
        return lines or [""]

    def para(self, x, y, s, size=38, maxw=W - 2 * PAD, maxlines=3, bold=False, fill=INK, lh=1.32) -> float:
        for ln in self.wrap(s, size, maxw, maxlines, bold):
            self.text(x, y, ln, size, bold, fill)
            y += size * lh
        return y

    def chip(self, x, y, s, bg, fg=INK, size=32, padx=18, h=None, anchor="l") -> float:
        w = self.tw(s, size, True) + 2 * padx
        h = h or size * 1.7
        x0 = x if anchor == "l" else x - w
        self.rect(x0, y, w, h, bg, r=h / 2)
        self.text(x0 + padx, y + h / 2, s, size, True, fg, anchor="lm")
        return w

    def label(self, y, s) -> float:
        self.text(PAD, y, s.upper(), 30, True, INK2)
        return y + 46

    def divider(self, y):
        self.rect(PAD, y, W - 2 * PAD, 2, LINE)
        return y + 28

    def png(self, bottom: float | None = None, min_h: int = 700) -> bytes:
        h = int(max(min_h, (bottom if bottom is not None else self.y) + PAD))
        out = self.img.crop((0, 0, W * S, min(h * S, self.img.height))).resize((W, min(h, self.img.height // S)),
                                                                              Image.LANCZOS)
        buf = BytesIO()
        out.save(buf, "PNG", optimize=True)
        return buf.getvalue()


# ---- reusable widgets ------------------------------------------------------------------------------------
def dots(c: Canvas, y, day: int, total: int, color) -> float:
    gap = (W - 2 * PAD - 32) / (total - 1)
    for i in range(total):
        cx = PAD + 16 + i * gap
        if i + 1 < day:
            c.circle(cx, y, 13, fill=color)
        elif i + 1 == day:
            c.circle(cx, y, 20, fill=BG, outline=color, width=7)
            c.circle(cx, y, 8, fill=color)
        else:
            c.circle(cx, y, 11, fill=LINE)
    return y + 50


def gauge(c: Canvas, y, r: Roster, check: str, value: int | None = None) -> float:
    """Horizontal sugar gauge 40-300 mg/dL: LOW / (below target) / TARGET / HIGH zones, words under each zone."""
    s = r.targets["sugar"]
    lo, hi = (s["fasting"] if check == "fasting" else (s["hypo_below"], s["post_meal_max"]))
    vmin, vmax, x0, w, h = 40, 300, PAD, W - 2 * PAD, 54
    px = lambda v: x0 + (min(max(v, vmin), vmax) - vmin) / (vmax - vmin) * w  # noqa: E731
    zones = [(vmin, s["hypo_below"], BAD_BG, "LOW")]
    if check == "fasting":
        zones.append((s["hypo_below"], lo, WARN_BG, ""))
    zones += [(lo, hi, GOOD_BG, "TARGET"), (hi, s["no_exercise_above"], WARN_BG, "HIGH"), (s["no_exercise_above"], vmax, BAD_BG, "")]
    for a, b, col, name in zones:
        c.rect(px(a), y, px(b) - px(a), h, col)
        if name:
            c.text((px(a) + px(b)) / 2, y + h + 12, name, 28, True, INK2, anchor="ma")
    c.rect(x0, y, w, h, None, r=8, outline=INK2, width=2)
    ticks = sorted({s["hypo_below"], lo, hi, s["no_exercise_above"]})
    for i, v in enumerate(ticks):
        c.line([(px(v), y - 6), (px(v), y + h + 6)], INK2, 2)
        near_next = i + 1 < len(ticks) and px(ticks[i + 1]) - px(v) < 70
        near_prev = i > 0 and px(v) - px(ticks[i - 1]) < 70
        c.text(px(v) - (4 if near_next else 0) + (4 if near_prev else 0), y - 12, str(v), 28, False, INK2,
               anchor="rs" if near_next else "ls" if near_prev else "ms")
    if value is not None:
        c.line([(px(value), y - 14), (px(value), y + h + 14)], INK, 6)
        c.circle(px(value), y + h / 2, 14, fill=INK, outline=BG, width=4)
    return y + h + 62


def check_marks(c: Canvas, x, y, ok: bool, size=40):
    """Drawn shapes, not glyphs: green tick or red cross."""
    col = GOOD if ok else BAD
    r = size / 2
    c.circle(x + r, y + r, r, fill=tint((0, 160, 60) if ok else (220, 60, 60), 0.2))
    if ok:
        c.line([(x + r * .5, y + r * 1.05), (x + r * .9, y + r * 1.45), (x + r * 1.5, y + r * .6)], col, 5)
    else:
        c.line([(x + r * .6, y + r * .6), (x + r * 1.4, y + r * 1.4)], col, 5)
        c.line([(x + r * 1.4, y + r * .6), (x + r * .6, y + r * 1.4)], col, 5)


def bullets(c: Canvas, y, items: list[str], ok: bool) -> float:
    for it in items:
        check_marks(c, PAD, y + 2, ok)
        y = c.para(PAD + 64, y, it, 36, W - 2 * PAD - 64, 2) + 10
    return y


def ring(c: Canvas, cx, cy, r, frac, color, big: str, small: str):
    c.circle(cx, cy, r, outline=LINE, width=26)
    box = [(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S]
    c.d.arc(box, -90, -90 + 360 * min(frac, 1), fill=color, width=int(26 * S))
    c.text(cx, cy - 12, big, 64, True, INK, anchor="ms")
    c.text(cx, cy + 14, small, 30, False, INK2, anchor="ma")


def header(c: Canvas, y, title: str, sub: str, day, r: Roster) -> float:
    c.text(PAD, y, title, 76, True)
    chip_w = c.chip(W - PAD, y + 8, day.type_info["label"], tint(TYPE_COLOR[day.type], 0.22), anchor="r")
    return c.para(PAD, y + 92, sub, 36, W - 2 * PAD - 0, 1, fill=INK2) + 6


def footer(c: Canvas, y, text="Approximate values, general guidance, not medical advice.") -> float:
    return c.para(PAD, y + 8, text, 27, maxlines=3, fill=INK2, lh=1.3) + 14


# ---- the cards --------------------------------------------------------------------------------------------
def day_card(r: Roster, on: date, alert: str) -> bytes:
    day, cfg = r.day_for(on), r.targets["alerts"][alert]
    color = TYPE_COLOR[day.type]
    c = Canvas(1950, color)
    y = header(c, 52, f"DAY {day.day} / {r.cycle}", f"{on:%A %d %B %Y}", day, r)
    y = dots(c, y + 22, day.day, r.cycle, color) + 4
    y = c.para(PAD, y, "“" + day.motivation + "”", 38, maxlines=3, fill=INK2) + 14
    y = c.divider(y)
    y = c.label(y, "Fasting sugar, before water or tea")
    y = gauge(c, y + 22, r, "fasting") + 4
    y = c.para(PAD, y, f"Target {r.targets['sugar']['fasting'][0]}-{r.targets['sugar']['fasting'][1]} mg/dL.  "
                       "Reply to this message with your number.", 36, maxlines=2) + 10
    y = c.divider(y)
    y = c.label(y, "Early morning")
    y = c.para(PAD, y, day.meals["early"].name, 40, maxlines=2) + 8
    y = c.label(y + 6, "Today's workout")
    y = c.para(PAD, y, day.type_info["workout"], 38, maxlines=3) + 6
    c.chip(PAD, y, f"Burn target ~{day.type_info['burn_kcal']} kcal", tint(color, 0.22), size=34)
    y += 84
    y = c.divider(y)
    y = c.label(y, "Do today")
    y = bullets(c, y, day.do, True) + 6
    y = c.label(y, "Avoid today")
    y = bullets(c, y, day.avoid, False)
    return c.png(footer(c, y + 6))


def _share(c: Canvas, y, name: str, value: float, unit: str, total: float, color) -> float:
    frac = value / total if total else 0
    c.text(PAD, y, name, 34, True)
    c.text(W - PAD, y, f"{value:g} {unit}  ({frac:.0%} of day)", 34, False, INK2, anchor="ra")
    c.rect(PAD, y + 50, W - 2 * PAD, 26, tint(color, 0.14), r=13)
    c.rect(PAD, y + 50, max((W - 2 * PAD) * min(frac, 1), 26), 26, color, r=13)
    return y + 100


def meal_card(r: Roster, on: date, alert: str) -> bytes:
    day, cfg = r.day_for(on), r.targets["alerts"][alert]
    meal = cfg["meal"]
    f = day.meals[meal]
    color = TYPE_COLOR[day.type]
    c = Canvas(1800, color)
    y = header(c, 52, SLOT_LABELS[meal], f"{cfg['time']}  ·  Day {day.day} of {r.cycle}", day, r)
    y = c.para(PAD, y + 20, f.name, 46, maxlines=4, bold=True) + 12
    band_bg, band_fg = {"Low": (GOOD_BG, GOOD), "Medium": (WARN_BG, WARN), "High": (BAD_BG, BAD)}[f.gi_band]
    wch = c.chip(PAD, y, f"GI {f.gi}  ·  {f.gi_band.upper()}", band_bg, band_fg, size=34)
    c.text(PAD + wch + 24, y + 29, f"{f.prep_min} min to make" if f.prep_min else "", 32, False, INK2, anchor="lm")
    y += 92
    y = _share(c, y, "Calories", f.kcal, "kcal", day.total("kcal"), color)
    y = _share(c, y, "Protein", f.protein_g, "g", day.total("protein_g"), color)
    y = _share(c, y, "Carbs", f.carbs_g, "g", day.total("carbs_g"), color)
    if f.note:
        y = c.para(PAD, y + 4, "Tip: " + f.note, 34, maxlines=2, fill=INK2) + 8
    if meal in day.backups and day.backups[meal]:
        y = c.divider(y + 4)
        y = c.label(y, "Backups (same carbs or fewer)")
        for kind, bf in day.backups[meal].items():
            tag = BACKUP_KINDS[kind].split(" ", 1)[0]
            c.rect(PAD, y, 84, 56, PANEL, r=14, outline=LINE)
            c.text(PAD + 42, y + 28, tag, 32, True, INK, anchor="mm")
            ny = c.para(PAD + 108, y - 2, bf.name, 34, W - 2 * PAD - 108, 2)
            y = max(ny, y + 62) + 14
    if meal in ("lunch", "dinner"):
        y = c.divider(y + 2)
        y = c.para(PAD, y, r.plan["daily_must"], 34, maxlines=2, fill=INK2) + 4
    return c.png(footer(c, y))


def sugar_card(r: Roster, on: date, alert: str) -> bytes:
    day, cfg = r.day_for(on), r.targets["alerts"][alert]
    check, s = cfg["sugar_check"], r.targets["sugar"]
    color = TYPE_COLOR[day.type]
    c = Canvas(1250, color)
    y = header(c, 52, "Sugar check", f"{CHECK_LABEL[check]}  ·  {cfg['time']}", day, r)
    y = gauge(c, y + 70, r, check) + 18
    rng = (f"{s['fasting'][0]}-{s['fasting'][1]} mg/dL" if check == "fasting" else f"below {s['post_meal_max']} mg/dL")
    y = c.para(PAD, y, f"Target: {rng}", 44, bold=True) + 8
    c.rect(PAD, y + 8, W - 2 * PAD, 150, tint(color, 0.12), r=24)
    c.text(W / 2, y + 52, "Reply to this message", 40, True, INK, anchor="mm")
    c.text(W / 2, y + 108, "with your reading, e.g.  112", 38, False, INK, anchor="mm")
    y += 190
    y = c.divider(y)
    y = c.label(y, "If it is low")
    y = c.para(PAD, y, f"Below {s['hypo_below']} mg/dL: take 15 g fast sugar (3-4 glucose tablets), re-check in 15 minutes.",
               36, maxlines=3) + 6
    return c.png(footer(c, y))


def workout_card(r: Roster, on: date, alert: str) -> bytes:
    day = r.day_for(on)
    s, color = r.targets["sugar"], TYPE_COLOR[day.type]
    c = Canvas(1700, color)
    cfg = r.targets["alerts"][alert]
    y = header(c, 52, "Workout time", f"{cfg['time']}  ·  Day {day.day} of {r.cycle}", day, r)
    if cfg.get("meal"):                                   # this alert also carries the evening snack
        snack = day.meals[cfg["meal"]]
        y = c.label(y + 14, SLOT_LABELS[cfg["meal"]])
        y = c.para(PAD, y, snack.name, 38, maxlines=2, bold=True) + 8
        bg, fg = {"Low": (GOOD_BG, GOOD), "Medium": (WARN_BG, WARN), "High": (BAD_BG, BAD)}[snack.gi_band]
        c.chip(PAD, y, f"GI {snack.gi}  ·  {snack.gi_band.upper()}", bg, fg, size=30)
        c.text(PAD + 300, y + 26, f"{snack.kcal:.0f} kcal  ·  P {snack.protein_g:g} g  ·  C {snack.carbs_g:g} g", 30, False, INK2, anchor="lm")
        y = c.divider(y + 78)
    ring(c, 250, y + 230, 150, day.type_info["burn_kcal"] / 250, color, f"~{day.type_info['burn_kcal']}", "kcal to burn")
    yy = c.para(480, y + 110, day.type_info["workout"], 38, W - PAD - 480, 6, bold=True)
    y = max(yy, y + 420) + 10
    y = c.divider(y)
    y = c.label(y, "Why this workout")
    y = c.para(PAD, y, day.type_info["logic"], 36, maxlines=5) + 10
    y = c.divider(y)
    y = c.label(y, "Check sugar first")
    half = (W - 2 * PAD - 24) / 2
    for i, (txt, bg, fg) in enumerate([(f"Skip if below {s['no_exercise_below']}", WARN_BG, WARN),
                                      (f"Skip if above {s['no_exercise_above']}", BAD_BG, BAD)]):
        c.rect(PAD + i * (half + 24), y, half, 96, bg, r=20)
        c.text(PAD + i * (half + 24) + half / 2, y + 48, txt + " mg/dL", 32, True, fg, anchor="mm")
    y += 130
    y = c.para(PAD, y, r.plan["daily_must"], 34, maxlines=2, fill=INK2)
    return c.png(footer(c, y + 4))


def night_card(r: Roster, on: date, alert: str) -> bytes:
    day, nxt = r.day_for(on), r.day_for(on + timedelta(days=1))
    color = TYPE_COLOR[day.type]
    c = Canvas(1800, color)
    y = header(c, 52, "Tonight", f"{r.targets['alerts'][alert]['time']}  ·  Day {day.day} of {r.cycle}", day, r)
    y = c.label(y + 18, "2 h after dinner: sugar check")
    y = gauge(c, y + 22, r, "post_dinner") + 4
    y = c.para(PAD, y, f"Target below {r.targets['sugar']['post_meal_max']} mg/dL.  Reply to this message with your number.",
               36, maxlines=2) + 8
    y = c.divider(y)
    y = c.label(y, "Bedtime")
    y = c.para(PAD, y, day.meals["bedtime"].name, 38, maxlines=2) + 8
    y = c.divider(y)
    y = c.label(y, f"Tomorrow  ·  Day {nxt.day}  ·  {nxt.type_info['label']}")
    for slot in ("breakfast", "lunch", "dinner"):
        c.text(PAD, y, SLOT_LABELS[slot], 30, True, INK2)
        y = c.para(PAD, y + 38, nxt.meals[slot].name, 36, maxlines=2) + 10
    notes = list(dict.fromkeys(f.note for f in nxt.meals.values()
                               if f.note and any(w in f.note.lower() for w in ("soak", "sprout"))))
    if notes:
        y = c.divider(y + 2)
        y = c.label(y, "Prep tonight")
        for n in notes:
            c.rect(PAD, y + 4, 40, 40, BG, r=8, outline=INK2, width=3)
            y = c.para(PAD + 64, y, n, 34, W - 2 * PAD - 64, 2) + 12
    return c.png(footer(c, y))


def _status_chip(c: Canvas, x, y, status: str, anchor="r"):
    if status.startswith("sent"):
        return c.chip(x, y, status.upper(), GOOD_BG, GOOD, 28, h=48, anchor=anchor)
    if status.startswith("due") or status.startswith("partial"):
        return c.chip(x, y, "DUE NOW" if status.startswith("due") else "PARTIAL", WARN_BG, WARN, 28, h=48, anchor=anchor)
    if status == "MISSED":
        return c.chip(x, y, "MISSED", BAD_BG, BAD, 28, h=48, anchor=anchor)
    return c.chip(x, y, "UPCOMING", PANEL, INK2, 28, h=48, anchor=anchor)


def today_card(r: Roster, now: datetime, state_path=None) -> bytes:
    from . import scheduler
    day = r.day_for(now.date())
    c = Canvas(1700, TYPE_COLOR[day.type])
    y = header(c, 52, "Today", f"Day {day.day} of {r.cycle}  ·  {now:%a %d %b, %H:%M}", day, r)
    y += 14
    rows = scheduler.status(r, now, state_path)
    for when, name, st in rows:
        cfg = r.targets["alerts"][name] if name in r.targets["alerts"] else {}
        c.text(PAD, y, when, 40, True)
        c.text(PAD + 150, y, name.replace("_", " ").title(), 38, True)
        _status_chip(c, W - PAD, y - 4, st)
        what = []
        if cfg.get("meal"):
            what.append(day.meals[cfg["meal"]].name)
        elif cfg.get("sugar_check"):
            what.append("Sugar check: " + CHECK_LABEL[cfg["sugar_check"]].lower())
        if what:
            y = c.para(PAD + 150, y + 54, what[0], 32, W - PAD - 150 - PAD, 2, fill=INK2)
        else:
            y += 54
        y += 18
        c.rect(PAD, y - 10, W - 2 * PAD, 2, LINE)
        y += 10
    return c.png(footer(c, y))


def trend_card(r: Roster, readings: list[Reading], today: date, demo: bool = False) -> bytes:
    day = r.day_for(today)
    s = r.targets["sugar"]
    c = Canvas(1900, TYPE_COLOR[day.type])
    y = header(c, 52, "Sugar trend", f"Last 7 days  ·  to {today:%d %b}", day, r) + 8
    data = last_days(readings, today, 7)
    if demo:
        c.chip(W - PAD, y + 4, "SAMPLE DATA", BAD_BG, BAD, 30, anchor="r")
    if not data:
        c.rect(PAD, y + 30, W - 2 * PAD, 220, PANEL, r=24)
        c.text(W / 2, y + 100, "No readings yet", 46, True, INK, anchor="mm")
        c.text(W / 2, y + 170, "Reply to a sugar-check card with your number.", 34, False, INK2, anchor="mm")
        return c.png(footer(c, y + 290))
    # --- chart area
    cx0, cy0, cw, ch = PAD + 70, y + 40, W - 2 * PAD - 90, 620
    vmin, vmax = 40, max(260, max(x.mg_dl for x in data) + 20)
    py = lambda v: cy0 + ch - (v - vmin) / (vmax - vmin) * ch  # noqa: E731
    px = lambda t: cx0 + t * cw  # noqa: E731
    first = today - timedelta(days=6)
    c.rect(cx0, py(s["fasting"][1]), cw, py(s["fasting"][0]) - py(s["fasting"][1]), BAND)
    for v in (s["hypo_below"], s["fasting"][0], s["fasting"][1], s["post_meal_max"], 250):
        c.line([(cx0, py(v)), (cx0 + cw, py(v))], LINE, 2)
        c.text(cx0 - 12, py(v), str(v), 28, False, INK2, anchor="rm")
    c.line([(cx0, py(s["post_meal_max"])), (cx0 + cw, py(s["post_meal_max"]))], INK2, 3)
    c.text(cx0 + cw - 6, py(s["post_meal_max"]) - 6, f"after-meal limit {s['post_meal_max']}", 26, False, INK2, anchor="rb")
    c.line([(cx0, py(s["hypo_below"])), (cx0 + cw, py(s["hypo_below"]))], BAD, 3)
    for i in range(7):
        d = first + timedelta(days=i)
        c.text(px((i + .5) / 7), cy0 + ch + 14, f"{d:%a}", 28, False, INK2, anchor="ma")
    for chk, col in CHECK_COLOR.items():
        pts = [(px(((x.day - first).days + {"fasting": .25, "post_lunch": .5, "post_dinner": .75}[chk]) / 7), py(x.mg_dl))
               for x in data if x.check == chk]
        if len(pts) > 1:
            c.line(pts, col, 4)
        for (ptx, pty) in pts:                       # marker shape differs per check (not colour alone)
            if chk == "fasting":
                c.circle(ptx, pty, 14, fill=col, outline=BG, width=3)
            elif chk == "post_lunch":
                c.rect(ptx - 13, pty - 13, 26, 26, col, outline=BG, width=3)
            else:
                c.d.polygon([(ptx * S, (pty - 16) * S), ((ptx + 15) * S, (pty + 12) * S), ((ptx - 15) * S, (pty + 12) * S)],
                            fill=col, outline=BG)
    y = cy0 + ch + 70
    lx = PAD
    for chk, col in CHECK_COLOR.items():
        c.circle(lx + 14, y + 16, 12, fill=col)
        c.text(lx + 38, y + 16, CHECK_LABEL[chk], 30, False, INK, anchor="lm")
        lx += c.tw(CHECK_LABEL[chk], 30) + 90
    y += 52                                           # second legend row: the shaded band
    c.rect(PAD, y + 4, 28, 24, BAND, outline=LINE, width=2)
    c.text(PAD + 40, y + 16, f"fasting target {s['fasting'][0]}-{s['fasting'][1]} mg/dL", 30, False, INK, anchor="lm")
    y += 62
    ok = sum(1 for x in data if x.status == "in_range")
    y = c.para(PAD, y, f"{ok} of {len(data)} readings in range ({ok / len(data):.0%})", 42, bold=True) + 8
    y = c.divider(y)
    for i, name in enumerate(("Fasting", "After lunch", "After dinner")):
        c.text(PAD + 190 + i * 270, y - 8, name, 28, True, INK2)
    y += 36
    for d, per in daily_table(readings, today, 7)[::-1]:
        if not per:
            continue
        c.text(PAD, y + 8, f"{d:%a %d}", 34, True)
        xx = PAD + 190
        for chk in ("fasting", "post_lunch", "post_dinner"):
            x = per.get(chk)
            if x:
                bg, fg, _ = STATUS_STYLE[x.status]
                c.chip(xx, y, str(x.mg_dl), bg, fg, 32, h=54)
            else:
                c.text(xx + 20, y + 27, "-", 32, False, INK2, anchor="lm")
            xx += 270
        y += 76
    return c.png(footer(c, y + 6, "Colours: green in range, amber high or below target, red low or very high. Not medical advice."))


def grocery_pages(r: Roster, days: int = 30, per_page: int = 17) -> list[bytes]:
    pages: list[list[dict]] = []
    cur: list[dict] = []
    rows = 0                      # a category header costs one row, each item one row
    for g in monthly_list(r, days):
        need = 1 + (0 if cur and cur[-1]["category"] == g["category"] else 1)
        if cur and rows + need > per_page:
            pages.append(cur)
            cur, rows = [], 0
            need = 2
        cur.append(g)
        rows += need
    if cur:
        pages.append(cur)
    out = []
    for n, items in enumerate(pages, 1):
        c = Canvas(1700, (37, 125, 224))
        c.text(PAD, 52, "Grocery list", 76, True)
        y = c.para(PAD, 144, f"{days} days  ·  page {n} of {len(pages)}", 36, maxlines=1, fill=INK2) + 10
        cat = None
        for g in items:
            if g["category"] != cat:
                cat = g["category"]
                c.rect(PAD, y, W - 2 * PAD, 58, PANEL, r=14)
                c.text(PAD + 20, y + 29, cat.upper(), 30, True, INK2, anchor="lm")
                y += 74
            c.text(PAD + 8, y, g["item"], 36, False)
            order = f"{g['packs_with_backup']} x {g['pack']:g} {g['unit']}"
            c.text(W - PAD, y, order, 36, True, INK, anchor="ra")
            y += 56
        out.append(c.png(footer(c, y + 6, "Packs include the backup dishes. Full list: the Excel file.")))
    return out


CARD_FUNCS = {"day": day_card, "meal": meal_card, "sugar": sugar_card, "workout": workout_card, "night": night_card}


def render(card: str, r: Roster, on: date, alert: str) -> bytes:
    return CARD_FUNCS[card](r, on, alert)


def demo_readings(r: Roster, today: date) -> list[Reading]:
    """Plausible sample readings (used ONLY for the KT sample images, marked SAMPLE DATA)."""
    vals = [(0, "fasting", 118), (0, "post_lunch", 156), (0, "post_dinner", 171),
            (1, "fasting", 124), (1, "post_lunch", 142), (1, "post_dinner", 188),
            (2, "fasting", 109), (2, "post_lunch", 149), (2, "post_dinner", 163),
            (3, "fasting", 133), (3, "post_lunch", 161), (4, "fasting", 121), (4, "post_lunch", 138),
            (4, "post_dinner", 152), (5, "fasting", 127), (5, "post_lunch", 145), (6, "fasting", 116)]
    hour = {"fasting": 6, "post_lunch": 15, "post_dinner": 22}
    return [Reading(datetime(today.year, today.month, today.day, hour[k], 40) - timedelta(days=6 - i), k, v,
                    classify(r, k, v), "demo", f"demo:{i}:{k}") for i, k, v in vals]


def render_all(r: Roster, on: date, out_dir: Path, now: datetime | None = None) -> list[Path]:
    """Every card type for date `on` (used for the KT samples and by the tests). Returns the written files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for alert, cfg in r.targets["alerts"].items():
        card = ("day" if alert == "wake" else "night" if cfg.get("preview_tomorrow") else "workout" if cfg.get("workout")
                else "sugar" if cfg.get("sugar_check") and not cfg.get("meal") else "meal")
        files.append((f"{len(files) + 1:02d}_{card}_{alert}.png", render(card, r, on, alert)))
    now = now or datetime(on.year, on.month, on.day, 15, 20)
    files.append(("20_trend_SAMPLE.png", trend_card(r, demo_readings(r, on), on, demo=True)))
    import json
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:       # sample state: morning alerts were sent, 15:00 is due
        st = Path(tmp) / "state.json"
        done = {a: now.replace(hour=int(cfg["time"][:2]), minute=int(cfg["time"][3:]) + 1).isoformat()
                for a, cfg in r.targets["alerts"].items() if cfg["time"] < "13:30"}
        st.write_text(json.dumps({on.isoformat(): done}))
        files.append(("21_today_board_SAMPLE.png", today_card(r, now, st)))
    files += [(f"22_grocery_p{i}.png", png) for i, png in enumerate(grocery_pages(r), 1)]
    paths = []
    for name, png in files:
        p = out_dir / name
        p.write_bytes(png)
        paths.append(p)
    return paths
