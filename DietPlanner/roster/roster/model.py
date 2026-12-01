"""Load the YAML data, resolve each day's dishes and backups."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

DATA_DIR = Path(os.environ.get("ROSTER_DATA_DIR", Path(__file__).parent / "data"))

SLOTS = ["early", "breakfast", "mid_morning", "lunch", "snack", "dinner", "bedtime"]
SLOT_LABELS = {"early": "Early morning", "breakfast": "Breakfast", "mid_morning": "Mid-morning",
               "lunch": "Lunch", "snack": "Evening snack", "dinner": "Dinner", "bedtime": "Bedtime"}
BACKUP_SLOTS = ["breakfast", "mid_morning", "lunch", "snack", "dinner"]
BACKUP_KINDS = {"outside": "B1 Outside", "milk": "B2 Milk-based", "nut_salad": "B3 Nut salad",
                "fresh_veg": "B4 Fresh veg"}


class Food(BaseModel):
    id: str = ""
    name: str
    slots: list[str]
    kind: str = "primary"
    cuisine: str = ""
    carb_base: str = ""
    kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float
    fibre_g: float
    gi: int
    prep_min: int = 0
    ingredients: dict[str, float] = Field(default_factory=dict)
    note: str = ""
    ask: str = ""

    @property
    def gi_band(self) -> str:
        return "Low" if self.gi <= 55 else "Medium" if self.gi <= 69 else "High"

    def short(self) -> str:
        return f"{self.name} (GI {self.gi} {self.gi_band}, {self.kcal:.0f} kcal, P {self.protein_g:g} g, C {self.carbs_g:g} g)"


class Ingredient(BaseModel):
    id: str = ""
    name: str
    unit: str
    category: str
    pack: float


@dataclass
class Day:
    day: int
    type: str
    meals: dict[str, Food]
    backups: dict[str, dict[str, Food]]          # slot -> kind -> food
    motivation: str
    do: list[str]
    avoid: list[str]
    type_info: dict = field(default_factory=dict)

    def total(self, attr: str) -> float:
        return round(sum(getattr(f, attr) for f in self.meals.values()), 1)


@dataclass
class Roster:
    foods: dict[str, Food]
    ingredients: dict[str, Ingredient]
    targets: dict
    plan: dict
    days: list[Day]

    @property
    def cycle(self) -> int:
        return int(self.targets.get("cycle_days", len(self.days)))

    def start_date(self) -> date:
        env = os.environ.get("ROSTER_START_DATE")
        return date.fromisoformat(env) if env else _as_date(self.targets["start_date"])

    def day_index(self, on: date) -> int:
        """1-based day in the cycle; wraps every `cycle` days, also before the start date."""
        return (on - self.start_date()).days % self.cycle + 1

    def day_for(self, on: date) -> Day:
        return self.days[self.day_index(on) - 1]


def _as_date(v) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v))


def _yaml(name: str, data_dir: Path) -> dict:
    with open(data_dir / name, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def pick_backups(primary: Food, slot: str, day_no: int, foods: dict[str, Food], max_ratio: float,
                 pinned: dict[str, str] | None = None) -> dict[str, Food]:
    """For each backup kind, choose a dish for this slot whose carbs <= primary carbs × max_ratio.
    Candidates rotate by day so the same backup doesn't repeat every day."""
    out = {}
    for kind in BACKUP_KINDS:
        if pinned and kind in pinned:
            out[kind] = foods[pinned[kind]]
            continue
        ok = sorted((f for f in foods.values()
                     if f.kind == kind and slot in f.slots and f.carbs_g <= primary.carbs_g * max_ratio),
                    key=lambda f: f.id)
        if ok:
            out[kind] = ok[day_no % len(ok)]
    return out


def _rotate(pool: list[str], day_no: int, n: int = 3) -> list[str]:
    start = ((day_no - 1) * n) % len(pool)
    return [pool[(start + i) % len(pool)] for i in range(n)]


@lru_cache(maxsize=4)
def load(data_dir: str | None = None) -> Roster:
    d = Path(data_dir) if data_dir else DATA_DIR
    foods = {k: Food(id=k, **v) for k, v in _yaml("foods.yaml", d).items()}
    ingredients = {k: Ingredient(id=k, **v) for k, v in _yaml("ingredients.yaml", d).items()}
    targets = _yaml("targets.yaml", d)
    plan = _yaml("plan.yaml", d)
    ratio = float(targets.get("backup_max_carb_ratio", 1.1))
    days = []
    for raw in plan["days"]:
        n = int(raw["day"])
        meals = {s: foods[raw[s]] for s in SLOTS}
        pins = raw.get("backups", {})
        backups = {s: pick_backups(meals[s], s, n, foods, ratio, pins.get(s)) for s in BACKUP_SLOTS}
        days.append(Day(n, raw["type"], meals, backups, raw["motivation"],
                        _rotate(plan["do_pool"], n), _rotate(plan["avoid_pool"], n),
                        plan["day_types"][raw["type"]]))
    return Roster(foods, ingredients, targets, plan, days)
