"""Results page: one self-contained HTML file (inline SVG, no CDN, works offline).

Sections: validation + KPI tiles, daily targets vs actual (small multiples), calories to burn per day,
glycemic-index mix, day explorer with backups (the table view for every chart), monthly grocery list,
and a preview of the alerts that would be sent for Day 1.
"""
from __future__ import annotations

import html
import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import messages, scheduler
from .grocery import monthly_list
from .model import BACKUP_KINDS, SLOT_LABELS, SLOTS, Roster
from .nutrition import day_totals, validate

esc = html.escape
TYPE_SLOT = {"millet_roti": 1, "rice_light": 2, "active_rest": 3}   # fixed categorical order, never cycled

CSS = """
:root{color-scheme:light;--bg:#f6f7f8;--surface:#fff;--ink:#191919;--ink2:#666;--line:#e3e5e8;--grid:#eceef0;
--band:#e6f1fc;--s1:#257de0;--s2:#f47230;--s3:#00b894;--s8:#ec4647;--good:#008a17}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])){color-scheme:dark;--bg:#111;--surface:#191919;--ink:#efefef;
--ink2:#9c9c9c;--line:#2e2e2e;--grid:#262626;--band:#16283d;--s1:#338ced;--s2:#e76624;--s3:#00a888;--s8:#eb6263;--good:#0aac23}}
:root[data-theme="dark"]{color-scheme:dark;--bg:#111;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;--line:#2e2e2e;--grid:#262626;
--band:#16283d;--s1:#338ced;--s2:#e76624;--s3:#00a888;--s8:#eb6263;--good:#0aac23}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 system-ui,Segoe UI,sans-serif}
header,main{max-width:1180px;margin:auto;padding:0 16px}header{padding-top:20px;display:flex;flex-wrap:wrap;gap:8px 16px;
align-items:baseline;justify-content:space-between}
h1{font-size:22px;margin:0}h2{font-size:15px;margin:0 0 4px}.sub{color:var(--ink2);font-size:12px}
section{margin:20px 0}.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:14px;min-width:0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.tile b{display:block;font-size:26px;line-height:1.2}.tile span{color:var(--ink2);font-size:12px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
.badge{display:inline-flex;gap:6px;align-items:center;font-weight:600;color:var(--good)}
.badge.bad{color:var(--s8)}
svg{width:100%;height:auto;display:block}svg text{fill:var(--ink2);font:10px system-ui,sans-serif}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:6px;font-size:12px;color:var(--ink2)}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
table{width:100%;border-collapse:collapse;font-size:12.5px}th,td{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--ink2);font-weight:600;position:sticky;top:0;background:var(--surface)}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
details{border-top:1px solid var(--line)}summary{cursor:pointer;padding:8px 2px;font-weight:600}
summary small{color:var(--ink2);font-weight:400;margin-left:8px}
.scroll{overflow-x:auto}pre{white-space:pre-wrap;margin:0 0 10px;font:12.5px/1.5 ui-monospace,Consolas,monospace;color:var(--ink)}
.chip{display:inline-block;padding:0 7px;border-radius:9px;font-size:11px;font-weight:600;color:#111}
.Low{background:#c6efce}.Medium{background:#ffeb9c}.High{background:#ffc7ce}
button{font:inherit;border:1px solid var(--line);background:var(--surface);color:var(--ink);border-radius:7px;padding:4px 10px;cursor:pointer}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--surface);padding:5px 8px;border-radius:6px;font-size:12px;
opacity:0;transition:opacity .08s;z-index:9;max-width:260px}
.st{display:inline-block;padding:0 8px;border-radius:9px;font-size:11px;font-weight:600;white-space:nowrap}
.st.sent{background:#c6efce;color:#0b5a1c}.st.upcoming{background:var(--grid);color:var(--ink2)}.st.due{background:#ffeb9c;color:#5c4a00}.st.missed{background:#ffc7ce;color:#7a1a1a}
.today-head{display:flex;flex-wrap:wrap;gap:4px 14px;align-items:baseline}.today-head b{font-size:18px}

.bl{color:var(--ink2);font-size:11px;margin-right:2px}
@media (max-width:640px){
 main,header{padding:0 10px}.card{padding:12px}
 table.stack,.stack tbody{display:block}.stack tr.hd{display:none}
 .stack tr{display:grid;gap:3px 10px;padding:10px 0;border-bottom:1px solid var(--line)}
 .stack td{display:block;padding:0;border:0;text-align:left!important}
 .stack td[data-l]::before{content:attr(data-l) " ";color:var(--ink2);font-size:11px}
 .today tr{grid-template-columns:auto 1fr auto;grid-template-areas:"time name st" "what what what"}
 .today .c-time{grid-area:time;font-weight:700}.today .c-name{grid-area:name;text-transform:capitalize;font-weight:600}
 .today .c-st{grid-area:st}.today .c-what{grid-area:what}
 .exp tr{grid-template-columns:repeat(3,1fr);grid-template-areas:"slot slot gi" "dish dish dish" "kcal pro carb" "bk bk bk"}
 .exp .c-slot{grid-area:slot;font-weight:700}.exp .c-gi{grid-area:gi;justify-self:end}.exp .c-dish{grid-area:dish}
 .exp .c-kcal{grid-area:kcal}.exp .c-pro{grid-area:pro}.exp .c-carb{grid-area:carb}
 .exp .c-bk{grid-area:bk;color:var(--ink2);font-size:12.5px;border-top:1px dashed var(--line);padding-top:5px;margin-top:2px}
 .groc tr{grid-template-columns:1fr 1fr}.groc .c-item{grid-column:1/-1;font-weight:700;order:-1}
 .groc .c-cat{grid-column:1/-1;order:-1;color:var(--ink2);font-size:11px}
 summary small{display:block;margin:2px 0 0}
}
@media print{#tip,button{display:none}body{background:#fff}}
"""

