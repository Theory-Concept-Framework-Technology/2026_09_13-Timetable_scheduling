# Telegram channel: graphically rich alerts, reply-to-log sugar, and a Telegram knowledge-transfer folder

## Context
The diet-roster pipeline (`roster/`, deployed with `deploy/install.sh`) sends 8 text alerts a day through ntfy. You asked for an
**alternate way using Telegram**, a **separate knowledge-transfer (KT) folder for Telegram**, and to know **what graphically
rich notifications can be sent in it**. Decisions made with you:
- **Interaction:** rich image cards **plus reply-to-log sugar** (closes the "two-way logging not built yet" gap).
- **Graphics:** **Pillow** image cards (light; no matplotlib).
- **Recipients:** a **family group**.
- Telegram runs **beside ntfy** (`ROSTER_CHANNELS=ntfy,telegram`, or `telegram` alone). Still no always-running process:
  the existing 5-minute `tick` also reads replies.

Plans for this project live in `.claude/plans/` (as you asked earlier). Your `_notes/` convention belongs to the
`_1_KineticEnergyTapping` workspace, so it is not applied here.

## What Telegram can show (the notification catalogue; every card is a PNG, ~1080×1350, drawn with Pillow)
| # | When | Card | Content |
|---|---|---|---|
| 1 | 06:30 | **Day card** | "DAY 2/15" with a 15-dot progress strip, day-type colour band, workout + calories to burn, fasting target gauge, 3 Do / 3 Avoid |
| 2 | each meal | **Meal card** | dish name, GI chip (green/amber/red), kcal / protein / carbs as bars against that meal's share of the day, B1-B4 backup rows |
| 3 | 06:30 / 15:00 / 22:00 | **Sugar-check card** | gauge with zones (<70 low, 80-130 target, >180 high), "Reply with your number" prompt |
| 4 | 17:30 | **Workout card** | workout, burn-target ring, sugar go/no-go limits (skip <100 or >250) |
| 5 | 22:00 | **Night card** | tomorrow's 3 meals + "prep tonight" checklist |
| 6 | after a logged reading | **Reading reply** | text + status (in range / low / high) and the 15 g rule if low |
| 7 | `/week` or Sunday night | **Trend chart** | line chart of logged readings with the target band, daily averages |
| 8 | `/today` | **Today board** | same as the page's Today panel, as an image |
| 9 | 1st of month | **Grocery cards + the .xlsx** | grocery list by category as images, workbook as a document |

Plus rich text under each image (HTML bold/italic, a few lines) and an inline **link button** to the status page when
`STATUS_URL` is set. Alert priority maps to Telegram's silent flag: sugar checks always notify, meal alerts can be silent.
Limits to respect: caption ≤ 1024 chars, text ≤ 4096, photo ≤ 10 MB (PNG ~100-200 KB), ~1 message/s per chat.

## Reply-to-log sugar (family group)
- Bot privacy mode stays **ON** (more private). In a group the bot then receives only **replies to its own messages** and slash
  commands, so the flow is: **reply to the sugar-check card with the number** (`112`), or `/sugar 112 fasting` anywhere.
- The 5-minute `tick` calls `getUpdates` once (offset kept in state), only 06:00-23:00 IST, no resident process; replies
  can take up to 5 minutes. The bot answers the reply with a status message and appends to `sugar_log.csv`.
- Classification: use the replied-to card's check type (fasting / post-lunch / post-dinner); `/sugar` takes an explicit or
  time-based type. Ranges come from `targets.yaml` (`sugar:`).
- Safety text, not diagnosis: < 70 shows the 15 g rule; > 250 repeats the no-exercise rule and "seek medical help if repeated/symptoms".
- **Allowlist**: only the configured group `TELEGRAM_CHAT_ID` and listed `TELEGRAM_ALLOWED_USER_IDS` can log; everything else is ignored silently.
  Each reading stores who logged it. One patient, several helpers.
- Commands: `/today`, `/week`, `/sugar <n> [fasting|lunch|dinner]`, `/help`.
- Logged readings also feed a "Sugar log" section on the status page (only when data exists).

## Design changes needed in the existing code
1. **Per-channel sent state (fix).** Today `tick` records an alert as sent only if *all* channels succeed, so with two channels one
   failing causes a retry that **re-sends to the channel that already worked** (duplicates). State becomes
   `{date: {alert: {"ntfy": ts, "telegram": ts}}}`, each tick sends only to channels not yet done; old state files still load.
2. **Token redaction.** Telegram's token is in the URL (`/bot<TOKEN>/sendMessage`); httpx errors print the URL. All error text
   from the Telegram client is scrubbed of the token before it reaches the log or `status`. Test asserts the token never appears.
