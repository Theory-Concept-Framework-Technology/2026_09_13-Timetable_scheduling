# 01 · Setup (about 15 minutes)

You need: a Telegram account, the family group (or create one), and a place the roster runs (the server, or your PC for a
test). You do **not** need a domain, an open port, or to host anything for Telegram.

## 1. Create the bot (BotFather)

1. In Telegram search for **@BotFather** (the verified one) and open it.
2. Send `/newbot`. Give it a display name (e.g. *Diet Roster*) and a username that **ends in `bot`** (e.g. `DietRosterFamilyBot`).
3. BotFather replies with a **token** that looks like `123456789:AAH...`. **That token is a password**: anyone who has it
   controls the bot. Do not paste it in chats, screenshots, tickets or the repo.
4. Recommended: send `/setcommands`, choose your bot, and paste:
   ```
   sugar - Log a reading, e.g. /sugar 112 fasting
   today - Today's alerts
   week - Your last 7 days
   help - How it works
   ```
5. **Leave privacy mode on** (it is on by default; check with `/setprivacy` → *Enable*). With it on, the bot in a group only
   receives **replies to its own messages and /commands**, not everything people write. That is exactly what logging needs
   and it keeps the bot out of normal family chat.

## 2. Put the bot in the family group

1. Create the group (or use the existing one). Make it **invite-only**: it will contain health readings.
2. Add the bot as a **normal member**. **Do not make it an admin**: Telegram delivers *every* group message to admin
   bots, which defeats privacy mode.
3. In the group, send `/start@YourBotUsername` once so the bot has an update to see.

## 3. Find the ids

Put the token in `roster/.env` (on the machine that runs the roster), then ask the bot what it can see:

```
TELEGRAM_BOT_TOKEN=123456789:AAH...
```
```
python -m roster telegram-whoami
```
Example output (a group, and the person who wrote in it):
```
chat id -1001234567890  (supergroup: Family diet)   user id 4242424242  (Asha)
Put the group's chat id in TELEGRAM_CHAT_ID and the people allowed to log in TELEGRAM_ALLOWED_USER_IDS.
```
"No recent messages" means nobody has written since the bot joined, so send `/start@YourBotUsername` again and retry
(Telegram keeps updates for 24 hours only).

## 4. Settings in `roster/.env`

| Setting | Value |
|---|---|
| `ROSTER_CHANNELS` | `ntfy,telegram` (both) or `telegram` (only Telegram) |
| `TELEGRAM_BOT_TOKEN` | the token from BotFather |
| `TELEGRAM_CHAT_ID` | the group's id from `telegram-whoami` (negative number) |
| `TELEGRAM_ALLOWED_USER_IDS` | optional, comma-separated user ids who may log readings; **empty = any member of the group** |
| `TELEGRAM_SILENT_MEALS` | `true` = meal alerts arrive without sound; sugar checks always notify. Useful in a busy family group |
| `STATUS_URL` | optional https link; adds an "Open status page" button under each card |

The file is private (mode 600 on the server). The installer can write these for you on a first install:
`TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... bash deploy/install.sh` (it also installs Pillow automatically).

## 5. Install the picture library

Cards need **Pillow**. The installer adds it when a bot token is configured. Manually:
```
pip install "diet-roster[cards]"      # or:  pip install pillow
```
Without Pillow the bot still works, but sends text instead of pictures (a warning is logged).

## 6. Test

```
python -m roster telegram-test        # a "Telegram connected" card arrives in the group
python -m roster send --alert lunch   # a real lunch card
python -m roster status               # shows telegram: token set, chat ...
```
Then reply to the sugar-check card in the group with a number (e.g. `118`). Within 5 minutes the bot answers and the reading
appears in `python -m roster sugar-log`.

If something fails, the message names the Telegram error without ever printing the token. See
[04_OPERATIONS_RUNBOOK.md](04_OPERATIONS_RUNBOOK.md#troubleshooting).

## 7. Go live

Nothing else to do on a server that already runs the roster: the 5-minute job picks up the new channel on its next run. On a
fresh server use the installer in [`deploy/`](../deploy/README.md). Keep **one** machine running the scheduler: two machines
polling the same bot conflict with each other (see the runbook).
