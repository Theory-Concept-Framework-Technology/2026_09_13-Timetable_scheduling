"""Editable Excel workbook: README & Logic, Roster (with backups B1-B4), Messages & Workout, Sugar Log,
Grocery (month), Food Reference. Printable: landscape, fit to page width."""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .grocery import monthly_list
from .model import BACKUP_KINDS, SLOT_LABELS, SLOTS, Food, Roster

HEAD = PatternFill("solid", fgColor="1F5132")
HEAD_FONT = Font(bold=True, color="FFFFFF")
TOTAL = PatternFill("solid", fgColor="E8F3EA")
BAND = {"Low": "C6EFCE", "Medium": "FFEB9C", "High": "FFC7CE"}
THIN = Side(style="thin", color="D0D7D2")
WRAP = Alignment(wrap_text=True, vertical="top")


def _header(ws, headers: list[str], widths: list[int]):
    ws.append(headers)
    for i, c in enumerate(ws[1], start=1):
        c.fill, c.font = HEAD, HEAD_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = widths[i - 1]
    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 30


def _print(ws, title: str):
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:1"
    ws.oddHeader.center.text = title
    ws.oddFooter.right.text = "Page &P of &N"


def _cell(f: Food) -> str:
    s = f"{f.name}\nGI {f.gi} ({f.gi_band}) · {f.kcal:.0f} kcal · P {f.protein_g:g} g · C {f.carbs_g:g} g"
    return s + (f"\nAsk: {f.ask}" if f.ask else "")


def _readme(wb: Workbook, r: Roster):
    ws = wb.active
    ws.title = "README & Logic"
    t, n = r.targets, r.targets["nutrition"]
    rows = [
        ("15-day vegetarian (no egg) diabetic meal roster", ""),
        ("Start date (Day 1)", r.start_date().isoformat()),
        ("", ""),
        ("DAILY TARGETS", ""),
        ("Calories", f"{n['kcal'][0]}-{n['kcal'][1]} kcal"),
        ("Carbohydrates", f"{n['carbs_g'][0]}-{n['carbs_g'][1]} g (mostly low-GI; fibre included)"),
        ("Protein", f"≥ {n['protein_g_min']} g (dal, paneer, curd, soya, chana, sprouts, milk, nuts)"),
        ("Fibre", f"≥ {n['fibre_g_min']} g"),
        ("Sugar targets", f"Fasting {t['sugar']['fasting'][0]}-{t['sugar']['fasting'][1]} mg/dL · 2 h after meals < {t['sugar']['post_meal_max']} · low < {t['sugar']['hypo_below']}"),
        ("", ""),
        ("ALTERNATE-DAY LOGIC", ""),
    ]
    rows += [(v["label"], f"{v['workout']} (~{v['burn_kcal']} kcal). {v['logic']}") for v in r.plan["day_types"].values()]
    rows += [("Every day", r.plan["daily_must"]),
             ("Why rotate?", "Switching carb sources (millet/roti vs a small rice portion) and training types (cardio vs strength) "
                             "keeps sugar responses steady, uses different muscles and avoids boredom, so the plan is easier to stick to."),
             ("", ""), ("GLYCEMIC INDEX (GI)", ""),
             ("Low ≤ 55", "Preferred: slow sugar rise"), ("Medium 56-69", "Fine in small portions with protein/fibre"),
             ("High ≥ 70", "Avoid or keep very small"), ("", ""),
             ("BACKUPS (same Roster row)", ""),
             ("B1 Outside", "Diabetes-friendly options when eating out, with what to ask for"),
             ("B2 Milk-based", "Easy dishes using milk, curd or paneer"),
             ("B3 Nut salad", "Salads/meals built on nuts and sprouts"),
             ("B4 Fresh veg", "Broccoli, zucchini, asparagus, lettuce based meals"),
             ("Backup rule", f"A backup never has more carbs than the main dish +{round((t['backup_max_carb_ratio'] - 1) * 100)}%. "
                             "Salad backups are lighter, so add 1 phulka if you are still hungry."),
             ("", ""), ("SAFETY", "")]
    rows += [("•", s) for s in t["safety"]]
    rows += [("", ""), ("HOW TO EDIT", "Change a dish name or numbers in the Roster sheet; day totals recalculate. "
                                        "To regenerate everything (grocery, alerts), edit roster/data/*.yaml and run: python -m roster build-xlsx")]
    for a, b in rows:
        ws.append([a, b])
        if a.isupper() or ws.max_row == 1:
            ws.cell(ws.max_row, 1).font = Font(bold=True, size=13 if ws.max_row == 1 else 11, color="1F5132")
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 30, 110
    for row in ws.iter_rows():
        for c in row:
            c.alignment = WRAP
    _print(ws, "README & Logic")


