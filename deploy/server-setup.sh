#!/usr/bin/env bash
# ONE-TIME preparation of the DigitalOcean droplet so the Jenkins pipeline can deploy. Run as root, safe to re-run:
#     sudo bash deploy/server-setup.sh
# It changes only: swap file (if there is none), jenkins -> docker group, firewall port 8095 (if ufw is active).
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root: sudo bash $0"; exit 1; }
NTFY_PORT="${NTFY_PORT:-8095}"

echo "== what is listening now"
ss -tuln | awk 'NR==1 || /LISTEN/ {print $5}' | grep -E ":${NTFY_PORT}\$" && { echo "port ${NTFY_PORT} is already in use: set NTFY_PORT=<free port> here and in the Jenkinsfile + docker-compose.prod.yml"; exit 1; } || echo "port ${NTFY_PORT} is free"

echo "== docker"
command -v docker >/dev/null || { echo "docker is missing"; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "docker compose plugin is missing:  apt-get install -y docker-compose-plugin"; exit 1; }

echo "== swap (1 GB RAM + Jenkins + builds needs it)"
if [ "$(swapon --show --noheadings | wc -l)" -eq 0 ]; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  echo "created 2G /swapfile"
else
  swapon --show
fi

echo "== jenkins user -> docker group"
if id jenkins >/dev/null 2>&1; then
  usermod -aG docker jenkins
  systemctl restart jenkins 2>/dev/null && echo "jenkins restarted (group change needs it)" \
    || echo "could not restart a 'jenkins' systemd unit: restart Jenkins yourself so it picks up the docker group"
else
  echo "no local 'jenkins' user found. If Jenkins runs in a container, mount /var/run/docker.sock and install the docker CLI + compose plugin in it."
fi

echo "== firewall"
if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  ufw allow "${NTFY_PORT}/tcp" comment 'ntfy'
else
  echo "ufw not active; if you use a DigitalOcean Cloud Firewall, add an inbound TCP ${NTFY_PORT} rule in the DO panel"
fi

echo "== done. Memory:"; free -m
