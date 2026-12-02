"""Monthly grocery list: sum ingredient quantities over the plan, scale to N days, round up to packs."""
from __future__ import annotations

import math
from collections import defaultdict

from .model import BACKUP_SLOTS, SLOTS, Roster


def cycle_quantities(r: Roster) -> tuple[dict[str, float], dict[str, set[str]]]:
    """Ingredient totals for one full cycle of primary dishes, and which dishes use each."""
    qty: dict[str, float] = defaultdict(float)
    used: dict[str, set[str]] = defaultdict(set)
    for d in r.days:
        for s in SLOTS:
            f = d.meals[s]
            for ing, q in f.ingredients.items():
                qty[ing] += q
                used[ing].add(f.name.split(" (")[0])
    return qty, used


def backup_buffer(r: Roster) -> dict[str, float]:
    """Quantities to cook every distinct home-made backup once (a one-off pantry buffer)."""
    seen = {f.id: f for d in r.days for s in BACKUP_SLOTS for f in d.backups[s].values() if f.kind != "outside"}
    qty: dict[str, float] = defaultdict(float)
    for f in seen.values():
        for ing, q in f.ingredients.items():
            qty[ing] += q
    return qty


def monthly_list(r: Roster, days: int = 30) -> list[dict]:
    factor = days / len(r.days)
    qty, used = cycle_quantities(r)
    buf = backup_buffer(r)
    rows = []
    for ing_id in sorted(set(qty) | set(buf), key=lambda i: (r.ingredients[i].category, r.ingredients[i].name)):
        ing = r.ingredients[ing_id]
        need = qty.get(ing_id, 0.0) * factor
        extra = buf.get(ing_id, 0.0)
        rows.append({
            "id": ing_id, "category": ing.category, "item": ing.name, "unit": ing.unit,
            "plan_qty": round(need, 1), "backup_qty": round(extra, 1), "pack": ing.pack,
            "packs_plan": math.ceil(need / ing.pack - 1e-9) if need else 0,
            "packs_with_backup": math.ceil((need + extra) / ing.pack - 1e-9) if need + extra else 0,
            "used_in": ", ".join(sorted(used.get(ing_id, []))) or "backups only",
        })
    return rows
