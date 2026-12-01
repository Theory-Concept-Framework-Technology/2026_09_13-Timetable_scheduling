"""Deterministic weekly vegetarian meal plan generator."""

from __future__ import annotations

import hashlib
from typing import Dict, List
from uuid import uuid4

from ..config import MEAL_DAYS, MEAL_DEFAULT_TIMES, MEAL_TYPES
from ..models import MealPlan, MealSlot, Recipe
from ..providers.themealdb import CombinedRecipeService
from ..providers.usda_fdc import USDANutritionService


class PlanGenerator:
    def __init__(self) -> None:
        self.recipes = CombinedRecipeService()
        self.nutrition = USDANutritionService()

    def _pool_for_type(self, meal_type: str) -> List[Recipe]:
        pool = self.recipes.recipes_for_meal_type(meal_type)
        if pool:
            return sorted(pool, key=lambda r: r.id)
        return sorted(self.recipes.local.all_recipes(), key=lambda r: r.id)

    def _pick_recipe(self, meal_type: str, day_index: int, used: Dict[str, int]) -> Recipe:
        pool = self._pool_for_type(meal_type)
        if not pool:
            raise ValueError("No recipes available for meal plan generation")
        seed = f"{meal_type}:{day_index}"
        digest = int(hashlib.sha256(seed.encode()).hexdigest(), 16)
        for offset in range(len(pool)):
            candidate = pool[(digest + offset) % len(pool)]
            uses = used.get(candidate.id, 0)
            if uses < 2:
                used[candidate.id] = uses + 1
                return candidate
        candidate = pool[day_index % len(pool)]
        used[candidate.id] = used.get(candidate.id, 0) + 1
        return candidate

    def _recipe_to_slot(self, day: str, meal_type: str, recipe: Recipe) -> MealSlot:
        enriched = self.nutrition.enrich_recipe(recipe.model_copy(deep=True))
        n = enriched.nutrition
        return MealSlot(
            day=day,
            meal_type=meal_type,
            recipe_id=enriched.id,
            name=enriched.name,
            image=enriched.image,
            serving_size=1.0,
            meal_time=MEAL_DEFAULT_TIMES.get(meal_type, ""),
            calories=n.calories,
            protein_g=n.protein_g,
            carbohydrates_g=n.carbohydrates_g,
            fat_g=n.fat_g,
            nutrition_source=n.source,
        )

    def generate(self, week_label: str = "This week") -> MealPlan:
        used: Dict[str, int] = {}
        slots: List[MealSlot] = []
        for day_index, day in enumerate(MEAL_DAYS):
            for meal_type in MEAL_TYPES:
                recipe = self._pick_recipe(meal_type, day_index, used)
                slots.append(self._recipe_to_slot(day, meal_type, recipe))
        return MealPlan(id=str(uuid4()), week_label=week_label, slots=slots)