JS = """
const tip=document.getElementById('tip');
document.addEventListener('mousemove',e=>{const t=e.target.closest('[data-tip]');
 if(!t){tip.style.opacity=0;return}tip.textContent=t.dataset.tip;tip.style.opacity=1;
 tip.style.left=Math.min(e.clientX+12,innerWidth-270)+'px';tip.style.top=(e.clientY+14)+'px'});
const root=document.documentElement,btn=document.getElementById('theme');
btn.onclick=()=>{const dark=root.dataset.theme?root.dataset.theme==='dark':matchMedia('(prefers-color-scheme:dark)').matches;
 root.dataset.theme=dark?'light':'dark'};
"""


def _columns(values: list[float], *, title: str, unit: str, lo: float | None, hi: float | None,
             minimum: float | None = None, colors: list[int] | None = None, labels: list[str] | None = None,
             decimals: int = 0) -> str:
    """Column chart, one bar per plan day, with the target band (lo-hi) or minimum line drawn behind."""
    w, h, ml, mb, mt = 320, 170, 34, 20, 20
    top = max(max(values), hi or 0, minimum or 0) * 1.12
    pw, ph = w - ml - 6, h - mb - mt
    y = lambda v: mt + ph - v / top * ph  # noqa: E731
    out = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">']
    for frac in (0, .5, 1):
        v = top / 1.12 * frac
        out.append(f'<line x1="{ml}" x2="{w - 6}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="var(--grid)"/>'
                   f'<text x="{ml - 4}" y="{y(v) + 3:.1f}" text-anchor="end">{v:.0f}</text>')
    if lo is not None and hi is not None:
        out.append(f'<rect x="{ml}" y="{y(hi):.1f}" width="{pw}" height="{y(lo) - y(hi):.1f}" fill="var(--band)"/>'
                   f'<text x="{w - 8}" y="{mt - 7}" text-anchor="end">target {lo:g}-{hi:g}</text>')
    if minimum is not None:
        out.append(f'<line x1="{ml}" x2="{w - 6}" y1="{y(minimum):.1f}" y2="{y(minimum):.1f}" stroke="var(--ink2)" '
                   f'stroke-dasharray="4 3"/><text x="{w - 8}" y="{mt - 7}" text-anchor="end">dashed = min {minimum:g}</text>')
    n = len(values)
    step = pw / n
    bw = step * 0.58
    for i, v in enumerate(values):
        x = ml + i * step + (step - bw) / 2
        slot = (colors or [1] * n)[i]
        tip = f"Day {i + 1}: {v:.{decimals}f} {unit}" + (f" · {labels[i]}" if labels else "")
        out.append(f'<rect x="{x - 2:.1f}" y="{mt}" width="{bw + 4:.1f}" height="{ph}" fill="transparent" data-tip="{esc(tip)}"/>'
                   f'<rect x="{x:.1f}" y="{y(v):.1f}" width="{bw:.1f}" height="{y(0) - y(v):.1f}" rx="2" '
                   f'fill="var(--s{slot})" style="pointer-events:none"/>')
        if i % 2 == 0 or n <= 15:
            out.append(f'<text x="{x + bw / 2:.1f}" y="{h - 6}" text-anchor="middle">{i + 1}</text>')
    out.append("</svg>")
    return "".join(out)


