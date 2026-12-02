# Diet Planner: diabetic veg roster, daily alerts, Airflow

A 15-day vegetarian (no egg) meal roster for a diabetic person who checks sugar 3 times a day. It includes:
- An editable Excel workbook: roster with 4 backup columns, daily messages and workout, sugar log, monthly grocery list.
- Daily alerts over **ntfy** (open-source push) and optionally **WhatsApp** (self-hosted WAHA).
- Scheduling by **Airflow** (separate deployable) or by plain cron / Windows Task Scheduler.

> Values are approximate and this is general guidance, not medical advice. Review the plan with the doctor, especially if insulin or sulfonylureas are involved.

```
roster/      Python package: data (YAML), validator, Excel builder, messages, notifiers, CLI, tests, PROMPT.md
airflow/     Separate Airflow 3.4 deployment (LocalExecutor + Postgres), 8 daily alert DAGs + monthly grocery DAG
notify/      Self-hosted ntfy (+ optional WAHA for WhatsApp) docker compose
telegram/    Telegram knowledge-transfer folder: setup, architecture, every picture card, runbook, security, handover
deploy/      Server runbook: README.md, install.sh / uninstall.sh, push.ps1, view.ps1 (status page), enable-ui.sh (optional nginx)
scripts/     Manual alternatives: cron.example (Linux), register_task.ps1 (Windows PC)
.claude/     Plans, docs and exported Claude Code session transcripts
```

## Quick start (Windows)
```bat
run.bat            :: set up .venv, validate, test, build the Excel file + results page, open both
run.bat /noopen    :: same without opening anything (scripts / CI)
```
It never sends a message. Outputs: `roster\output\results.html` (KPIs, daily targets vs plan, workout burn, GI spread, day explorer with backups, grocery list, Day-1 alert preview; light/dark) and `roster\output\diet_roster.xlsx`.

## 1. The roster (no server needed)
```bash
python -m venv .venv && .venv/Scripts/pip install -e roster[test]      # Linux/mac: .venv/bin/pip
cd roster
python -m roster validate                      # every day within kcal/protein/carb/fibre targets?
python -m roster build-xlsx                    # -> roster/output/diet_roster.xlsx (open, edit, Save as PDF)
python -m roster send --alert lunch --dry-run  # preview a message
python -m pytest
```
The workbook has 6 sheets:
- **README & Logic:** targets, alternate-day reasoning, GI bands, safety notes.
- **Roster:** 15 days × 7 slots with GI, kcal, protein, carbs, fibre and backups B1–B4. Day totals are live formulas with OK/CHECK flags.
- **Messages & Workout:** the daily message row, workout and calories to burn.
- **Sugar Log:** 30 days, colour-coded.
- **Grocery (Month):** quantities, packs to order (live formula), an "Ordered?" column.
- **Food Reference:** the full dish catalogue.

**Editing the plan:** change `roster/roster/data/plan.yaml` (which dish on which day), `foods.yaml` (dishes and macros), `ingredients.yaml` (pack sizes) or `targets.yaml` (targets, alert times, start date). Then run `validate` and `build-xlsx`. The build refuses to run if a day misses its targets.

**Backup rule:** for each slot, B1 outside / B2 milk / B3 nut salad / B4 fresh veg are picked automatically. The rule is never more carbs than the main dish +10%, rotating day to day. To fix a specific backup, pin it in `plan.yaml` (`backups: {lunch: {outside: out_mini_meals}}`).

To extend the plan with Claude or another AI, use the prompts in [roster/PROMPT.md](roster/PROMPT.md).

## 2. Alerts: go live on the server
> Full runbook with measured load, status page and troubleshooting: **[deploy/README.md](deploy/README.md)**.
> What you see on a phone (messages, tables, screenshots): **[deploy/PHONE.md](deploy/PHONE.md)**.
> **Telegram picture cards + reply-to-log sugar (family group):** **[telegram/README.md](telegram/README.md)**.

| Time (IST) | Alert | Content |
|---|---|---|
| 06:30 | wake | fasting sugar check, early-morning item, motivation, workout, Do/Avoid, safety |
| 07:45 / 11:00 / 13:00 / 17:30 / 20:00 | meals | dish with GI/kcal/P/C + B1-B4; lunch and dinner add the 10-min walk; 17:30 adds the workout |
| 15:00 | post_lunch_check | 2 h post-lunch sugar |
| 22:00 | night_check | 2 h post-dinner sugar, bedtime milk, tomorrow's menu + what to soak tonight |
| 1st of month 09:00 | grocery | the workbook as an ntfy attachment |

**One command from this PC** (needs ssh/scp/tar, which ship with Windows 10/11):
```powershell
powershell -ExecutionPolicy Bypass -File deploy\push.ps1 -Server ubuntu@YOUR_SERVER_IP [-Key C:\keys\id_ed25519] [-StartDate 2026-12-01]
```
Or copy the folder to the server yourself and run `bash deploy/install.sh`. It needs Python 3.10+ and cron; it installs python3-venv with sudo if missing. The installer:
1. copies the package to `~/diet-roster`, builds a virtualenv, installs it;
2. creates `roster/.env` (mode 600) with a **random private ntfy topic** and a state file path (kept on re-runs);
3. validates the plan against the nutrition targets;
4. adds one cron line (every 5 minutes) in its own marked block;
5. prints the topic, you subscribe in the free **ntfy** app (Android/iPhone), press Enter, and a test message is sent.

