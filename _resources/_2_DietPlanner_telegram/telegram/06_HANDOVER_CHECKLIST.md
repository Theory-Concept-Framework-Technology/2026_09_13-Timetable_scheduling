# 06 · Handover checklist

Use this when passing the Telegram channel to another person, or taking it over yourself. Tick every box; each has a way to check it.

## A. Ownership and access (fill in, then keep this page somewhere private)

| Item | Value | Where it is kept |
|---|---|---|
| Bot username | `@__________bot` | BotFather chat of the owner's Telegram account |
| **Bot owner** (the Telegram account that created it in BotFather) | name / phone | only this account can `/revoke`, rename or delete the bot |
| Family group | name | Telegram |
| Group admins | names | Telegram → group info |
| Server running the scheduler | host / user | `~/diet-roster` |
| Where the token is stored | `~/diet-roster/roster/.env` (mode 600) | server |
| Where the sugar log is | `~/diet-roster/sugar_log.csv` | server, **needs a backup** |
| Backup of the log | where / how often | |

> The bot's ownership belongs to one Telegram account. If that person leaves, you cannot recover the bot without them:
> either have them transfer ownership (BotFather → `/mybots` → the bot → *Transfer ownership*) before they go, or create a new bot.

## B. Can the new person run it? (acceptance test, about 20 minutes)

- [ ] They can open the repository / zip and find this folder (`telegram/`) and read [README.md](README.md).
- [ ] `python -m roster validate` prints `OK: 15 days within targets`.
- [ ] `python -m roster cards --out /tmp/cards` draws 15 pictures; they open them and recognise the day, meal and sugar cards.
- [ ] `python -m roster status` on the server shows `channels: ntfy,telegram` and `telegram: token set, chat -100...`.
- [ ] `python -m roster telegram-test` puts a card in the group.
- [ ] They reply to a sugar-check card with a number; within 5 minutes the bot answers and `python -m roster sugar-log` shows it.
- [ ] They send `/today` and `/week` and get pictures back.
- [ ] They can name what **a LOW (< 70) reply** says and where the wording is configured (`targets.yaml` → `safety`).
- [ ] They can find the log of activity: `tail ~/diet-roster/logs/tick.log`.
- [ ] They can **rotate the token** following [04_OPERATIONS_RUNBOOK.md](04_OPERATIONS_RUNBOOK.md) (do it for real once: it takes 2 minutes and proves access to BotFather).
- [ ] They can add and remove a family member.
- [ ] They know **only one machine may run the scheduler** (a second one causes `409 Conflict` and double messages).

## C. Understanding (ask them to explain, in their own words)

- [ ] Why replies take up to 5 minutes (there is no always-running bot).
- [ ] Why the bot must not be a group admin (privacy mode).
- [ ] What happens when Telegram is down but ntfy is up (and the other way round): each channel is remembered separately and retried; nothing is sent twice.
- [ ] Which file is the patient's record (`sugar_log.csv`) and that deleting `state.json` is harmless but deleting the log is not.
- [ ] That readings are visible to every group member and that Telegram group chats are not end-to-end encrypted.

## D. Rebuilding from scratch (if the server is lost)

1. New server: `bash deploy/install.sh` from the latest zip (or `deploy\push.ps1` from a PC). See `deploy/README.md`.
2. Put the same `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` in `roster/.env` (or pass them to the installer on the first run).
3. Restore `sugar_log.csv` next to `state.json`.
4. Stop the old server's scheduler (`bash deploy/uninstall.sh`) if it is still alive.
5. `python -m roster telegram-test`, then check `status`.

## E. Known gaps (so nobody is surprised)

- Not yet exercised against the **real Telegram** in the build session (everything ran against a local stand-in for the Bot API). The first real send is the true acceptance test: do section B before relying on it.
- How the cards look inside the Telegram app on each phone has not been seen; they are plain PNGs with text of 27 px or more.
- No buttons or polls; edited messages are ignored; mg/dL whole numbers only; one patient.
- The plan and texts are general guidance, not medical advice.

**Handover signed off by:** ______________   **on:** ____________
