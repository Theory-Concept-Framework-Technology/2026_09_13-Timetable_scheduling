#!/usr/bin/env bash
# Installs the diet-roster alert pipeline for the CURRENT user on a small Linux server (1 GB is plenty, ~50 MB used).
# Safe to re-run: updates the code, keeps your .env and state, replaces only its own crontab block.
#
#   bash deploy/install.sh [--yes] [--no-test] [--start-date YYYY-MM-DD]
#
# Env overrides: APP_DIR (default ~/diet-roster)  PYTHON (default python3)
#                NTFY_URL (default https://ntfy.sh)  NTFY_TOPIC (default: generated)
set -euo pipefail

APP_DIR="${APP_DIR:-$HOME/diet-roster}"
PYTHON="${PYTHON:-python3}"
BUNDLE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ASSUME_YES=0; SEND_TEST=1; START_DATE=""

while [ $# -gt 0 ]; do
  case "$1" in
    --yes|-y) ASSUME_YES=1 ;;
    --no-test) SEND_TEST=0 ;;
    --start-date) START_DATE="${2:?--start-date needs YYYY-MM-DD}"; shift ;;
    -h|--help) sed -n '2,10p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

say()  { printf '\n== %s\n' "$*"; }
warn() { printf 'WARNING: %s\n' "$*" >&2; }
die()  { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
sudo_() { if [ "$(id -u)" = 0 ]; then "$@"; elif command -v sudo >/dev/null; then sudo "$@"; else return 1; fi; }

[ -d "$BUNDLE/roster" ] || die "roster/ not found next to deploy/ (looked in $BUNDLE)"
command -v crontab >/dev/null || die "crontab not found. Install cron:  sudo apt-get install -y cron"
command -v "$PYTHON" >/dev/null || die "$PYTHON not found. Install it:  sudo apt-get install -y python3 python3-venv"
"$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
  || die "Python 3.10+ required (found $("$PYTHON" -V 2>&1))"

# ---- 1. code ---------------------------------------------------------------------------------
say "Copying the roster package to $APP_DIR"
mkdir -p "$APP_DIR/logs" "$APP_DIR/site"
# tar pipe instead of rsync (not always installed); never overwrite the server's own .env
tar -C "$BUNDLE" --exclude='.env' --exclude='output' --exclude='.venv' --exclude='__pycache__' \
    --exclude='*.egg-info' --exclude='.pytest_cache' --exclude='tests' -cf - roster | tar -C "$APP_DIR" -xf -

# ---- 2. virtualenv + install -------------------------------------------------------------------
say "Creating the virtualenv and installing dependencies"
if [ ! -d "$APP_DIR/.venv" ]; then
  if ! "$PYTHON" -m venv "$APP_DIR/.venv" 2>/dev/null; then
    warn "python3-venv missing, trying to install it (needs sudo)"
    sudo_ apt-get update -qq && sudo_ apt-get install -y -qq python3-venv \
      || die "Could not install python3-venv. Run:  sudo apt-get install -y python3-venv   then re-run this script."
    rm -rf "$APP_DIR/.venv"; "$PYTHON" -m venv "$APP_DIR/.venv"
  fi
fi
VENV_PY="$APP_DIR/.venv/bin/python"; [ -x "$VENV_PY" ] || VENV_PY="$APP_DIR/.venv/Scripts/python.exe"
# Pillow (for the Telegram image cards) is installed only when a Telegram bot token is configured
EXTRAS=""
if [ -n "${TELEGRAM_BOT_TOKEN:-}" ] || grep -qs '^TELEGRAM_BOT_TOKEN=.\+' "$APP_DIR/roster/.env"; then EXTRAS="[cards]"; fi
"$VENV_PY" -m pip install -q --disable-pip-version-check "$APP_DIR/roster$EXTRAS" \
  || die "pip install failed (Telegram cards need Pillow; see telegram/01_SETUP.md)"
"$VENV_PY" -m pip install -q --disable-pip-version-check --force-reinstall --no-deps "$APP_DIR/roster"  # fresh code

# ---- 3. settings (.env, created once) ------------------------------------------------------------
ENV_FILE="$APP_DIR/roster/.env"
if [ ! -f "$ENV_FILE" ]; then
  say "Creating $ENV_FILE with a private ntfy topic"
  TOPIC="${NTFY_TOPIC:-diet-$("$VENV_PY" -c 'import secrets; print(secrets.token_urlsafe(18))')}"
  umask 077
  {
    if [ -n "${TELEGRAM_BOT_TOKEN:-}" ]; then echo "ROSTER_CHANNELS=ntfy,telegram"; else echo "ROSTER_CHANNELS=ntfy"; fi
    echo "NTFY_URL=${NTFY_URL:-https://ntfy.sh}"
    echo "NTFY_TOPIC=$TOPIC"
    echo "NTFY_TOKEN=${NTFY_TOKEN:-}"
    echo "ROSTER_STATE_FILE=$APP_DIR/state.json"
    [ -n "$START_DATE" ] && echo "ROSTER_START_DATE=$START_DATE"
    if [ -n "${TELEGRAM_BOT_TOKEN:-}" ]; then   # optional: see telegram/01_SETUP.md (the token is never printed)
      echo "TELEGRAM_BOT_TOKEN=$TELEGRAM_BOT_TOKEN"
      echo "TELEGRAM_CHAT_ID=${TELEGRAM_CHAT_ID:-}"
      echo "TELEGRAM_ALLOWED_USER_IDS=${TELEGRAM_ALLOWED_USER_IDS:-}"
      echo "STATUS_URL=${STATUS_URL:-}"
    fi
  } > "$ENV_FILE"
  chmod 600 "$ENV_FILE"
else
  say "Keeping existing $ENV_FILE"
  grep -q '^ROSTER_STATE_FILE=' "$ENV_FILE" || echo "ROSTER_STATE_FILE=$APP_DIR/state.json" >> "$ENV_FILE"
  if [ -n "$START_DATE" ]; then
    grep -v '^ROSTER_START_DATE=' "$ENV_FILE" > "$ENV_FILE.tmp" || true
    echo "ROSTER_START_DATE=$START_DATE" >> "$ENV_FILE.tmp" && mv "$ENV_FILE.tmp" "$ENV_FILE" && chmod 600 "$ENV_FILE"
  fi
fi
set -a; . "$ENV_FILE"; set +a

# ---- 4. check the plan -----------------------------------------------------------------------------
say "Validating the plan"
( cd "$APP_DIR/roster" && "$VENV_PY" -m roster validate )

# ---- 5. cron: one tick every 5 minutes (own marked block, replaced on re-run) ----------------------------
say "Installing the cron jobs (alerts every 5 minutes, status page every 15)"
LOG="$APP_DIR/logs/tick.log"
BLOCK="# BEGIN diet-roster (managed by deploy/install.sh)
*/5 * * * * cd \"$APP_DIR/roster\" && \"$VENV_PY\" -m roster tick >> \"$LOG\" 2>&1
*/15 * * * * cd \"$APP_DIR/roster\" && \"$VENV_PY\" -m roster report --quiet --out \"$APP_DIR/site/index.html\" >> \"$LOG\" 2>&1
15 3 * * 0 tail -n 1000 \"$LOG\" > \"$LOG.tmp\" && mv \"$LOG.tmp\" \"$LOG\"
# END diet-roster"
{ crontab -l 2>/dev/null | sed '/# BEGIN diet-roster/,/# END diet-roster/d' || true; printf '%s\n' "$BLOCK"; } | crontab -
crontab -l | grep -q 'roster.*tick' || die "crontab was not updated"
( cd "$APP_DIR/roster" && "$VENV_PY" -m roster report --quiet --out "$APP_DIR/site/index.html" ) || warn "could not build the status page"
if command -v systemctl >/dev/null 2>&1; then
  systemctl is-active --quiet cron 2>/dev/null || systemctl is-active --quiet crond 2>/dev/null \
    || warn "cron service does not look active. Start it:  sudo systemctl enable --now cron"
fi

# ---- 6. subscribe + test message ---------------------------------------------------------------------------
cat <<EOF

== Almost done: subscribe on your phone
   1. Install the free "ntfy" app (Android: Play Store / F-Droid, iPhone: App Store).
   2. Tap +  ->  Subscribe to topic:  ${NTFY_TOPIC}
      Server: ${NTFY_URL}$( [ "${NTFY_URL}" = "https://ntfy.sh" ] && echo "  (default)" )
   Keep the topic private: with public ntfy.sh, anyone who knows the name can read the messages.
EOF

if [ "$SEND_TEST" = 1 ]; then
  if [ "$ASSUME_YES" != 1 ]; then read -r -p $'\nPress Enter once you are subscribed, to send a test message (Ctrl-C to skip) ' _; fi
  say "Sending a test message"
  ( cd "$APP_DIR/roster" && "$VENV_PY" -m roster test-notify ) || warn "test message failed; check NTFY_URL / network"
fi

say "Status (alerts are sent automatically from the next 5-minute tick)"
( cd "$APP_DIR/roster" && "$VENV_PY" -m roster status )
cat <<EOF

Useful commands (run in $APP_DIR/roster):
  $VENV_PY -m roster status          # what was sent today / what is next / MISSED
  $VENV_PY -m roster send --alert lunch --dry-run
  tail -f $LOG                       # activity log (silent when nothing is due)
  bash $BUNDLE/deploy/uninstall.sh   # remove the cron job
Edit settings in $ENV_FILE (channels, topic, start date). Changes apply at the next tick.
EOF