def _roster(wb: Workbook, r: Roster):
    ws = wb.create_sheet("Roster")
    n = r.targets["nutrition"]
    headers = ["Day", "Day type", "Slot", "Main dish", "GI", "GI band", "kcal", "Protein g", "Carbs g", "Fibre g",
               "Prep min"] + list(BACKUP_KINDS.values())
    _header(ws, headers, [6, 14, 13, 42, 6, 9, 8, 9, 9, 8, 7, 38, 38, 38, 38])
    for d in r.days:
        first = ws.max_row + 1
        for s in SLOTS:
            f = d.meals[s]
            b = d.backups.get(s, {})
            ws.append([d.day, d.type_info["label"], SLOT_LABELS[s], f.name, f.gi, f.gi_band, f.kcal, f.protein_g,
                       f.carbs_g, f.fibre_g, f.prep_min] + [_cell(b[k]) if k in b else "" for k in BACKUP_KINDS])
            ws.cell(ws.max_row, 6).fill = PatternFill("solid", fgColor=BAND[f.gi_band])
        last = ws.max_row
        ws.append([d.day, "", "DAY TOTAL", "Target check →",
                   None, None] + [f"=SUM({get_column_letter(c)}{first}:{get_column_letter(c)}{last})" for c in range(7, 11)] +
                  [None, f'=IF(AND(G{last + 1}>={n["kcal"][0]},G{last + 1}<={n["kcal"][1]}),"kcal OK","kcal CHECK")',
                   f'=IF(H{last + 1}>={n["protein_g_min"]},"protein OK","protein LOW")',
                   f'=IF(AND(I{last + 1}>={n["carbs_g"][0]},I{last + 1}<={n["carbs_g"][1]}),"carbs OK","carbs CHECK")',
                   f'=IF(J{last + 1}>={n["fibre_g_min"]},"fibre OK","fibre LOW")'])
        for c in ws[ws.max_row]:
            c.fill, c.font = TOTAL, Font(bold=True)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment, c.border = WRAP, Border(bottom=THIN)
    red = PatternFill("solid", fgColor="FFC7CE")
    ws.conditional_formatting.add(f"L2:O{ws.max_row}", FormulaRule(formula=['ISNUMBER(SEARCH("CHECK",L2))'], fill=red))
    ws.conditional_formatting.add(f"L2:O{ws.max_row}", FormulaRule(formula=['ISNUMBER(SEARCH("LOW",L2))'], fill=red))
    ws.auto_filter.ref = f"A1:O{ws.max_row}"
    _print(ws, "15-day roster with backups")


def _messages(wb: Workbook, r: Roster):
    ws = wb.create_sheet("Messages & Workout")
    alerts = r.targets["alerts"]
    checks = ", ".join(f"{a['time']} {a['sugar_check'].replace('_', '-')}" for a in alerts.values() if a.get("sugar_check"))
    _header(ws, ["Day", "Day type", "Workout", "Burn kcal", "Why (logic)", "Motivation", "Do", "Avoid", "Sugar checks"],
            [6, 14, 34, 9, 44, 44, 40, 40, 30])
    for d in r.days:
        ws.append([d.day, d.type_info["label"], d.type_info["workout"] + "\n+ " + r.plan["daily_must"],
                   d.type_info["burn_kcal"], d.type_info["logic"], d.motivation,
                   "\n".join("✔ " + x for x in d.do), "\n".join("✘ " + x for x in d.avoid), checks])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment, c.border = WRAP, Border(bottom=THIN)
    _print(ws, "Daily messages & workout")


