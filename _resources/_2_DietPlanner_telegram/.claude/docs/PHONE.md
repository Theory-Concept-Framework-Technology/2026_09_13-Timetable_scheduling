# What you see on your phone

Three things can reach your phone, and they look different:

| | What it is | Has a table? | Needs |
|---|---|---|---|
| **Alert message** (ntfy app) | A push notification at each alert time: title + a few lines of text | No: plain text lines | the free ntfy app, subscribed to your topic |
| **Status page** | A web page: today's schedule with sent/upcoming/missed, charts, every dish with backups, grocery list | **Yes** (shown as cards on a phone) | a way to open it (see "Opening the page on your phone") |
| **Monthly Excel file** | `diet_roster_YYYY-MM.xlsx` attached to a message on the 1st of each month | Yes (spreadsheet) | a spreadsheet app (Excel / Google Sheets) |

So: **you see the message on the phone straight away; the table lives in the page (or the Excel file)**. The notification itself
cannot show a table.

> What is real here: the message texts below are produced by the same code that sends them (plan Day 2, a rice-light day), and
> the screenshots are renderings of the real page at a 390 px phone width. What is *not* shown: the ntfy app's own screens, which
> I could not capture. How a notification looks (fonts, whether long text is collapsed until you pull it down, the sound) depends
> on your phone and the ntfy app version.

## 1. The alert messages

Each message has a **title** ("Day 2/15 · Rice-light day · Lunch"), a **body**, and a tag that ntfy shows as a small emoji icon
(🩸 sugar checks, 🏃 workout, 🥗 meals). Sugar-check alerts use **priority 4 (high)**, so ntfy treats them as more important than
meal alerts (priority 3) according to your phone's ntfy notification settings.

Every message is short: the longest of all 120 messages (15 days × 8 alerts) is **942 bytes**, far below ntfy's 4096-byte
limit, so they always arrive as a normal message and not as an attachment.

Today's eight alerts for Day 2:

### 06:30 · wake
*Title:* **Day 2/15 · Rice-light day · Wake**  ·  *priority:* 4  ·  *icon tag:* `drop_of_blood`

```text
🌅 Good morning! Every reading is information, not a judgement. Write it down and keep going.

🩸 FASTING sugar check (before water/tea): target 80-130 mg/dL. Log it in the Sugar Log sheet.
If below 70: take 15 g fast sugar, re-check in 15 min.

🍽 Early morning: Warm cinnamon water + 2 walnut halves (GI 10 Low, 42 kcal, P 1 g, C 1 g)

🏃 Today's workout: Bodyweight strength 25 min (squats, wall push-ups, chair dips, glute bridges) + 15 min yoga (~180 kcal)
✅ Do: Walk 10 minutes after lunch and dinner; Eat dinner by 8:30 pm; Keep a 15 g fast-sugar pack (glucose tabs) with you
🚫 Avoid: Fried snacks: samosa, pakora, namkeen; Skipping meals (risk of low sugar); White rice refills / large rice portions

⚠ Values are approximate. This plan is general guidance, not medical advice. Review it with your doctor, especially if you take insulin or sulfonylureas (risk of low sugar).
```

### 07:45 · breakfast
*Title:* **Day 2/15 · Rice-light day · Breakfast**  ·  *priority:* 3  ·  *icon tag:* `green_salad`

```text
🍽 Breakfast: Ragi dosa (2) + sambar (1 bowl) (GI 52 Low, 310 kcal, P 10 g, C 49 g)
Backups (same carbs or fewer):
  B1: Juice bar/cafe: sprouts-paneer salad bowl (ask: No sweet dressing)
  B2: Toned milk (200 ml) + oats porridge (30 g), cinnamon, no sugar
  B3: Nutty sprout salad: moong sprouts, 5 walnut halves, cucumber, lemon
  B4: Broccoli-besan chilla (2)
```

### 11:00 · mid morning
*Title:* **Day 2/15 · Rice-light day · Mid Morning**  ·  *priority:* 3  ·  *icon tag:* `green_salad`

