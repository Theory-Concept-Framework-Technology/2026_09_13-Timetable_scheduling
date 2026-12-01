#!/usr/bin/env bash
# Stops the alerts: removes only the diet-roster block from the current user's crontab.
# Keeps ~/diet-roster (code, .env, logs) and the state file; delete them yourself for a full removal.
set -euo pipefail
command -v crontab >/dev/null || { echo "crontab not found" >&2; exit 1; }
if crontab -l 2>/dev/null | grep -q '# BEGIN diet-roster'; then
  crontab -l | sed '/# BEGIN diet-roster/,/# END diet-roster/d' | crontab -
  echo "Removed the diet-roster cron job. Alerts have stopped."
else
  echo "No diet-roster cron job found."
fi