3. **Lazy imports kept.** Pillow and the Telegram client load only when a Telegram message or reply is processed, so idle ticks
   with Telegram off cost nothing extra; with Telegram on the idle tick adds one `getUpdates` call (~+15 MB, ~+0.3 s, 06:00-23:00 only).

## Files
New:
- `roster/roster/telegram.py`: Bot API client over httpx (sendMessage/sendPhoto/sendDocument/getUpdates/answer replies), HTML escaping, 429 `retry_after`, group `migrate_to_chat_id` handling, token redaction.
- `roster/roster/cards.py`: Pillow renderers (day, meal, sugar, workout, night, trend, today board, grocery). Fonts: Pillow's built-in FreeType font if it covers the glyphs used, else bundle an OFL font (Noto Sans) in `roster/roster/assets/fonts/` with its licence. Shared palette = the page's palette (validated: blue/orange/aqua), dark-on-light cards, text never in series colour.
- `roster/roster/inbox.py`: parse updates (reply / command), allowlist, classify, reply; `roster/roster/sugarlog.py`: CSV store, range status, daily averages.
- `roster/tests/test_telegram.py`, `test_cards.py`, `test_inbox.py`.
- `telegram/` (the KT folder, below).
Modified: `notify.py` (register `telegram` channel, per-channel dispatch result), `messages.py` (`Message` gains optional `card` + `html`), `scheduler.py` (per-channel state, inbox poll, Sunday trend), `__main__.py`
(`telegram-whoami` prints the group/user ids from recent updates; `telegram-test`; `cards --out DIR` renders every card; `sugar-log`),
`report.py` (optional Sugar log section), `pyproject.toml` (optional extra `cards = ["pillow>=10.1"]`), `deploy/install.sh`
(installs the extra when `TELEGRAM_BOT_TOKEN` is set), `.env.example` files, `deploy/README.md` + `deploy/PHONE.md` (Telegram section), root README link,
`scripts/make_zip.py` (secret scan also covers the bot token and group id).

## The KT folder: `telegram/` (hand-over for someone who never saw this)
- `README.md`: one-page overview, what it does, diagram, who owns what, where the secrets live.
- `01_SETUP.md`: BotFather (`/newbot`, token), create the group, add the bot, **keep privacy mode on**, find the chat id with `telegram-whoami`, `.env` settings, first test.
- `02_ARCHITECTURE.md`: data flow (compose → card → send; tick → getUpdates → log → reply), state files, per-channel retry, why no resident process, failure modes.
- `03_MESSAGE_CATALOG.md`: every notification in the table above with its real rendered sample, trigger, data source, character/size limits.
- `04_OPERATIONS_RUNBOOK.md`: rotate token, add/remove a family member, group → supergroup migration, mute/silent alerts, pause, logs, troubleshooting table.
- `05_SECURITY_PRIVACY.md`: token = password; chat/user allowlist; Telegram cloud chats are **not end-to-end encrypted** and every group member sees readings; revoke via BotFather; what the bot can and cannot see.
- `06_HANDOVER_CHECKLIST.md`: owner, accounts, token location, how to rebuild from the zip, acceptance tests.
- `samples/`: real PNG renders of every card (from `python -m roster cards --out telegram/samples`) + a contact sheet.

## Load on the 1 GB server
Pillow adds ~10-15 MB while a card is built (~0.3 s, ~8 cards/day, never on idle ticks). Telegram's idle cost is one small HTTPS poll per
5-minute tick between 06:00 and 23:00 (~0.3 s). Nothing resident, no open port (outbound HTTPS only).

## Verification
- `pytest`: card rendering (every card → valid PNG, ≤ 10 MB, non-blank, longest dish/backup names do not overflow), Telegram payloads (HTML escaping, caption ≤ 1024, 429 retry, token never in errors/logs), inbox (allowlist, reply vs `/sugar`, classification at range edges, offset persisted), per-channel state (one channel failing never re-sends the other; old state loads), existing tests still pass.
- **Look at the cards**: render all cards, open the PNGs, check layout and the phone-size view (they are portrait images; Telegram shows them ~full width).
- Local end-to-end with a mock Telegram API server (like the mock ntfy earlier): send, reply `112`, see it logged and answered; kill the server, confirm retry and no duplicates.
- Re-run the sandbox install (`install.sh` with a stub `crontab`) to confirm the extra installs and `.env` stays 600.
- Rebuild the zip; the secret scan must pass and the extracted copy must run.
- **Needs you:** create the bot with BotFather and add it to the group; I will not create it. A real send/reply test happens only after you give me the token (sending is outward-facing); the token goes into `roster/.env`, never into the repo or zip.

## Not included (stated so nothing is assumed)
Buttons/polls (you chose reply-based logging), an always-on webhook server, end-to-end encryption, and multi-patient tracking. The ntfy path stays unchanged.