def _hbars(rows: list[tuple[str, float, int]], total: float) -> str:
    """Ranked horizontal bars: (label, value, series slot)."""
    w, rh, ml = 420, 34, 120
    out = [f'<svg viewBox="0 0 {w} {rh * len(rows) + 6}" role="img" aria-label="Main dishes by GI value">']
    mx = max(v for _, v, _ in rows) or 1
    for i, (label, v, slot) in enumerate(rows):
        y0 = i * rh + 4
        bw = (w - ml - 70) * v / mx
        out.append(f'<text x="{ml - 8}" y="{y0 + 17}" text-anchor="end" style="fill:var(--ink)">{esc(label)}</text>'
                   f'<rect x="{ml}" y="{y0 + 4}" width="{max(bw, 2):.1f}" height="18" rx="3" fill="var(--s{slot})" '
                   f'data-tip="{esc(label)}: {v:g} of {total:g} meal slots ({v / total:.0%})"/>'
                   f'<text x="{ml + bw + 6:.1f}" y="{y0 + 17}" style="fill:var(--ink)">{v:g} ({v / total:.0%})</text>')
    out.append("</svg>")
    return "".join(out)


def _tile(value: str, label: str) -> str:
    return f'<div class="card tile"><b>{esc(value)}</b><span>{esc(label)}</span></div>'


def _legend(items: list[tuple[str, int]]) -> str:
    return '<div class="legend">' + "".join(f'<span><i style="background:var(--s{s})"></i>{esc(n)}</span>'
                                            for n, s in items) + "</div>"



def _today_panel(r: Roster, now: datetime, state_path: Path | None) -> str:
    """Live 'Today' card: plan day, each alert with its dish and sent/upcoming/missed status."""
    day = r.day_for(now.date())
    stat = {name: st for _, name, st in scheduler.status(r, now, state_path)}
    rows = []
    for name, cfg in r.targets["alerts"].items():
        st = stat.get(name, "")
        cls = ("sent" if st.startswith("sent") else "missed" if st == "MISSED"
               else "due" if st.startswith(("due", "partial")) else "upcoming")
        what = []
        if cfg.get("sugar_check"):
            what.append("🩸 sugar check: " + {"fasting": "fasting", "post_lunch": "2 h after lunch", "post_dinner": "2 h after dinner"}[cfg["sugar_check"]])
        if cfg.get("meal"):
            what.append(esc(day.meals[cfg["meal"]].name))
        if cfg.get("workout"):
            what.append("🏃 " + esc(day.type_info["workout"]))
        rows.append(f"<tr><td class='n c-time'>{esc(cfg['time'])}</td><td class='c-name'>{esc(name.replace('_', ' '))}</td>"
                    f"<td class='c-what'>{'<br>'.join(what)}</td><td class='c-st'><span class='st {cls}'>{esc(st)}</span></td></tr>")
    return (f"<section class='card' id='today'><div class='today-head'><h2 style='margin:0'>Today</h2>"
            f"<b>Day {day.day} of {r.cycle} · {esc(day.type_info['label'])}</b>"
            f"<span class='sub'>{now:%A %d %b %Y}, {now:%H:%M} IST · burn target ~{day.type_info['burn_kcal']} kcal</span></div>"
            f"<p class='sub' style='margin:6px 0 8px'>“{esc(day.motivation)}”</p>"
            f"<div class='scroll'><table class='stack today'><tr class='hd'><th class='n'>Time</th><th>Alert</th><th>Content</th><th>Status</th></tr>{''.join(rows)}</table></div>"
            f"<p class='sub'>Auto-refreshes every 15 minutes. Status comes from what the server has actually sent.</p></section>")

