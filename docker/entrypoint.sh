#!/bin/sh
# Scheduler loop for the diet-roster container (replaces the cron lines of deploy/install.sh).
# Wakes on every 5-minute boundary: `roster tick` sends what is due and not yet sent today (state in /data/state.json),
# so a restart or redeploy never double-sends and catches up on anything less than 45 minutes late.
set -u
cd /data
mkdir -p /data/site /data/output

# Refuse to run with a plan that misses its nutrition targets
python -m roster validate || { echo "plan is invalid, not starting" >&2; exit 1; }
python -m roster status || true

i=0
while true; do
  python -m roster tick || echo "tick reported an error; it will be retried on the next tick"
  if [ $((i % 3)) -eq 0 ]; then
    python -m roster report --quiet --out /data/site/index.html || echo "status page build failed"
  fi
  i=$((i + 1))
  touch /data/.heartbeat
  sleep $((300 - $(date +%s) % 300))
done