```text
🍽 Mid-morning: Roasted chana (30 g) + 1 cucumber (GI 28 Low, 130 kcal, P 7 g, C 19 g)
Backups (same carbs or fewer):
  B1: Stall: sprouts chaat (no sev/papdi) (ask: No sweet chutney, no sev)
  B2: Paneer cubes (50 g) with pepper & chaat masala
  B3: Mixed nuts (20 g: almond, walnut, peanut) + cucumber
  B4: Lettuce-cucumber-cherry tomato salad with 30 g paneer
```

### 13:00 · lunch
*Title:* **Day 2/15 · Rice-light day · Lunch**  ·  *priority:* 3  ·  *icon tag:* `green_salad`

```text
🍽 Lunch: Brown rice (¾ cup) + sambar + beans poriyal + curd (GI 52 Low, 460 kcal, P 18 g, C 62 g)
Backups (same carbs or fewer):
  B1: Restaurant: paneer tikka (6 pcs) + 1 tandoori roti + salad (ask: No butter glaze, extra onion salad)
  B2: Palak paneer (100 g paneer) + 1 phulka
  B3: Peanut-sprout-paneer salad bowl + 1 jowar roti
  B4: Stir-fried broccoli, zucchini & asparagus with tofu (100 g) + ½ cup brown rice
🚶 10-minute walk after lunch AND after dinner (lowers post-meal sugar).
```

### 15:00 · post lunch check
*Title:* **Day 2/15 · Rice-light day · Post Lunch Check**  ·  *priority:* 4  ·  *icon tag:* `drop_of_blood`

```text
🩸 2-hour POST-LUNCH sugar check: target below 180 mg/dL. Log it in the Sugar Log sheet.
If below 70: take 15 g fast sugar, re-check in 15 min.
```

### 17:30 · snack workout
*Title:* **Day 2/15 · Rice-light day · Snack Workout**  ·  *priority:* 3  ·  *icon tag:* `running`

```text
🍽 Evening snack: Tawa paneer tikka (60 g) with capsicum + mint chutney (GI 15 Low, 210 kcal, P 12 g, C 6 g)
Backups (same carbs or fewer):
  B1: Restaurant: paneer tikka (4 pcs) (ask: No butter glaze)
  B2: Paneer cubes (50 g) with pepper & chaat masala
  B3: Mixed nuts (20 g: almond, walnut, peanut) + cucumber
  B4: Lettuce-cucumber-cherry tomato salad with 30 g paneer

🏃 Workout time: Bodyweight strength 25 min (squats, wall push-ups, chair dips, glute bridges) + 15 min yoga. Burn target ~180 kcal.
Why: A small (¾ cup) brown or parboiled rice portion keeps South-Indian meals possible. Strength work builds muscle, and muscle soaks up glucose for up to 24-48 h.
Check sugar first: skip if below 100 or above 250 mg/dL.
```

### 20:00 · dinner
*Title:* **Day 2/15 · Rice-light day · Dinner**  ·  *priority:* 3  ·  *icon tag:* `green_salad`

```text
🍽 Dinner: 2 multigrain roti + mixed-veg sabzi + toor dal (¾ bowl) (GI 45 Low, 390 kcal, P 15 g, C 52 g)
Backups (same carbs or fewer):
  B1: Juice bar/cafe: sprouts-paneer salad bowl (ask: No sweet dressing)
  B2: Palak paneer (100 g paneer) + 1 phulka
  B3: Paneer-walnut-lettuce salad + 1 phulka
  B4: Grilled zucchini, broccoli & asparagus with paneer (80 g) + 1 multigrain roti
🚶 10-minute walk after lunch AND after dinner (lowers post-meal sugar).
```

### 22:00 · night check
*Title:* **Day 2/15 · Rice-light day · Night Check**  ·  *priority:* 4  ·  *icon tag:* `drop_of_blood`

```text
🩸 2-hour POST-DINNER sugar check: target below 180 mg/dL. Log it in the Sugar Log sheet.
If below 70: take 15 g fast sugar, re-check in 15 min.

🍽 Bedtime: Toned milk (150 ml) with turmeric, no sugar (GI 30 Low, 90 kcal, P 5 g, C 7 g)

🔜 Tomorrow (Day 3, Millet / roti day):
  Breakfast: Moong dal chilla (2) + 100 g curd
  Lunch: 2 jowar roti + rajma (¾ bowl) + cucumber raita + salad
  Dinner: Adai (2, mixed-dal dosa) + avial
  Prep tonight: Soak dal overnight, grind in the morning; Soak rajma overnight; cook a double batch; Soak rice + dals 4 h; batter keeps 2 days
```