def _sugar_panel(r: Roster, now: datetime) -> str:
    """Last 14 days of readings logged from Telegram. Empty string (section hidden) when nothing was logged."""
    from . import sugarlog
    readings = sugarlog.read()
    if not readings:
        return ""
    chip = {"in_range": "Low", "below_target": "Medium", "high": "Medium", "low": "High", "very_high": "High"}
    rows = []
    for d, per in sugarlog.daily_table(readings, now.date(), 14)[::-1]:
        if not per:
            continue
        cells = "".join(
            f"<td>{'<span class=\"chip ' + chip[per[k].status] + '\">' + str(per[k].mg_dl) + '</span>' if k in per else '-'}</td>"
            for k in sugarlog.CHECKS)
        rows.append(f"<tr><td>{d:%a %d %b}</td>{cells}</tr>")
    recent = sugarlog.last_days(readings, now.date(), 14)
    ok = sum(1 for x in recent if x.status == "in_range")
    head = "".join(f"<th>{esc(sugarlog.CHECK_LABEL[k])}</th>" for k in sugarlog.CHECKS)
    return (f"<section class='card' id='sugar'><h2>Sugar log</h2><div class='sub'>Readings sent to the Telegram bot, last 14 days: "
            f"{ok} of {len(recent)} in range. Green in range, amber high or below target, red low or very high.</div>"
            f"<div class='scroll'><table><tr><th>Day</th>{head}</tr>{''.join(rows)}</table></div></section>")


