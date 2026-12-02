# Reusable prompt: diabetic vegetarian meal roster

Paste the block below into Claude or any other AI. Fill in the `[brackets]` first. The second block asks the AI to return changes in this project's YAML format, so `python -m roster validate` can check them.

---

## Prompt 1: generate or refresh the plan

```
You are a clinical-nutrition-aware meal planner. Create a meal roster for an adult Indian male with
type 2 diabetes who checks blood sugar at least 3 times a day (fasting, 2 h after lunch, 2 h after dinner).

Person: age [__], weight [__] kg, height [__] cm, activity [sedentary/light], medicines [__].
Diet rules:
- Strictly vegetarian. NO egg, meat, fish or gelatin.
- Mix North and South Indian dishes. Every dish must be easy for an untrained male cook (≤ 30 min,
  basic tools, no special techniques). Mention any overnight soaking/sprouting needed.
- Mostly low-glycemic-index foods. Show GI value and band (Low ≤55 / Medium 56-69 / High ≥70) per dish.

Duration and structure:
- 15 days. Slots per day: early morning, breakfast, mid-morning, lunch, evening snack, dinner, bedtime.
- For each dish give: portion, kcal, protein g, carbohydrate g, fibre g, GI.
- Daily totals must hit: [1550-1800] kcal, carbs [180-210] g, protein ≥ [65] g, fibre ≥ [30] g.
  Show the daily total row and confirm each target is met.

Backups, in the SAME roster table as extra columns for breakfast, mid-morning, lunch, snack, dinner:
- Backup 1: diabetes-friendly food available outside (restaurant/tiffin/stall), with what to ask for.
- Backup 2: easy dishes using milk, curd or paneer.
- Backup 3: salads/meals built on nuts and sprouts.
- Backup 4: meals with fresh vegetables such as asparagus, lettuce, broccoli, zucchini.
- A backup must not have more carbohydrate than the main dish (+10% at most).

Alternate-day routine:
- Alternate "millet/roti days" (brisk walk ~40 min) and "rice-light days" (¾ cup brown/parboiled rice,
  bodyweight strength + yoga), with an active-rest day each week. Give calories to burn each day
  and explain the logic in plain words.

Daily message row (one per day): one motivational line, 3 "Do" and 3 "Avoid" items, today's workout,
and the sugar-check times. Include a 10-minute walk after lunch and dinner.

Also produce:
1. A sugar log table for 30 days (fasting / 2 h post-lunch / 2 h post-dinner / workout done / notes)
   with target ranges (fasting 80-130 mg/dL, post-meal < 180, low < 70).
2. A grocery list for one month: sum every ingredient over the plan, scale 15 days → 30 days,
   group by category, give quantity, unit and number of standard online packs to order.

Safety: state that values are approximate, the plan must be reviewed by the person's doctor (especially
with insulin or sulfonylureas), the 15-g rule for low sugar, and not to exercise below 100 or above 250 mg/dL.

Output: editable tables (Markdown or CSV per sheet: Roster, Messages & Workout, Sugar Log, Grocery,
Food Reference) that I can paste into Excel and convert to PDF.
```

## Prompt 2: extend this project's data files

```
I maintain the plan as YAML. Return ONLY YAML in these formats, no prose.

foods.yaml entry:
<id>: {name: "...", slots: [breakfast|mid_morning|lunch|snack|dinner|early|bedtime], kind: primary|outside|milk|nut_salad|fresh_veg,
       cuisine: north|south|pan, carb_base: roti|millet|rice (lunch only), kcal: n, protein_g: n, carbs_g: n, fat_g: n,
       fibre_g: n, gi: n, prep_min: n, ingredients: {<ingredient_id>: qty_per_serving}, note: "...", ask: "... (outside only)"}

plan.yaml day:
- {day: n, type: millet_roti|rice_light|active_rest, early: <id>, breakfast: <id>, mid_morning: <id>, lunch: <id>,
   snack: <id>, dinner: <id>, bedtime: <id>, motivation: "..."}

Rules: vegetarian, no egg; daily totals within kcal 1550-1800, carbs 180-210 g, protein ≥ 65 g, fibre ≥ 30 g;
rice_light days need a lunch with carb_base: rice, millet_roti days must not.
Use only these ingredient ids (or list new ones with unit, category, pack size): [paste ingredients.yaml keys]

Task: [e.g. "add 5 new South-Indian breakfasts and a Day 16-30 second cycle"].
```

After pasting the AI's output into `roster/roster/data/*.yaml`, run `python -m roster validate`. It reports any day or dish that breaks the rules.
