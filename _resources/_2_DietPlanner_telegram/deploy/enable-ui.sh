#!/usr/bin/env bash
# OPTIONAL always-on web page: nginx serves ~/diet-roster/site behind a password (nginx idles at ~3-5 MB RAM).
# Skip this if deploy/view.ps1 (SSH tunnel, nothing resident) is enough for you.
#
#   bash deploy/enable-ui.sh                       # localhost only: reach it with  ssh -L 8088:127.0.0.1:8088 server
#   PUBLIC=1 bash deploy/enable-ui.sh              # listen on all interfaces. Put HTTPS in front first (see README)!
#   Env: PORT (8088)  UI_USER (diet)  UI_PASSWORD (generated)  APP_DIR (~/diet-roster)
set -euo pipefail

APP_DIR="${APP_DIR:-$HOME/diet-roster}"
PORT="${PORT:-8088}"
UI_USER="${UI_USER:-diet}"
WEB_ROOT="/var/www/diet-roster"
LISTEN="127.0.0.1"; [ "${PUBLIC:-0}" = 1 ] && LISTEN="0.0.0.0"

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
sudo_() { if [ "$(id -u)" = 0 ]; then "$@"; else sudo "$@"; fi; }
[ -d "$APP_DIR/site" ] || [ -L "$APP_DIR/site" ] || die "$APP_DIR/site not found: run deploy/install.sh first"
command -v openssl >/dev/null || die "openssl is required (sudo apt-get install -y openssl)"
[ "$(id -u)" = 0 ] || command -v sudo >/dev/null || die "needs root or sudo"

command -v nginx >/dev/null || { echo "Installing nginx ..."; sudo_ apt-get update -qq; sudo_ apt-get install -y -qq nginx; }

# nginx (user www-data) cannot always traverse /home/<user>, so the page lives in /var/www and ~/diet-roster/site links to it
sudo_ mkdir -p "$WEB_ROOT"
sudo_ chown "$(id -un)" "$WEB_ROOT"
if [ ! -L "$APP_DIR/site" ]; then
  cp -a "$APP_DIR/site/." "$WEB_ROOT/" 2>/dev/null || true
  rm -f "$APP_DIR/site/index.html"
  rmdir "$APP_DIR/site"
  ln -s "$WEB_ROOT" "$APP_DIR/site"
fi

PASS="${UI_PASSWORD:-$(openssl rand -base64 12 | tr -d '/+=')}"
HASH="$(openssl passwd -apr1 "$PASS")"
printf '%s:%s\n' "$UI_USER" "$HASH" | sudo_ tee /etc/nginx/diet-roster.htpasswd >/dev/null
sudo_ chgrp www-data /etc/nginx/diet-roster.htpasswd 2>/dev/null || true
sudo_ chmod 640 /etc/nginx/diet-roster.htpasswd

sudo_ tee /etc/nginx/conf.d/diet-roster.conf >/dev/null <<EOF
server {
    listen ${LISTEN}:${PORT};
    server_name _;
    server_tokens off;
    root ${WEB_ROOT};
    index index.html;
    access_log off;
    auth_basic "Diet roster";
    auth_basic_user_file /etc/nginx/diet-roster.htpasswd;
    add_header Cache-Control "no-store";
    location / { try_files \$uri =404; }
}
EOF
sudo_ nginx -t
sudo_ systemctl enable --now nginx >/dev/null 2>&1 || true
sudo_ systemctl reload nginx

cat <<EOF

Web page enabled on ${LISTEN}:${PORT}  (user: ${UI_USER}   password: ${PASS})
  Save the password now; it is not stored anywhere in plain text.
EOF
if [ "$LISTEN" = 127.0.0.1 ]; then
  echo "  View it: ssh -L ${PORT}:127.0.0.1:${PORT} <user>@<server>   then open http://localhost:${PORT}"
else
  echo "  WARNING: basic auth over plain HTTP sends the password unencrypted. Put HTTPS in front (README) before using it from the internet."
  echo "  Open firewall port ${PORT} only if you accept that:  sudo ufw allow ${PORT}/tcp"
fi
