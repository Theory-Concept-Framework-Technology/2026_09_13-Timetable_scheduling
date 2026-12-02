# Deploying the diet alerts on a small server (1 GB is plenty)

What you get: 8 alerts a day (sugar checks, meals, workout, tomorrow's preview) pushed to your phone through
**ntfy**, a monthly grocery-list attachment, and a status web page. **Nothing runs all day**: cron starts a tiny
Python job every few minutes, it exits, and memory goes back to zero.

```
phone (ntfy app) <--- ntfy.sh <--- cron: `roster tick`   every 5 min  (sends what is due, once)
                                   cron: `roster report` every 15 min (rebuilds ~/diet-roster/site/index.html)
                                   view the page: SSH tunnel (nothing resident)  or  optional nginx
```

## Load on the server (measured, Python 3.12 on a Windows PC; a Linux VPS will differ somewhat)

| What | Cost |
|---|---|
| Always-running processes | **none** (cron only; ~0 MB resident) |
| Idle tick (nothing due), every 5 min | ~41 MB peak for ~0.3 s → about 80 s of CPU per day |
| Tick that sends a message | ~50 MB peak, about 1 s |
| Status page rebuild, every 15 min | ~50 MB peak for ~0.3 s; page is ~90 KB |
| Disk | ~30-100 MB for the virtualenv and code; keep 200 MB free |
| Network | one small HTTPS request per alert (~8/day) |
| Viewing the page via SSH tunnel | a Python viewer for as long as you look (~10-15 MB), then gone |
| Optional nginx | ~3-5 MB resident (estimate, not measured) |
| Optional WhatsApp (WAHA) | +200-400 MB (estimate), tight on 1 GB; skip it unless you need it |

Not needed: Docker, a database, Airflow (it wants ≥ 4 GB), a domain name, or opening any port.

## Requirements
- A Linux server (Debian / Ubuntu tested by reading; **not run on Linux in the build session**, see "What is not verified").
- `python3` 3.10+ and `cron` (the installer installs `python3-venv` with sudo if it is missing).
- SSH access from your PC (Windows 10/11 already has `ssh`, `scp`, `tar`).
- The free **ntfy** app on your phone (Android / iPhone).

## Install (about 2 minutes)

From the project folder on your PC:
```powershell
powershell -ExecutionPolicy Bypass -File deploy\push.ps1 -Server youruser@YOUR_SERVER_IP
# optional: -Key C:\keys\id_ed25519   -Port 22   -StartDate 2026-12-01
```
What happens: the roster package is uploaded, a virtualenv is built in `~/diet-roster`, the plan is validated against the
nutrition targets, two cron jobs are added (in their own marked block), and the first status page is built. It then
prints a **private topic name**: subscribe to it in the ntfy app (**+** → topic → server `ntfy.sh`), press Enter, and a
test message arrives. From the next 5-minute tick the real alerts flow.

Keep the topic you already subscribed to? Run the installer with it: set `NTFY_TOPIC=<your topic>` in the environment
on the server before `bash deploy/install.sh` (it is only written when `.env` is first created).

Without `push.ps1`: copy the project folder to the server and run `bash deploy/install.sh --yes` there.

## See the UI

What it looks like on a phone (screenshots, real message texts, how to open it): **[PHONE.md](PHONE.md)**.

The page shows **today** (plan day, each alert with its dish and a sent / upcoming / missed badge, auto-refreshing every
15 min) plus the whole plan: daily targets vs actual, workout burn, GI spread, every dish with its 4 backups, and the
grocery list. Light and dark mode.

**Option A: SSH tunnel, nothing resident (recommended).** From your PC:
```powershell
powershell -ExecutionPolicy Bypass -File deploy\view.ps1 -Server youruser@YOUR_SERVER_IP
```
It opens `http://localhost:8088`. The server-side viewer listens on the server's loopback only and stops when you press
Ctrl+C. No password is needed because the page is never exposed to the internet.

**Option B: always-on page with a password (nginx).** Only if you want to open it from any device without SSH:
```bash
bash deploy/enable-ui.sh            # localhost only: use  ssh -L 8088:127.0.0.1:8088 server
PUBLIC=1 bash deploy/enable-ui.sh   # all interfaces; it prints a generated password
```
⚠ Basic-auth over plain HTTP sends the password unencrypted. Before using `PUBLIC=1` from the internet, put HTTPS in front
(for example Caddy or a Cloudflare tunnel, or a domain with Let's Encrypt), and open the firewall port only then
(`sudo ufw allow 8088/tcp`).

## Day-to-day

On the server, in `~/diet-roster/roster`:
```bash
../.venv/bin/python -m roster status          # today's alerts: sent HH:MM / upcoming / due now / MISSED
../.venv/bin/python -m roster send --alert lunch --dry-run     # preview a message, sends nothing
../.venv/bin/python -m roster test-notify     # one test push
tail -f ~/diet-roster/logs/tick.log           # silent when nothing is due
crontab -l                                    # the two jobs live between "BEGIN/END diet-roster"
```
**Change the plan:** edit the YAML in `roster/roster/data/` on your PC (`plan.yaml`, `foods.yaml`, `targets.yaml`; times,
targets and start date are in `targets.yaml`), run `run.bat` to validate and preview, then run `push.ps1` again. `.env`,
topic and sent-state are kept.

**Settings** are in `~/diet-roster/roster/.env` (mode 600): `ROSTER_CHANNELS`, `NTFY_URL`, `NTFY_TOPIC`, `NTFY_TOKEN`,
`ROSTER_START_DATE`, `ROSTER_STATE_FILE`. Changes apply at the next tick.

**Pause or remove:** `bash deploy/uninstall.sh` removes the cron jobs (alerts stop; files stay). Delete `~/diet-roster`
and `~/diet-roster/state.json` for a full removal.

## How the schedule stays correct
- `tick` compares the current time in **Asia/Kolkata** with the alert times, so the server's timezone does not matter.
- A failed send (ntfy down) is **retried every 5 minutes** until it is more than 45 minutes late, then dropped; the job
  exits non-zero and logs the error.
- After a reboot it **catches up** on anything still within 45 minutes, so you do not get a 7:45 breakfast reminder at noon.
- An alert is **never sent twice**: sent alerts are recorded in `state.json` the moment each succeeds, and a lock stops
  overlapping runs.
- Use **one** scheduler only (this server, or the Windows task, or Airflow); two would send every alert twice.

## Security notes
- With public `ntfy.sh`, **anyone who learns the topic name can read your messages** (they contain your meal plan and sugar
  reminders). The generated topic is long and random: keep it private, do not paste it in screenshots or chats.
  For full privacy self-host ntfy (`notify/docker-compose.yml`) and set `NTFY_URL` / `NTFY_TOKEN`.
- `.env` is created with mode 600. Nothing in this setup opens a network port unless you choose Option B with `PUBLIC=1`.
- The plan is general guidance with approximate values and is not medical advice; review it with your doctor.

## Troubleshooting
| Symptom | Check |
|---|---|
| Nothing arrives | `status` shows the topic and what was sent; `test-notify`; is the server's clock right (`date`)? is `cron` running (`systemctl status cron`)? |
| `MISSED` for an alert | the server was off or ntfy unreachable for > 45 min; see `tail ~/diet-roster/logs/tick.log` |
| Alerts at the wrong time | times come from `targets.yaml` (IST); check `status`, not the server timezone |
| Everything arrives twice | two schedulers are running (server + PC task + Airflow); keep one |
| Page is empty or old | `crontab -l` has the `roster report` line; run it by hand and read the error |
| `python3-venv` error | `sudo apt-get install -y python3-venv`, then re-run the installer |

## What is not verified
The installer, cron jobs and sending logic were exercised end to end in a sandbox on Windows (Git Bash) with a stub
`crontab` and a local stand-in for ntfy, with a fake clock. **Not yet run on a real Linux server or against real ntfy
from the server**: do the first install while watching the output. Also not exercised: `deploy/view.ps1` over a real SSH
connection, `deploy/enable-ui.sh` (nginx), and the page on screens narrower than ~500 px (it is fluid and checked at
520 px and desktop width, in light and dark).

## Telegram (optional second channel, picture cards)

Besides ntfy you can send the same alerts as **picture cards** to a family Telegram group, and let people **reply with their
sugar reading** (logged and answered within 5 minutes). Cost on the server: Pillow (about 10-15 MB while drawing a card) and one
small request per 5-minute check. Nothing runs all day and no port is opened.

Everything is in **[../telegram/](../telegram/README.md)**: [setup](../telegram/01_SETUP.md),
[every card with its picture](../telegram/03_MESSAGE_CATALOG.md), [runbook](../telegram/04_OPERATIONS_RUNBOOK.md),
[security](../telegram/05_SECURITY_PRIVACY.md). To enable on a first install:
`TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... bash deploy/install.sh` (the installer adds Pillow and never prints the token).
