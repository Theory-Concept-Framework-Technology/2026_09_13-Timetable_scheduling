#!/usr/bin/env bash
# ONE-TIME preparation of the DigitalOcean droplet so the Jenkins pipeline can deploy. Run as root, safe to re-run:
#     sudo bash deploy/server-setup.sh
# It changes only: swap file (if there is none) and jenkins -> docker group. Telegram needs no inbound port.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run as root: sudo bash $0"; exit 1; }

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

echo "== done. Memory:"; free -m