## 2. The status page on a phone

The page is responsive: on a phone each table row becomes a card, so nothing needs sideways scrolling. It switches to light or
dark with your phone's setting (and has a **Light / dark** button).

**Today**: every alert for the day with what to eat or do and a status badge (green *sent*, yellow *due now*, grey *upcoming*,
red *MISSED*). It refreshes itself every 15 minutes.

| Light | Dark |
|---|---|
| ![Today, light](phone/today_light.png) | ![Today, dark](phone/today_dark.png) |

**Day explorer**: tap a day to open it. Each meal is a card with its GI, kcal, protein and carbs, and its four backups
(B1 eating out, B2 milk-based, B3 nut salad, B4 fresh vegetables).

![Day explorer](phone/day_explorer.png)

**Daily targets** (charts) and the **grocery list**:

| Charts | Grocery list |
|---|---|
| ![Charts](phone/charts.png) | ![Grocery](phone/grocery.png) |

## 3. Opening the page on your phone

Pick one. The page lives on the server, which is not reachable from the internet by default (that is on purpose).

1. **Always-on page with a password and HTTPS (best for a phone).** Enable it with `bash deploy/enable-ui.sh`, then put HTTPS
   in front of it (a Cloudflare tunnel, or Caddy with a domain). Open the address in the phone browser, sign in, and use
   *Add to Home screen* for a shortcut. Do **not** open the port to the internet without HTTPS: the password would travel
   unencrypted. Details: [README.md](README.md), "See the UI, Option B".
2. **Send yourself a snapshot (no server setup).** On your PC `run.bat` creates one self-contained file,
   `roster/output/results.html`. Send it to your phone (WhatsApp to yourself, email, Google Drive) and open it in the phone
   browser. It works offline, but it is a snapshot: the Today badges show the state when you built it, not live.
3. **Excel on the phone.** The monthly message carries the workbook; open it in Excel or Google Sheets (Roster, Sugar Log and
   Grocery sheets).
4. **From a PC** (not a phone): `deploy\view.ps1` opens the live page through an SSH tunnel, with nothing exposed.

The SSH-tunnel way (`view.ps1`) is made for a PC. A phone can do it only with an SSH app, which is fiddly, so use 1 or 2 instead.

## 4. Logging your sugar readings

The alerts ask for the reading ("🩸 2-hour POST-LUNCH sugar check") but the phone cannot send it back yet. Write it into the
**Sugar Log** sheet of the Excel file for now. Two-way logging (reply with the number to log it) is the main thing not built
yet; see the "Not built yet" list in the main README.

## 5. Telegram: the same alerts as picture cards

If the Telegram channel is on (see [../telegram/](../telegram/README.md)), each alert also arrives in the family group as a
**picture** instead of plain text: a day card, meal cards with macro bars and backups, a sugar-check gauge, a workout ring, the
night card with tomorrow's plan, a weekly trend chart, and the monthly grocery list as a swipeable album. A picture can carry the
bars, gauges and tables that a text notification cannot.

| Meal card | Sugar-check card | Trend chart (sample data) |
|---|---|---|
| ![Lunch](../telegram/samples/04_meal_lunch.png) | ![Sugar check](../telegram/samples/05_sugar_post_lunch_check.png) | ![Trend](../telegram/samples/20_trend_SAMPLE.png) |

People answer in the group: **reply to a sugar-check card with the number** (`112`), or `/sugar 112`, `/today`, `/week`. This also
closes the gap noted above: sugar readings no longer have to be typed into Excel. Every card, with its trigger and data source:
[03_MESSAGE_CATALOG.md](../telegram/03_MESSAGE_CATALOG.md). The pictures here are real renderings of the cards; what has *not*
been seen is the Telegram app itself, which was not available in the build session.
