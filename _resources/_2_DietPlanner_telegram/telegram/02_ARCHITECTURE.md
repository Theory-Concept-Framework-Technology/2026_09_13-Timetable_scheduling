# 02 · Architecture

## The files (all under `roster/roster/`)

| File | Job |
|---|---|
| `telegram.py` | Telegram Bot API client over `httpx` (no extra library): send text / photo / album / document, `getUpdates`, rate-limit retry, group-migration message, **token redaction**. Also the `telegram` channel function `send_telegram()` |
| `cards.py` | Draws every card with **Pillow** (day, meal, sugar, workout, night, trend, today board, grocery pages). Bundled DejaVu font in `assets/fonts/` |
| `inbox.py` | Reads replies and commands: who is allowed, which reading it is, classify, log, answer |
| `sugarlog.py` | The sugar log (`sugar_log.csv`): append without duplicates, classify against the ranges in `targets.yaml`, daily table |
| `notify.py` | Channel dispatcher. `dispatch(msg, only=[...])` returns a result **per channel**; failures raise `DispatchError` carrying them |
| `messages.py` | Builds each alert's text and says which card it uses (`Message.card`, `card_fn`, `album_fn`) |
| `scheduler.py` | The 5-minute `tick`: what is due, per-channel state, retries, weekly/monthly extras, and **one reply poll** per tick |

Plan data (dishes, days, ranges, alert times) is unchanged YAML in `roster/roster/data/`. Telegram adds
`weekly_trend:` to `targets.yaml` (Sunday 21:00 summary).

## One alert, step by step

```
cron every 5 min ─► python -m roster tick
  1. now = current time in Asia/Kolkata (server timezone is irrelevant)
  2. due = alerts whose time has passed, are < 45 min old, and are NOT complete for every enabled channel
  3. for each due alert:  need = enabled channels − channels already done
       msg = messages.compose(...)                      # text + which card
       notify.dispatch(msg, only=need)
          ├ ntfy      → HTTP POST (text)
          └ telegram  → card_fn() draws the PNG ─► sendPhoto (caption = same text)   [text only if no Pillow / drawing error]
       remember each channel that succeeded, immediately, in state.json
       if the message asks for a sugar reading: remember its Telegram message_id → which check it is
  4. if telegram is on and the time is 06:00-23:00 IST:  getUpdates once, handle each update (below)
```

### Replies (`inbox.poll`)

```
getUpdates(offset)  →  for each update:
   offset = update_id + 1                          # advanced FIRST, so a bad update can never block the queue
   ignore unless chat id == TELEGRAM_CHAT_ID and (allowlist empty or user id is in it)
   "/sugar 112 [fasting|lunch|dinner]"  → log   (type defaults by time of day)
   "/today" | "/week"                    → send the Today board / trend card
   "/help"                               → usage text
   a short number that REPLIES to a card we sent for a sugar check → log it as that check
   anything else → ignored
log = append to sugar_log.csv (ref "tg:<update_id>" makes a retried poll harmless) → answer as a reply
```

Group **privacy mode stays on**, so Telegram only delivers replies to the bot's own messages and slash-commands: the bot never
sees ordinary family chat.

## State and data files

| File | Where | Contents | Safe to delete? |
|---|---|---|---|
| `state.json` | path in `ROSTER_STATE_FILE` (installer: `~/diet-roster/state.json`) | per day, per alert, per channel: when it was sent; `_telegram`: the update `offset` and a map *message id → alert / check* (kept 3 days) | Yes: you may get a repeat of alerts that are still within their 45-minute window |
| `sugar_log.csv` | next to `state.json` (or `SUGAR_LOG_FILE`) | `ts, date, check, mg_dl, status, logged_by, ref` | **No, this is the patient's record. Back it up** |
| `roster/.env` | next to the package | settings and secrets (token) | No |

State shape:
```json
{"2026-12-02": {"lunch": {"ntfy": "2026-12-02T13:00:31+05:30", "telegram": "2026-12-02T13:00:33+05:30"}},
 "_telegram": {"offset": 51, "msgs": {"101": {"alert": "post_lunch_check", "check": "post_lunch", "date": "2026-12-02"}}}}
```
An old-style entry (one timestamp string) still loads and means "all channels done".

## Why it is built this way

| Decision | Reason |
|---|---|
| **Per-channel state** | With two channels, "retry the alert" must not re-send to the channel that already worked. Each channel is remembered separately |
| **Poll replies inside `tick`** | No resident bot process on a 1 GB server, no webhook, no open port. Cost: a reply is answered within 5 minutes, not instantly |
| **`offset` advanced before handling** | One malformed update cannot wedge the loop; double logging is separately prevented by the `ref` in the log |
| **Cut captions before escaping** | Telegram counts the 1024-character limit after parsing; cutting finished HTML could split a tag or `&amp;` and Telegram would reject the whole message (this was a real bug found by a test) |
| **Cards degrade to text** | A missing library or a drawing bug must never make an alert silently disappear |
| **Token redaction** | The token sits in every request URL, and HTTP error text prints URLs. All error text is scrubbed before it can reach a log, `status` or an exception |
| **Pillow, not a browser/matplotlib** | About 10-15 MB extra while drawing, 0.3 s per card; no browser, no system libraries |
| **Bundled font** | Pillow's built-in font cannot draw `½ ¾ ≤ ✔ ₹`; dish names contain `½` and `¾`. DejaVu (free licence) covers all of them. A test checks every character in the plan |

## Failure modes

| What breaks | What happens | Self-heals? |
|---|---|---|
| Telegram unreachable / 5xx | alert recorded for ntfy, **not** for Telegram; tick exits non-zero; Telegram retried every 5 min until 45 min old, then dropped | Yes |
| ntfy down, Telegram fine | mirror image of the above | Yes |
| Rate limit (HTTP 429) | waits the `retry_after` (≤ 10 s) once, then fails to the retry path above | Yes |
| Group upgraded to a supergroup | Telegram returns the new id; the error says `set TELEGRAM_CHAT_ID=<new id>` | After you edit `.env` |
| Bot removed from the group / blocked | HTTP 403 in the error text | After you re-add it |
| Pillow missing or a card cannot be drawn | text alert instead of a card, warning logged | Install Pillow |
| Token revoked | every call fails with 401 (token never printed); alerts on ntfy continue | After you update `.env` |
| `getUpdates` conflict (409): a second poller or a webhook exists | the reply poll fails each tick and is logged; **alerts are unaffected** | After you stop the second poller |
| Server off | alerts still within 45 minutes of their time are sent when it returns; older ones are skipped | Yes |
| Crash between a send and the state write | at most one alert repeated, because the state is written right after each success | n/a |

## Load (1 GB server)

Nothing resident. Idle tick with Telegram on: one small HTTPS request (about 0.3 s, +15 MB for `httpx`) between 06:00 and 23:00.
Drawing a card: about 0.3 s and a few tens of MB, roughly 8 times a day plus the weekly and monthly extras.
