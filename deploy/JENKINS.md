# Deploy with Jenkins + Docker (DigitalOcean droplet 143.244.128.22)

```
git push ──> Jenkins (on the droplet) ──> Test ─> Build image ─> docker compose up ─> Verify
                                                                      │
                          ┌───────────────────────────────────────────┴──────────────┐
                          │ container "ntfy"   private push server, port 8095, auth  │
                          │ container "roster" every 5 min: send due alerts to ntfy  │
                          └───────────────────────────────────────────────────────────┘
phone (ntfy app) <── http://143.244.128.22:8095 (login "diet" + private topic)
```

Files: `Jenkinsfile`, `Dockerfile`, `docker/entrypoint.sh`, `docker-compose.prod.yml`, `deploy/server-setup.sh`.
Footprint: ~25 MB (ntfy) + ~50 MB (worker). Nothing else on the droplet is touched; the stack uses compose project `diet`
and port **8095** (22, 80, 443, 8000, 8080, 8081, 8090 are already taken).

> The compose file, the worker and the auth rules were tested locally in Docker (anonymous read/publish refused, token
> publish OK, wrong-topic refused, phone login OK, daily message and grocery attachment delivered). Not yet run on the droplet.

## 1. One-time server prep
```bash
ssh root@143.244.128.22
# get the repo there (or paste the single file) and run:
sudo bash deploy/server-setup.sh
```
It checks port 8095 is free, adds a 2 GB swap file if none exists (1 GB RAM + Jenkins + an image build is tight), adds `jenkins`
to the `docker` group and restarts Jenkins, and opens 8095 in `ufw`. If you use a **DigitalOcean Cloud Firewall**, add an inbound
rule for TCP 8095 in the DO panel (the droplet's ufw is not enough on its own).

Two `java` processes listen on 8080 and 8081; check which is Jenkins with `systemctl status jenkins`. If Jenkins runs in a
container instead, give it the docker socket and the docker CLI + compose plugin.

## 2. Put the code in git
Jenkins needs a repository to pull from (this folder is not one yet). Use a **private** repo: `.claude/` holds chat exports.
```powershell
git init -b main; git add -A; git commit -m "diet roster + docker + jenkins"
git remote add origin <your private repo url>; git push -u origin main
```

## 3. Jenkins credentials (Manage Jenkins > Credentials > Global > Add > *Secret text*)
| ID | Value |
|---|---|
| `diet-ntfy-topic` | a long random topic, e.g. `diet-` + 20 random letters/digits. Treat it like a password |
| `diet-ntfy-password` | password for the ntfy login `diet` (you type it into the phone app) |
| `diet-ntfy-token` | `tk_` + exactly 29 lowercase letters/digits (the worker's API token) |

Generate them, for example in PowerShell:
```powershell
"diet-" + (-join ((48..57)+(97..122) | Get-Random -Count 24 | % {[char]$_}))
"tk_"   + (-join ((48..57)+(97..122) | Get-Random -Count 29 | % {[char]$_}))
```
If the repo is private also add a Git credential (username + token) for it.

## 4. Jenkins job
New Item > **Pipeline** > Pipeline script from SCM > Git > your repo URL, branch `*/main`, script path `Jenkinsfile`.
Optional: Build Triggers > *Poll SCM* `H/5 * * * *`, or a GitHub webhook to `http://143.244.128.22:8080/github-webhook/`.
Build once with **SEND_TEST** ticked. iPhone users also set **UPSTREAM** to `https://ntfy.sh` (instant delivery; only a poll hint
goes through ntfy.sh, never the message).

The Verify stage fails the build unless: ntfy is healthy, anonymous publish is refused (401/403), the token can publish, and the
worker container is running with a valid plan.

## 5. Phone
Install **ntfy** (Android / iPhone) > menu > *Settings > Users > Add*: service URL `http://143.244.128.22:8095`, user `diet`,
your password. Then **+** > topic = the value of `diet-ntfy-topic`, server = `http://143.244.128.22:8095`. The Jenkins test (or the
"Jenkins build N: deploy ok" message from the Verify stage) arrives within seconds; the real alerts follow the schedule (06:30
wake, meals, 15:00 / 22:00 sugar checks, grocery list on the 1st).

## Operations
```bash
docker ps --filter name=diet-                              # both containers should be "healthy"
docker logs -f diet-roster-1                               # worker activity (silent unless something is due)
docker exec diet-roster-1 python -m roster status          # today's alerts sent / upcoming / MISSED
docker exec diet-roster-1 python -m roster test-notify
```
- **Change the plan:** edit `roster/roster/data/*.yaml`, push; Jenkins tests, rebuilds and redeploys. Sent-alert state lives in the
  `diet_roster-data` volume, so a redeploy never double-sends.
- **Rotate the password / topic / token:** edit the Jenkins credential and re-run the job. After a topic change, resubscribe on the phone.
- **Roll back:** images are tagged by build number: `docker tag diet-roster:<old> diet-roster:latest`, or re-run an older build.
- **Stop everything:** `docker compose -p diet -f docker-compose.prod.yml down` (add `-v` to delete state and message cache).
- Use **one** scheduler: if the old cron install (`deploy/install.sh`) or the Windows task is active, remove it (`bash deploy/uninstall.sh`) or every alert arrives twice.

## Security notes
- **HTTP, not HTTPS.** The phone's password and messages cross the internet unencrypted on port 8095. The topic and login stop strangers
  from *reading or publishing*, but not from sniffing the network. The droplet already runs something on 80/443 (probably a reverse
  proxy): with a domain name pointed at the droplet, add a host rule there that forwards to `127.0.0.1:8095` (websocket upgrade on), set
  `NTFY_BASE_URL` to the https URL in the Jenkinsfile, and drop the `ports:` mapping to `127.0.0.1:8095:80`. Without a domain, treat
  the content (meal plan, sugar-check reminders) as low sensitivity or tunnel over SSH.
- The messages contain a diet plan and sugar-check reminders, not readings. No secret is stored in the repo: all three secrets live in Jenkins.
- Containers: worker runs as a non-root user and each has a 128 MB memory cap.

## Not verified
Jenkins stage execution itself (the shell steps were run by hand in Docker locally with the same commands), the droplet's Docker/Jenkins
versions, free memory during a build, and iPhone delivery through `UPSTREAM`.