Re-run it any time to update the plan (`.env`, state and topic are kept). `bash deploy/uninstall.sh` removes the cron job.

**How sending works:** every 5 minutes `python -m roster tick` sends each alert that is due (IST times from `targets.yaml`) and not yet sent today. So:
- it does not matter what timezone the server uses;
- a failed send (ntfy down) is retried on the next tick, and the process exits non-zero;
- after a reboot it catches up, but an alert more than 45 minutes late is skipped (an old meal reminder is useless);
- an alert is never sent twice (sent alerts are recorded in `state.json`; overlapping runs are blocked by a lock);
- the log is silent when nothing is due: `tail -f ~/diet-roster/logs/tick.log`.

Check on it (in `~/diet-roster/roster`): `../.venv/bin/python -m roster status` shows today's alerts as sent / upcoming / **MISSED**, and the channel config.

**Channels** (`roster/.env`, copy of `roster/.env.example`):
- **ntfy** (default): public `https://ntfy.sh` works at once. ⚠ Messages (your meal plan and sugar reminders) pass through ntfy.sh, and anyone who learns the topic name can read them, so keep the generated topic private. For full privacy self-host with `notify/` and set `NTFY_URL` and `NTFY_TOKEN`:
  ```
  docker compose exec ntfy ntfy user add --role=admin me
  docker compose exec ntfy ntfy token add me
  ```
- **WhatsApp via WAHA** (optional, later): `docker compose --profile whatsapp up -d` in `notify/`; open the dashboard through an SSH tunnel (`ssh -L 3000:localhost:3000 server`), start session `default`, scan the QR code, then set `ROSTER_CHANNELS=ntfy,waha`, `WAHA_URL`, `WAHA_API_KEY`, `WAHA_CHAT_IDS=91XXXXXXXXXX`.
  - ⚠ WAHA is **unofficial** (it drives WhatsApp Web): use a spare number and low volume, as WhatsApp can ban automated numbers. It also adds ~200-400 MB RAM, which is tight on 1 GB.

## 3. Scheduling: does Airflow make sense?
**For these alerts alone, no.** 9 small jobs a day don't need an orchestrator that wants about 4 GB RAM; a 1 GB instance can't run it.

**Server size needed**

| Setup | RAM | Notes |
|---|---|---|
| cron + `roster` package | **~50 MB peak, ~1 s per run** (measured: one alert, workbook build and report each peaked at 49-51 MB on Python 3.12 / Windows; Linux is similar) | Jobs run one at a time, so a **512 MB-1 GB instance is plenty**. Needs Python 3.10+, ~100 MB disk with dependencies. |
| + ntfy self-hosted (`notify/`) | +~30-60 MB (estimate, Go binary) | Optional: `https://ntfy.sh` needs no server. |
| + WhatsApp via WAHA (NOWEB engine) | +~200-400 MB (estimate, not measured) | Optional. Tight but possible on 1 GB with swap; use `https://ntfy.sh` for ntfy to save RAM. |
| Airflow (`airflow/`, trimmed LocalExecutor) | **4 GB RAM, 2 CPUs, 10 GB disk** (Airflow's documented minimum; its own init script warns below 4000 MB) | Runs api-server + scheduler + dag-processor + Postgres. Not tested here (Docker was unavailable), so treat 4 GB as the floor, not a comfortable size. |

**On a 1 GB instance: use cron** (`deploy/install.sh`) and ntfy (public `ntfy.sh` or self-hosted). Add a 1 GB swap file if you also run WAHA.

**As a shared scheduler, yes.** It earns its place once it also runs other pipelines, e.g. the ops app's LP runs, Excel imports and monthly reports (now in `_3_OmniScheduler`), with retries, history and a UI. So the logic lives in the plain `roster` package, and there are three interchangeable ways to schedule it:

| Option | Where | How |
|---|---|---|
| Airflow (later, ≥4 GB host) | `airflow/` | `cp .env.example .env` (fill secrets), `docker compose up -d --build`, UI on :8085, unpause the `diet_alert_*` DAGs |
| cron `tick` (today, small Linux box) | `deploy/install.sh` | the installer above (or paste `scripts/cron.example`) |
| Windows Task Scheduler (a PC that's always on) | `scripts/register_task.ps1` | one every-5-minute `tick` task (not exercised here). Use one scheduler only, or alerts arrive twice |

Airflow details:
- One DAG per alert slot is generated from `targets.yaml`.
- Times are cron in Asia/Kolkata, with `catchup=False`.
- Each channel is a separate mapped task, so a WhatsApp retry never re-sends the ntfy push.
- Settings come from Airflow Variables (same names as `.env`) or the container env.
- Test one DAG: `docker compose exec airflow-scheduler airflow dags test diet_alert_breakfast 2026-12-01`.

## Not built yet
- Two-way replies (send your sugar reading back on WhatsApp/ntfy and have it logged). For now the sugar log is the Excel sheet.
- Storing logs in the ops-app database.
