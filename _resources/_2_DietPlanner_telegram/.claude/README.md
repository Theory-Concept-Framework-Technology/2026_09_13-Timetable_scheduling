# .claude: project memory for humans and Claude

```
.claude/
  plans/      Approved implementation plans, named <date>_<topic>.md
  docs/       Snapshot copies of READMEs (the live ones are at the repo root / in each folder)
  sessions/   One folder per Claude Code session: <start-date>_<session-id-prefix>/
                conversation.md   readable user/assistant text (safe to share after a skim)
                transcript.jsonl  raw transcript incl. tool output (git-ignored: may hold personal details)
  scripts/    export_sessions.py: refresh sessions/ from ~/.claude/projects/<this project>/
```

Refresh after any new session (it overwrites the existing exports):

```
python .claude/scripts/export_sessions.py
```

## Plans so far
| Date | Plan | Outcome |
|---|---|---|
| 2026-11-27 | Sales leads + residue modules, LP (standalone/integrated), dashboard, Postgres + Keycloak + Casbin | Built here, later moved to `../_3_OmniScheduler` (see `docs/ref_ops-platform_README_now-in-_3_OmniScheduler.md`). No plan file: that work was done without plan mode. |
| 2026-11-30 | [Diabetic veg roster + daily alerts (ntfy/WhatsApp) + separate Airflow](plans/2026-11-30_roster-alerts-airflow.md) | Built in `roster/`, `airflow/`, `notify/`, `scripts/` |
| 2026-12-01 | [Telegram channel: picture cards, reply-to-log sugar, KT folder](plans/2026-12-01_telegram-channel.md) | Built in `roster/roster/{telegram,cards,inbox,sugarlog}.py`, `telegram/` (KT folder) |
