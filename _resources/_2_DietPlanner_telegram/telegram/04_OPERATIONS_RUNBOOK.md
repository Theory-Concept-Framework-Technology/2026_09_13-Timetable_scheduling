# 04 · Operations runbook

Commands run in the `roster/` folder on the machine that runs the scheduler (on the server: `~/diet-roster/roster`, using
`../.venv/bin/python`). Replace `python` with that interpreter.

## Everyday checks

| I want to... | Do |
|---|---|
| see what was sent today and what is next | `python -m roster status` (also shows `telegram: token set, chat ...`) |
| see the logged readings | `python -m roster sugar-log --days 14` (the file is `sugar_log.csv` next to `state.json`) |
| preview a card without sending | `python -m roster cards --out /tmp/cards` then open the PNGs |
| preview an alert's text | `python -m roster send --alert lunch --dry-run` |
| send a real test card | `python -m roster telegram-test` |
| watch activity | `tail -f ~/diet-roster/logs/tick.log` (silent when nothing is due) |

## Routine changes

**Add someone to the family chat.** Add them to the Telegram group. If `TELEGRAM_ALLOWED_USER_IDS` is set, ask them to send
`/start@YourBotUsername`, run `python -m roster telegram-whoami` to read their user id, add it to the list in `roster/.env`.
(With the list empty, any member of the group can log.)

**Remove someone.** Remove them from the group and delete their id from `TELEGRAM_ALLOWED_USER_IDS`. Their past readings stay
in the log (the `logged_by` column keeps their first name).

**Rotate the token** (do this if it may have leaked, or when someone with access leaves). In @BotFather: `/revoke`, choose the
bot, copy the new token → put it in `roster/.env` as `TELEGRAM_BOT_TOKEN`. No restart: the next 5-minute run uses it. The old
token stops working immediately.

**Make meal alerts silent** (sugar checks still ring): `TELEGRAM_SILENT_MEALS=true`. Individual members can also mute the group in Telegram.

**Pause Telegram only.** Remove `telegram` from `ROSTER_CHANNELS` (ntfy continues). Add it back to resume. **Pause everything:**
`bash deploy/uninstall.sh`.

**Change alert times, plan, ranges.** Edit `roster/roster/data/targets.yaml` / `plan.yaml`, run `python -m roster validate`, then
push to the server (`deploy/push.ps1`). The Telegram cards pick up the new data automatically; nothing Telegram-specific to edit.

**Back up the sugar log.** Copy `sugar_log.csv` somewhere safe (it opens in Excel). It is the only file that cannot be recreated.

## Move the bot to a different group

1. Create/choose the new group, add the bot (member, not admin), send `/start@YourBotUsername` there.
2. `python -m roster telegram-whoami` → the new chat id. Put it in `TELEGRAM_CHAT_ID`.
3. Remove the bot from the old group. History stays in the log; new alerts go to the new group.

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Nothing arrives in the group | `python -m roster status` shows what the job believes. Then `telegram-test`: the error text says why. Check the bot is still in the group and `TELEGRAM_CHAT_ID` is right |
| `chat not found` / HTTP 400 | wrong `TELEGRAM_CHAT_ID`, or nobody has written since the bot joined: run `telegram-whoami` |
| `the group was upgraded to a supergroup; set TELEGRAM_CHAT_ID=-100...` | Telegram changed the group's id (e.g. after making it public or enabling topics). Put the new id in `.env` |
| HTTP 403 `bot was kicked / blocked` | re-add the bot to the group (or the person pressed *Block* in a private chat) |
| HTTP 401 `Unauthorized` | token wrong or revoked: copy the current one from BotFather. The log never shows the token itself |
| HTTP 429 `Too Many Requests` | one automatic retry happens; if it persists you are sending far more than 20 messages a minute to a group |
| `409 Conflict: terminated by other getUpdates request` | a **second poller** exists: another server/PC runs the roster with the same token, or a webhook is set. Alerts still go out; replies are not read until you stop the second one. Keep one scheduler |
| Pictures missing, text only | Pillow not installed: `pip install "diet-roster[cards]"` (the warning `Pillow is not installed` is in the log) |
| A card could not be drawn (`card ... could not be drawn`) | a bug or odd data: the alert was sent as text. Run `python -m roster cards --out /tmp/c` to reproduce, then open an issue with the traceback |
| Replies are not logged | (1) You must **reply to the bot's sugar-check card**, or use `/sugar 112`. A bare number in the chat is ignored on purpose. (2) The bot must not be an admin and privacy mode must be on. (3) Is your user id in `TELEGRAM_ALLOWED_USER_IDS`? (4) Replies are read every 5 minutes, only 06:00-23:00 IST |
| The bot answers twice | two machines run the scheduler: stop one |
| `Please send the reading in mg/dL as a whole number` | the value was `6.2` or similar (mmol/L) or had no digits: send e.g. `112` |
| A reading was logged wrongly | edit `sugar_log.csv` (one row per reading); there is no delete command by design |
| Status shows `partial: ntfy ok, retrying the rest` | one channel failed; it is retried every 5 minutes for 45 minutes |
| Alerts at the wrong time | times come from `targets.yaml` in IST, not from the server clock |

## Limits worth remembering

Replies are answered within 5 minutes, not instantly. Telegram keeps undelivered updates for 24 hours. An alert more than 45
minutes late is skipped, not sent. Telegram may recompress photos.
