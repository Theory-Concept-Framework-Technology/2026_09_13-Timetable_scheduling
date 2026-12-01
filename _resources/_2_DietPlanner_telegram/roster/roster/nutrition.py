"""Per-day totals and validation against targets.yaml."""
from __future__ import annotations

import re

from .model import BACKUP_KINDS, BACKUP_SLOTS, SLOTS, Roster

# Same idea as NON_VEGETARIAN_TERMS in the original home-meal-planner config, plus egg variants.
NON_VEG_TERMS = ("chicken", "fish", "mutton", "lamb", "beef", "pork", "bacon", "ham", "sausage", "shrimp",
                 "prawn", "salmon", "tuna", "egg", "eggs", "omelette", "omelet", "seafood", "anchovy", "crab",
                 "lobster", "gelatin", "keema", "meat")
_NONVEG_RE = re.compile(r"\b(" + "|".join(NON_VEG_TERMS) + r")\b", re.I)


def day_totals(day) -> dict:
    return {k: day.total(a) for k, a in
            (("kcal", "kcal"), ("protein_g", "protein_g"), ("carbs_g", "carbs_g"), ("fat_g", "fat_g"),
             ("fibre_g", "fibre_g"))}


def validate(r: Roster) -> list[str]:
    """Return a list of human-readable problems (empty = all good)."""
    t = r.targets["nutrition"]
    ratio = float(r.targets.get("backup_max_carb_ratio", 1.1))
    errs: list[str] = []
    if len(r.days) != r.cycle:
        errs.append(f"plan has {len(r.days)} days, cycle_days is {r.cycle}")
    for d in r.days:
        tot = day_totals(d)
        lo, hi = t["kcal"]
        if not lo <= tot["kcal"] <= hi:
            errs.append(f"Day {d.day}: {tot['kcal']} kcal outside {lo}-{hi}")
        lo, hi = t["carbs_g"]
        if not lo <= tot["carbs_g"] <= hi:
            errs.append(f"Day {d.day}: carbs {tot['carbs_g']} g outside {lo}-{hi}")
        if tot["protein_g"] < t["protein_g_min"]:
            errs.append(f"Day {d.day}: protein {tot['protein_g']} g < {t['protein_g_min']}")
        if tot["fibre_g"] < t["fibre_g_min"]:
            errs.append(f"Day {d.day}: fibre {tot['fibre_g']} g < {t['fibre_g_min']}")
        if d.type == "rice_light" and d.meals["lunch"].carb_base != "rice":
            errs.append(f"Day {d.day}: rice-light day but lunch is not a rice meal")
        if d.type == "millet_roti" and d.meals["lunch"].carb_base == "rice":
            errs.append(f"Day {d.day}: millet/roti day but lunch is a rice meal")
        for s in BACKUP_SLOTS:
            missing = set(BACKUP_KINDS) - set(d.backups[s])
            if missing:
                errs.append(f"Day {d.day} {s}: no carb-safe backup for {sorted(missing)}")
            for kind, f in d.backups[s].items():
                if f.carbs_g > d.meals[s].carbs_g * ratio + 1e-9:
                    errs.append(f"Day {d.day} {s}: backup {f.id} has more carbs than allowed")
    for f in r.foods.values():
        if _NONVEG_RE.search(f.name) or any(_NONVEG_RE.search(i) for i in f.ingredients):
            errs.append(f"Non-vegetarian/egg term in {f.id}")
        for ing in f.ingredients:
            if ing not in r.ingredients:
                errs.append(f"{f.id}: unknown ingredient '{ing}'")
        if f.kind != "outside" and not f.ingredients:
            errs.append(f"{f.id}: home dish without ingredients (grocery would miss it)")
    for d in r.days:
        for s in SLOTS:
            if s not in d.meals[s].slots:
                errs.append(f"Day {d.day}: {d.meals[s].id} is not a {s} dish")
    return errs