def build_report(r: Roster, out: Path, now: datetime | None = None, state_path: Path | None = None) -> Path:
    tz = ZoneInfo(r.targets.get("timezone", "Asia/Kolkata"))
    now = (now or datetime.now(tz)).astimezone(tz)
    t = r.targets["nutrition"]
    errs = validate(r)
    totals = [day_totals(d) for d in r.days]
    avg = lambda k: sum(x[k] for x in totals) / len(totals)  # noqa: E731
    in_band = sum(1 for d, x in zip(r.days, totals)
                  if t["kcal"][0] <= x["kcal"] <= t["kcal"][1] and t["carbs_g"][0] <= x["carbs_g"] <= t["carbs_g"][1]
                  and x["protein_g"] >= t["protein_g_min"] and x["fibre_g"] >= t["fibre_g_min"])
    meals = [f for d in r.days for f in d.meals.values()]
    cw_gi = sum(f.gi * f.carbs_g for f in meals) / sum(f.carbs_g for f in meals)
    type_slot = [TYPE_SLOT[d.type] for d in r.days]
    type_lbl = [d.type_info["label"] for d in r.days]

    badge = ('<span class="badge">✔ All 15 days within targets</span>' if not errs
             else f'<span class="badge bad">✖ {len(errs)} problem(s): see console / run validate</span>')
    tiles = "".join([
        _tile(f"{in_band}/{len(r.days)}", "days meeting every target"),
        _tile(f"{avg('kcal'):.0f}", f"avg kcal/day (target {t['kcal'][0]}-{t['kcal'][1]})"),
        _tile(f"{avg('carbs_g'):.0f} g", f"avg carbs/day (target {t['carbs_g'][0]}-{t['carbs_g'][1]})"),
        _tile(f"{avg('protein_g'):.0f} g", f"avg protein/day (min {t['protein_g_min']})"),
        _tile(f"{avg('fibre_g'):.0f} g", f"avg fibre/day (min {t['fibre_g_min']})"),
        _tile(f"{cw_gi:.0f}", "carb-weighted GI of main dishes (low ≤ 55)"),
        _tile(str(len(r.foods)), "dishes in the catalogue"),
    ])

    charts = "".join(
        f'<div class="card"><h2>{ttl}</h2><div class="sub">{sub}</div>{svg}</div>' for ttl, sub, svg in [
            ("Calories per day", "kcal, shaded band = target",
             _columns([x["kcal"] for x in totals], title="Calories per day", unit="kcal", lo=t["kcal"][0], hi=t["kcal"][1])),
            ("Carbohydrates per day", "grams, shaded band = target",
             _columns([x["carbs_g"] for x in totals], title="Carbs per day", unit="g", lo=t["carbs_g"][0], hi=t["carbs_g"][1], decimals=0)),
            ("Protein per day", "grams, dashed line = minimum",
             _columns([x["protein_g"] for x in totals], title="Protein per day", unit="g", lo=None, hi=None, minimum=t["protein_g_min"], decimals=1)),
            ("Fibre per day", "grams, dashed line = minimum",
             _columns([x["fibre_g"] for x in totals], title="Fibre per day", unit="g", lo=None, hi=None, minimum=t["fibre_g_min"], decimals=1)),
        ])

    burn = _columns([d.type_info["burn_kcal"] for d in r.days], title="Calories to burn per day", unit="kcal",
                    lo=None, hi=None, colors=type_slot, labels=type_lbl)
    burn_legend = _legend([(v["label"], TYPE_SLOT[k]) for k, v in r.plan["day_types"].items()])

    bins = [("GI 10-29", 0, 29), ("GI 30-39", 30, 39), ("GI 40-49", 40, 49), ("GI 50-55", 50, 55), ("GI 56-69 (Medium)", 56, 69),
            ("GI 70+ (High)", 70, 999)]
    gi_rows = [(lbl, float(sum(1 for f in meals if lo <= f.gi <= hi)), 1) for lbl, lo, hi in bins]
    n_low = sum(1 for f in meals if f.gi_band == "Low")
    gi_note = f"{n_low} of {len(meals)} meal slots are Low GI (≤ 55)" + ("" if n_low == len(meals) else f", {len(meals) - n_low} are not")

    # Day explorer (table view for all charts)
    days_html = []
    for d, x in zip(r.days, totals):
        rows = []
        for s in SLOTS:
            f = d.meals[s]
            bk = d.backups.get(s, {})
            rows.append(
                f"<tr><td class='c-slot'>{esc(SLOT_LABELS[s])}</td><td class='c-dish'>{esc(f.name)}</td>"
                f'<td class="c-gi"><span class="chip {f.gi_band}">GI {f.gi} {f.gi_band}</span></td>'
                f'<td class="n c-kcal" data-l="kcal">{f.kcal:.0f}</td><td class="n c-pro" data-l="Protein g">{f.protein_g:g}</td>'
                f'<td class="n c-carb" data-l="Carbs g">{f.carbs_g:g}</td>'
                f"<td class='c-bk'>{'<br>'.join('<b class=bl>' + BACKUP_KINDS[k].split(' ', 1)[0] + '</b> ' + esc(bk[k].name) for k in BACKUP_KINDS if k in bk) if bk else '—'}</td></tr>")
        days_html.append(
            f"<details{' open' if d.day == 1 else ''}><summary>Day {d.day} · {esc(d.type_info['label'])}"
            f"<small>{x['kcal']:.0f} kcal · P {x['protein_g']:.0f} g · C {x['carbs_g']:.0f} g · fibre {x['fibre_g']:.0f} g · "
            f"burn ~{d.type_info['burn_kcal']} kcal</small></summary><div class='scroll'><table class='stack exp'><tr class='hd'><th>Slot</th><th>Main dish</th><th>GI</th>"
            f"<th class='n'>kcal</th><th class='n'>Protein</th><th class='n'>Carbs</th><th>Backups B1 outside · B2 milk · B3 nut salad · B4 fresh veg</th></tr>"
            f"{''.join(rows)}</table><p class='sub'>Workout: {esc(d.type_info['workout'])}. “{esc(d.motivation)}”</p></div></details>")

    groc = monthly_list(r, 30)
    grows = "".join(f"<tr><td class='c-cat'>{esc(g['category'])}</td><td class='c-item'>{esc(g['item'])}</td>"
                    f"<td class='n' data-l='Qty (30 d)'>{g['plan_qty']:g} {esc(g['unit'])}</td>"
                    f"<td class='n' data-l='Pack'>{g['pack']:g}</td><td class='n' data-l='Packs to order'><b>{g['packs_plan']}</b></td>"
                    f"<td class='n' data-l='Backup qty'>{g['backup_qty']:g}</td>"
                    f"<td class='n' data-l='Packs incl. backups'>{g['packs_with_backup']}</td></tr>" for g in groc)

    day1 = r.start_date()
    previews = "".join(
        f"<details><summary>{esc(cfg['time'])} · {esc(name.replace('_', ' '))}</summary>"
        f"<pre>{esc(messages.compose(r, day1, name).body)}</pre></details>"
        for name, cfg in r.targets["alerts"].items())

    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="900"><title>Diet Roster</title><style>{CSS}</style></head><body>
