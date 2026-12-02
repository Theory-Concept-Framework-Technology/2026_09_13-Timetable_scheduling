# Telegram channel: knowledge transfer

Everything someone needs to **understand, set up, run and hand over** the Telegram side of the diet-roster pipeline.
Read this page first (5 minutes); the numbered files go deeper.

| File | Read it when you want to... |
|---|---|
| **README.md** (this page) | know what it does, how the pieces fit, and what is and is not verified |
| [01_SETUP.md](01_SETUP.md) | create the bot, add it to the family group, and send the first card |
| [02_ARCHITECTURE.md](02_ARCHITECTURE.md) | understand the code, the state files, retries and failure modes |
| [03_MESSAGE_CATALOG.md](03_MESSAGE_CATALOG.md) | see **every notification** with its picture, when it is sent and where its data comes from |
| [04_OPERATIONS_RUNBOOK.md](04_OPERATIONS_RUNBOOK.md) | run it day to day: rotate the token, add or remove a person, fix a problem |
| [05_SECURITY_PRIVACY.md](05_SECURITY_PRIVACY.md) | know what the bot can see, who can use it, and what leaves your server |
| [06_HANDOVER_CHECKLIST.md](06_HANDOVER_CHECKLIST.md) | hand the whole thing to another person and check they can run it |
| [samples/](samples/) | the real pictures: [contact sheet](samples/00_contact_sheet.png) plus one PNG per card |

## What it does

The diet roster already sends 8 text alerts a day through ntfy. Telegram is a **second channel** that sends the same alerts
as **picture cards** (a day card, meal cards with macro bars and backups, a sugar-check gauge, a workout ring, tomorrow's
plan, a weekly trend chart, the monthly grocery list), into a **family group**. People answer **in the group**:

- **reply to a sugar-check card with your number** (`112`) and the bot logs it, tells you whether it is in range, low or high,
  and keeps a sugar log;
- `/sugar 112 fasting`, `/today` (today's board), `/week` (7-day trend), `/help`.

![All cards](samples/00_contact_sheet.png)

## How the pieces fit

```
                      every 5 minutes (cron)                 ┌── ntfy  (text push)
 plan data  ─►  roster tick  ─►  which alerts are due? ─►  compose ─┤
 (YAML)            │                 not yet sent per channel      └── Telegram: draw card (Pillow) ─► sendPhoto
                   │                                                                              │
                   └─►  Telegram getUpdates (06:00-23:00 IST) ◄────────── family group ◄───────────┘
                          replies / commands ─► sugar_log.csv ─► answer in the group
```

- **No always-running process, no open port.** The same 5-minute cron job that sends alerts also reads replies, using
  outbound HTTPS only. A reply can therefore take **up to 5 minutes** to be answered.
- **ntfy and Telegram are independent.** Turn either on in `roster/.env` with `ROSTER_CHANNELS=ntfy,telegram`. If one is
  down the other still works, and the failed one is retried without re-sending to the one that succeeded.
- **Pictures are drawn only when sent** (Pillow, about 0.3 s, a few dozen MB, never on an idle check). Without Pillow, or if a
  card cannot be drawn, the alert goes out as plain text instead of being lost.

## What is verified, and what is not

| Verified (automated tests, 97 passing, plus end-to-end runs) | **Not verified yet** |
|---|---|
| Card drawing for every alert on all 15 plan days, no text spilling off a card, font covers every character used | Sending to the **real Telegram**. Everything was run against a local stand-in for the Bot API, which accepts the same HTTP requests (checked: multipart photo upload, UTF-8 captions). The first real send needs your bot token |
| Message formats, size limits, HTML escaping, retry on rate-limit, group-migration message | How the cards **look inside the Telegram app** (Telegram may recompress photos; the cards use text of 27 px or more so it stays readable) |
| Reply handling: who is allowed, classification at every range edge, no double logging, bad input | Behaviour with **many people** replying at once in a real group |
| Per-channel retry (ntfy ok + Telegram down never duplicates), bot token never appears in logs or errors | A real Linux server run of the installer with Telegram (it was run in a sandbox with a stub `crontab`) |

## Limits to know

- Readings are in **mg/dL**, whole numbers. Values like `6.2` (mmol/L) are refused with a hint rather than guessed.
- One patient. Several people may log readings, and each reading records who logged it.
- Telegram group chats are **not end-to-end encrypted** and every member sees every reading: see
  [05_SECURITY_PRIVACY.md](05_SECURITY_PRIVACY.md).
- No buttons or polls (reply-based logging was chosen); edited messages are ignored.
- The plan, nutrition values and safety texts are general guidance, not medical advice.
