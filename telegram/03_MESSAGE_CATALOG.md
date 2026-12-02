# 03 · Message catalogue: every notification, with its picture

All pictures here are **drawn by the real code** for plan Day 2 (a rice-light day) with `python scripts/make_telegram_samples.py`;
the trend and Today images use **sample data** and are marked so. Cards are 1080 px wide, PNG, portrait, 150-350 KB (limit 10 MB).
Phones show them about 360 px wide, so body text is never smaller than 27 px.

Colour is never the only signal: every zone and chip also carries its word (LOW, TARGET, HIGH, SENT, MISSED...), and the sugar
trend uses a different **marker shape** per check (circle, square, triangle). The three accent colours (blue, orange, aqua) are one
per day type and were checked for colour-blind separation.

## Summary

| # | Card | When | Reply expected? | Source in code |
|---|---|---|---|---|
| 1 | [Day card](#1-day-card) | 06:30 | **Yes: fasting sugar** | `cards.day_card` |
| 2 | [Meal card](#2-meal-card) | 07:45, 11:00, 13:00, 20:00 | No | `cards.meal_card` |
| 3 | [Sugar-check card](#3-sugar-check-card) | 15:00 | **Yes: 2 h after lunch** | `cards.sugar_card` |
| 4 | [Workout + snack card](#4-workout-card) | 17:30 | No | `cards.workout_card` |
| 5 | [Night card](#5-night-card) | 22:00 | **Yes: 2 h after dinner** | `cards.night_card` |
| 6 | [Reading reply](#6-reading-reply-text) | after a reply or `/sugar` | n/a | `inbox.status_reply` |
| 7 | [Trend card](#7-trend-card) | Sunday 21:00 (if any readings) and `/week` | No | `cards.trend_card` |
| 8 | [Today board](#8-today-board) | `/today` | No | `cards.today_card` |
| 9 | [Grocery cards + Excel](#9-grocery-cards-and-the-excel-file) | 1st of the month 09:00 | No | `cards.grocery_pages`, `workbook.build` |

The **caption** under each card is the same text ntfy sends (title in bold). If the status page URL is set (`STATUS_URL`) each card
has an **Open status page** button. Sugar checks always notify; with `TELEGRAM_SILENT_MEALS=true` the meal cards arrive silently.

---

## 1. Day card
**06:30.** The one card that sets up the day: which plan day, the day type, today's workout and calories to burn, the fasting
gauge, three things to do and three to avoid. **Reply to it with your fasting reading.**
Data: `plan.yaml` (day, motivation, do/avoid pools), `targets.yaml` (`sugar.fasting`, workout per day type).

![Day card](samples/01_day_wake.png)

## 2. Meal card
**Breakfast, mid-morning, lunch, dinner.** (The 17:30 evening snack is on the workout card, below.) Dish name, GI chip (green = low, amber
= medium, red = high), minutes to make, bars showing the meal's share of the day's calories, protein and carbs, the four
**backups** (B1 eating out, B2 milk-based, B3 nut salad, B4 fresh vegetables) and, at lunch and dinner, the 10-minute-walk
reminder. Data: `foods.yaml`, backups chosen by the carb-safe rule in `model.pick_backups`.

![Lunch](samples/04_meal_lunch.png)

Other meal cards: [breakfast](samples/02_meal_breakfast.png), [mid-morning](samples/03_meal_mid_morning.png),
[dinner](samples/07_meal_dinner.png).

## 3. Sugar-check card
**15:00.** Gauge with the zones (LOW, TARGET, HIGH), the target, a clear "reply to this message" box and the low-sugar rule.
Data: `targets.yaml` `sugar:` (`hypo_below`, `post_meal_max`, `no_exercise_above`).

![Sugar check](samples/05_sugar_post_lunch_check.png)

## 4. Workout card
**17:30.** The evening snack (with GI and macros), the workout, a ring for the calories-to-burn target, why this workout, and the go/no-go limits (skip below 100 or above 250 mg/dL).

![Workout](samples/06_workout_snack_workout.png)

## 5. Night card
**22:00.** Post-dinner sugar check (**reply with the number**), the bedtime item, **tomorrow's three meals**, and a checklist of
what to soak or sprout tonight (taken from the dishes' notes).

![Night](samples/08_night_night_check.png)

## 6. Reading reply (text)
Sent as a **reply to the person's message**. Wording by status (ranges from `targets.yaml`):

| Status | Reply |
|---|---|
| in range | ✅ **112 mg/dL** logged (2 h after lunch): in range. Well done. |
| below target (fasting 70-79) | ℹ️ logged: a little under the 80 target but not low. Eat on schedule. |
| high | ⚠️ logged: above target. One reading is information, not a failure; keep to the plan, walk 10 minutes, tell your doctor if it keeps happening. |
| **low** (< 70) | 🔴 **LOW.** the 15 g rule from `targets.yaml` (take 15 g fast sugar, re-check in 15 minutes) |
| **very high** (> 250) | 🔴 **VERY HIGH.** the no-exercise rule and "seek medical help for repeated lows, readings above 300 or symptoms" |
| not a plausible number (< 20 or > 600) | asks to send it again; nothing is logged |
| `6.2` (mmol/L) or no number | usage hint; nothing is logged |

## 7. Trend card
Sunday 21:00 **only if readings were logged that week** (otherwise silent), and on demand with `/week`. A 7-day chart with the
fasting band, the after-meal limit and the low line, one marker shape per check, plus a day-by-day table with status chips and
"N of M readings in range". The image below uses **sample readings**.

![Trend](samples/20_trend_SAMPLE.png)

## 8. Today board
`/today`: the day's eight alerts with **SENT 13:00 / DUE NOW / UPCOMING / MISSED / PARTIAL** (partial = one channel still retrying).
Sample state shown.

![Today](samples/21_today_board_SAMPLE.png)

## 9. Grocery cards and the Excel file
**1st of the month, 09:00.** The 30-day grocery list as a **swipeable album** (about 5 pictures, packs to order including the
backup dishes) with the full workbook (roster, sugar log, grocery) attached as a document.

![Grocery page 1](samples/22_grocery_p1.png)

Pages: [1](samples/22_grocery_p1.png) · [2](samples/22_grocery_p2.png) · [3](samples/22_grocery_p3.png) ·
[4](samples/22_grocery_p4.png) · [5](samples/22_grocery_p5.png)

---

## Commands (type in the group)

| Command | Does |
|---|---|
| `/sugar 112` | logs 112 mg/dL, check type guessed by time of day (before 10:00 fasting, 10:00-17:00 after lunch, after 17:00 after dinner) |
| `/sugar 112 fasting` · `lunch` · `dinner` | logs with the type you give |
| `/today` | Today board |
| `/week` | Trend card |
| `/help` (or `/start`) | usage |

A bare number is accepted only as a **reply to a sugar-check card**, so a stray number in the chat is never logged by accident.

## Rich-message features used, and not used

| Used | Not used (and why) |
|---|---|
| Photo + HTML caption, albums, documents, reply-to threading, silent flag, inline link button | **Buttons/polls**: a button tap would wait for the next 5-minute check, which feels broken. You chose reply-based logging |
| Bold title, emoji in text | **Message editing** ("live" Today board): possible later; adds state to track |
| | Voice, stickers, GIFs, mini-apps: not needed |

## Limits that shape the cards (Telegram)

Caption ≤ 1024 characters after parsing, text ≤ 4096, photo ≤ 10 MB and width + height ≤ 10 000, an album ≤ 10 pictures, roughly
20 messages a minute to one group. The pipeline sends about 8 cards a day. Photos may be recompressed by Telegram. (Check against
`core.telegram.org/bots/api` if limits matter for a change.)
