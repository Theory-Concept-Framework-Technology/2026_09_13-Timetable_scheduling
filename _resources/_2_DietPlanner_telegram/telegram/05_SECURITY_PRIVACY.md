# 05 · Security and privacy

## What is sensitive

| Item | Why |
|---|---|
| **Bot token** | A password for the bot: whoever has it can send as the bot, read updates and remove it. Lives only in `roster/.env` (mode 600 on the server) |
| **Sugar readings, meal plan, medicine/exercise reminders** | Health information |
| **Group chat id / user ids** | Not secret on their own, but identify the family group; treated as private config |

## What leaves your machine, and where it goes

| Data | Goes to | Notes |
|---|---|---|
| Each alert (text + picture) | **Telegram's servers**, then to every member's device | Telegram group chats are **cloud chats: encrypted between your app and Telegram, but not end-to-end encrypted**. Telegram can technically read them. Bots cannot use end-to-end "secret chats" |
| Replies and `/commands` | Telegram, then your server | the server pulls them with `getUpdates` |
| Sugar readings | the **group** (everyone sees "112 mg/dL logged by Asha") and `sugar_log.csv` on your server | decide that the family is comfortable with this before enabling it |
| The same alerts on ntfy | ntfy.sh (public) or your own ntfy | separate channel; see `deploy/README.md` |

Nothing is sent to anyone else: no analytics, no third-party service besides Telegram (and ntfy if enabled).

## Who can use the bot

- **Only the configured chat** (`TELEGRAM_CHAT_ID`). A message from any other chat is ignored silently and its text is never logged.
- Inside the chat: if `TELEGRAM_ALLOWED_USER_IDS` is set, **only those people**; if empty, **any member of the group**. A bot's
  trust boundary is therefore the group's membership: keep the group invite-only and review members.
- A bare number is logged only as a **reply to a sugar-check card the bot sent**; stray numbers in the chat are not logged.
- There is no command that deletes data or changes settings, and the bot never runs anything from a message.

## What the bot can see

- With **privacy mode ON** (the default; keep it): only replies to the bot's own messages and `/commands`. It cannot read normal
  conversation.
- **Never make the bot a group admin.** Telegram delivers every message to admin bots, which defeats privacy mode.
- It sees the display first name and numeric user id of whoever writes to it (the first name is stored in the log's `logged_by`).

## How the token is protected in the code

- Kept in the environment / `.env`, never written to `state.json`, `sugar_log.csv`, the crontab, logs, `status` or error messages.
- The token is part of every Bot API URL, and HTTP libraries print URLs in errors, so **all Telegram error text is scrubbed**
  (`telegram.redact`) before it reaches an exception, a log line or the command output. Tests assert this for transport errors,
  API error descriptions, the dispatcher's per-channel results and the scheduler's output.
- `python -m roster telegram-whoami` prints chat and user ids and names but **never message text**.
- `scripts/make_zip.py` refuses to build a zip if any value from a real `.env` (including the token and chat id) appears in a file.
- The installer writes the token into `.env` with mode 600 and never prints it.

## If the token leaks

1. @BotFather → `/revoke` → pick the bot: the old token dies immediately.
2. Put the new token in `roster/.env`.
3. Check the group's member list for anyone you do not know and remove them; review recent bot messages for anything you did not send.
4. Look for the old token in places it may have been pasted (chat, tickets, screenshots, shell history) and delete it there.

## Hardening checklist

- [ ] Group is invite-only; members reviewed
- [ ] Bot is a **member, not admin**; privacy mode on
- [ ] `TELEGRAM_ALLOWED_USER_IDS` set (if only some people should log)
- [ ] `roster/.env` is mode 600 and not in any repository or shared folder
- [ ] Zip/hand-over built with `scripts/make_zip.py` (never copy the folder by hand with `.env` inside)
- [ ] Everyone understands that group chats are not end-to-end encrypted
- [ ] `sugar_log.csv` is backed up somewhere private

*This setup is general guidance for a family, not a medical device. Readings and advice texts do not replace a doctor.*