def _sugar_log(wb: Workbook, r: Roster, days: int = 30):
    ws = wb.create_sheet("Sugar Log")
    s = r.targets["sugar"]
    _header(ws, ["Date", "Plan day", "Fasting mg/dL", "2 h post-lunch", "2 h post-dinner", "Workout done?",
                 "Medicine taken?", "Notes"], [12, 9, 13, 14, 14, 13, 14, 40])
    start = r.start_date()
    for i in range(days):
        row = i + 2
        date_cell = start if i == 0 else f"=A{row - 1}+1"
        ws.append([date_cell, (i % r.cycle) + 1, None, None, None, None, None, None])
        ws.cell(row, 1).number_format = "dd-mmm-yy"
    last = days + 1
    yn = DataValidation(type="list", formula1='"Yes,No"', allow_blank=True)
    ws.add_data_validation(yn)
    yn.add(f"F2:G{last}")
    red, amber, green = (PatternFill("solid", fgColor=c) for c in ("FFC7CE", "FFEB9C", "C6EFCE"))
    ws.conditional_formatting.add(f"C2:E{last}", CellIsRule(operator="lessThan", formula=[str(s["hypo_below"])], fill=red))
    ws.conditional_formatting.add(f"C2:C{last}", CellIsRule(operator="between", formula=[str(s["fasting"][0]), str(s["fasting"][1])], fill=green))
    ws.conditional_formatting.add(f"C2:C{last}", CellIsRule(operator="greaterThan", formula=[str(s["fasting"][1])], fill=amber))
    ws.conditional_formatting.add(f"D2:E{last}", CellIsRule(operator="greaterThan", formula=[str(s["post_meal_max"])], fill=amber))
    ws.conditional_formatting.add(f"D2:E{last}", CellIsRule(operator="between", formula=[str(s["hypo_below"]), str(s["post_meal_max"])], fill=green))
    foot = last + 2
    ws.cell(foot, 1, "Average").font = Font(bold=True)
    for col in "CDE":
        ws[f"{col}{foot}"] = f'=IFERROR(AVERAGE({col}2:{col}{last}),"")'
        ws[f"{col}{foot}"].number_format = "0"
    ws.cell(foot + 1, 1, f"Colours: red < {s['hypo_below']} (low) · green in range · amber high "
                         f"(fasting > {s['fasting'][1]}, post-meal > {s['post_meal_max']})")
    _print(ws, "Sugar log")


def _grocery(wb: Workbook, r: Roster, days: int):
    ws = wb.create_sheet("Grocery (Month)")
    _header(ws, ["Category", "Item", "Unit", f"Qty for {days} days", "Pack size", "Packs to order",
                 "Backup buffer qty", "Packs incl. backups", "Ordered?", "Used in"],
            [18, 34, 6, 13, 9, 11, 13, 13, 10, 60])
    for g in monthly_list(r, days):
        ws.append([g["category"], g["item"], g["unit"], g["plan_qty"], g["pack"], None, g["backup_qty"], None, None,
                   g["used_in"]])
        i = ws.max_row
        ws[f"F{i}"] = f"=IF(D{i}=0,0,ROUNDUP(D{i}/E{i},0))"     # live: edit qty/pack and packs update
        ws[f"H{i}"] = f"=IF(D{i}+G{i}=0,0,ROUNDUP((D{i}+G{i})/E{i},0))"
    yn = DataValidation(type="list", formula1='"Yes,No"', allow_blank=True)
    ws.add_data_validation(yn)
    yn.add(f"I2:I{ws.max_row}")
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment, c.border = WRAP, Border(bottom=THIN)
    ws.auto_filter.ref = f"A1:J{ws.max_row}"
    ws.append([])
    ws.append(["", f"Quantities = main dishes over the 15-day cycle × {days / len(r.days):g}. "
                   "Backup buffer = enough to cook each home-made backup once. Spices/salt not listed are pantry staples."])
    _print(ws, f"Grocery list for {days} days")


def _foods(wb: Workbook, r: Roster):
    ws = wb.create_sheet("Food Reference")
    _header(ws, ["Id", "Dish", "Type", "Cuisine", "Slots", "GI", "GI band", "kcal", "Protein g", "Carbs g", "Fat g",
                 "Fibre g", "Prep min", "Ask / tip"], [20, 50, 12, 9, 22, 6, 9, 7, 9, 9, 7, 8, 8, 40])
    kind_label = {"primary": "Main", **{k: v.split(" ", 1)[0] for k, v in BACKUP_KINDS.items()}}
    for f in sorted(r.foods.values(), key=lambda f: (f.kind != "primary", f.kind, f.slots[0], f.name)):
        ws.append([f.id, f.name, kind_label.get(f.kind, f.kind), f.cuisine, ", ".join(f.slots), f.gi, f.gi_band,
                   f.kcal, f.protein_g, f.carbs_g, f.fat_g, f.fibre_g, f.prep_min or None, f.ask or f.note])
        ws.cell(ws.max_row, 7).fill = PatternFill("solid", fgColor=BAND[f.gi_band])
    ws.auto_filter.ref = f"A1:N{ws.max_row}"
    _print(ws, "Food reference")


def build(r: Roster, out: Path, grocery_days: int = 30) -> Path:
    wb = Workbook()
    _readme(wb, r)
    _roster(wb, r)
    _messages(wb, r)
    _sugar_log(wb, r, days=max(30, grocery_days))
    _grocery(wb, r, grocery_days)
    _foods(wb, r)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