<header><div><h1>Diet roster results</h1><div class="sub">15-day vegetarian diabetic plan · generated {now:%d %b %Y %H:%M} IST ·
Day 1 = {day1:%d %b %Y} · approximate values, not medical advice</div></div><div>{badge} <button id="theme" type="button">Light / dark</button></div></header>
<main>
{_today_panel(r, now, state_path)}
{_sugar_panel(r, now)}
<section class="tiles">{tiles}</section>
<section id="targets"><h2>Daily targets vs plan</h2><div class="sub">One bar per plan day (1-15). Hover a bar for the value.</div>
<div class="grid" style="margin-top:8px">{charts}</div></section>
<section class="grid">
<div class="card"><h2>Calories to burn per day</h2><div class="sub">Workout target, coloured by day type</div>{burn}{burn_legend}</div>
<div class="card"><h2>Glycemic index spread of main dishes</h2><div class="sub">{gi_note}</div>{_hbars(gi_rows, len(meals))}
<div class="sub">Low ≤ 55 · Medium 56-69 · High ≥ 70. Counts are meal slots across the 15 days.</div></div></section>
<section class="card" id="explorer"><h2>Day explorer</h2><div class="sub">Every dish with GI, kcal, protein, carbs and its four backups. This is the data behind the charts.</div>{''.join(days_html)}</section>
<section class="card" id="grocery"><h2>Monthly grocery list (30 days)</h2><div class="sub">Main dishes ×2 cycles; backup buffer = cook each home-made backup once.</div>
<div class="scroll"><table class="stack groc"><tr class="hd"><th>Category</th><th>Item</th><th class="n">Qty (30 d)</th><th class="n">Pack</th><th class="n">Packs</th><th class="n">Backup qty</th><th class="n">Packs incl. backups</th></tr>{grows}</table></div></section>
<section class="card" id="alerts"><h2>Alert preview: Day 1</h2><div class="sub">What the 8 daily alerts would say. Nothing is sent by this report.</div>{previews}</section>
</main><div id="tip"></div><script>{JS}</script></body></html>"""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(page, encoding="utf-8")
    for attempt in range(8):  # atomic swap; retry because Windows antivirus can briefly lock files
        try:
            os.replace(tmp, out)
            break
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(0.05 * (attempt + 1))
    return out
