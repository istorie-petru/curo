#!/usr/bin/env bash
# Installs nginx as the loopback-only router in front of Curo. Idempotent: re-running just re-copies the
# config and reloads. Run by 'curo-ctl network setup', before the tunnel.
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "==> install-nginx.sh must run as root (sudo)." >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SITE_FILE="/etc/nginx/sites-available/curo"

if ! command -v nginx >/dev/null 2>&1; then
  echo "==> Installing nginx..."
  apt-get update -y
  apt-get install -y nginx
else
  echo "==> nginx already installed ($(nginx -v 2>&1))."
fi

echo "==> Installing Curo's path-router site..."
# a site changed by hand is kept beside it (not enabled), so nothing edited there is lost without a copy
if [ -f "$SITE_FILE" ] && ! cmp -s "${SCRIPT_DIR}/curo.nginx.conf.template" "$SITE_FILE"; then
  backup="/etc/nginx/curo-site.bak-$(date +%Y%m%d-%H%M%S)"
  cp -p "$SITE_FILE" "$backup"
  echo "==> The installed site differed from Curo's; the old one is kept as ${backup}."
fi
cp "${SCRIPT_DIR}/curo.nginx.conf.template" "$SITE_FILE"
ln -sf "$SITE_FILE" /etc/nginx/sites-enabled/curo

# Beside Curodav (NGINX_BESIDE=1) nginx is shared: only Curo's site is added, nothing of Curodav's is removed, and a reload
# keeps Curodav's open connections.
if [ "${NGINX_BESIDE:-0}" != 1 ]; then
  # The rate-limit zone only served Radicale (retired in 5.4.1); an old copy goes.
  rm -f /etc/nginx/conf.d/curodav-ratelimit.conf

  if [ -e /etc/nginx/sites-enabled/default ]; then
    echo "==> Removing the stock default site..."
    rm -f /etc/nginx/sites-enabled/default
  fi
fi

echo "==> Validating nginx config..."
if ! nginx -t; then
  if [ "${NGINX_BESIDE:-0}" = 1 ]; then
    rm -f /etc/nginx/sites-enabled/curo
    echo "==> nginx refuses the config with Curo's site; Curo's site is taken out again, Curodav's nginx is as it was." >&2
  fi
  exit 1
fi

if [ "${NGINX_BESIDE:-0}" = 1 ] && systemctl is-active --quiet nginx; then
  echo "==> Reloading nginx (Curodav's site keeps running)..."
  systemctl reload nginx
  echo "==> Done. Curo's site answers on 127.0.0.1:8380."
  exit 0
fi

echo "==> Restarting nginx..."
systemctl enable nginx
systemctl restart nginx

sleep 1
if systemctl is-active --quiet nginx; then
  echo "==> nginx.service is running (loopback :8380 only)."
else
  echo "==> nginx.service failed to start -- check 'journalctl -u nginx -e'." >&2
  exit 1
fi

echo "==> Done. Everything -> :8300, loopback-only."
