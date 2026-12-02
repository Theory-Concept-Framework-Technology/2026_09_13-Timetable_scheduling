# Deploy with Jenkins + Docker (DigitalOcean droplet 143.244.128.22, 1 GB) - Telegram reminders

```
git push ──> Jenkins (on the droplet) ──> Test ─> Build image ─> docker compose up ─> Verify
                                                                      │
                          container "roster": every 5 min sends due alerts as Telegram cards
                          and reads replies (getUpdates) so sugar readings can be logged
Telegram family group  <── outbound HTTPS to api.telegram.org (no inbound port, no domain needed)
```

Files: `Jenkinsfile`, `Dockerfile`, `docker/entrypoint.sh`, `docker-compose.prod.yml`, `deploy/server-setup.sh`.
Footprint: ~50 MB worker, +~15 MB while Pillow draws a card (memory cap 128 MB). Compose project `diet`; nothing else on the droplet is touched.
Bot/group background: [`telegram/`](../telegram/README.md) (setup, architecture, runbook, security).

## 1. One-time server prep
```bash
ssh root@143.244.128.22
sudo bash deploy/server-setup.sh     # swap file if none, jenkins -> docker group (+ Jenkins restart)
```
Two `java` processes listen on 8080 and 8081; check which is Jenkins with `systemctl status jenkins`.

## 2. Create the bot and group (you, in Telegram; see telegram/01_SETUP.md)
1. @BotFather > `/newbot` > copy the token. Keep privacy mode **on**.
2. Create an invite-only family group, add the bot as a normal member (not admin), send `/start@YourBotName` in it.

## 3. Jenkins credentials (Manage Jenkins > Credentials > Global > Add > *Secret text*)
| ID | Value |
|---|---|
| `diet-telegram-token` | the BotFather token (treat as a password) |
| `diet-telegram-chat-id` | `0` on the first build, then the group id (negative number) |

If the repo is private also add a Git credential. Nothing secret is stored in the repo.

## 4. Jenkins job
New Item > **Pipeline** > Pipeline script from SCM > Git > your repo URL, branch `*/main` (or `DietPlanner_v2`), script path `Jenkinsfile`.
Optional: Poll SCM `H/5 * * * *`. Build parameters: `ALLOWED_USER_IDS` (who may log readings; empty = any group member),
`SILENT_MEALS`, `SEND_TEST`, `START_DATE`.

## 5. First build and finding the group id
1. Build with chat id `0`. The Verify stage prints a BOOTSTRAP hint; the worker does not poll Telegram while the id is `0`.
2. In the group send `/start@YourBotName`, then on the droplet:
   ```bash
   docker exec diet-roster-1 python -m roster telegram-whoami
   ```
   It prints the group id and the user ids of people who wrote.
3. Edit `diet-telegram-chat-id` to the group id, set `ALLOWED_USER_IDS` if wanted, rebuild with **SEND_TEST** ticked.
   A "Telegram connected" card arrives in the group. The real alerts follow the plan (06:30 wake, meals, 15:00 / 22:00 sugar
   checks, workout 17:30, Sunday trend, grocery on the 1st). Reply to a sugar-check card with a number (e.g. `112`) to log it
   (answered within 5 min).

## Operations
```bash
docker ps --filter name=diet-                              # roster should be "healthy"
docker logs -f diet-roster-1                               # silent unless something is due
docker exec diet-roster-1 python -m roster status          # today's alerts sent / upcoming / MISSED
docker exec diet-roster-1 python -m roster telegram-test
docker exec diet-roster-1 python -m roster sugar-log
```
- **Change the plan:** edit `roster/roster/data/*.yaml`, push; Jenkins tests, rebuilds and redeploys. State lives in the `diet_roster-data` volume, so redeploys never double-send.
- **Rotate the token:** `/revoke` in BotFather, update `diet-telegram-token`, re-run the job.
- **Roll back:** `docker tag diet-roster:<old> diet-roster:latest`, or re-run an older build.
- **Stop:** `docker compose -p diet -f docker-compose.prod.yml down` (`-v` deletes state and the sugar log).
- Use **one** poller per bot: remove the old cron install (`bash deploy/uninstall.sh`) or Windows task, and stop any other copy using the same token.
- Migrating from the old ntfy stack: the first deploy uses `--remove-orphans`, which removes the `ntfy` container; delete the unused volume with `docker volume rm diet_ntfy-data` and close port 8095 in ufw / the DO firewall if you opened it.

## Security notes
- Telegram cloud chats are not end-to-end encrypted and every group member sees readings (details: `telegram/05_SECURITY_PRIVACY.md`).
- Only the configured group (and `ALLOWED_USER_IDS`) can log readings; everyone else is ignored silently.
- The token appears only in Jenkins and the container environment; the client redacts it from errors and logs.
- Worker runs as a non-root user with a 128 MB cap and publishes no port.

## Not verified
Jenkins stage execution on the droplet, real Telegram delivery (needs your bot token), and free memory during a build on the 1 GB host.
