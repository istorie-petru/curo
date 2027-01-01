# curo-ctl, apps part: the web apps (Curotrack, Curosound, Curocast, Pineart and the players). They live only under Curo's one
# address, each at a path of its own (/sound, /pineart); there is no host name per app (decision of 2026-12-27).
# Sourced by scripts/curo-ctl, never run on its own.

WEB_APP_PATHS=(curotrack sound curocast pineart)  # web_apps.py's pages, in its order (Library and Movies live in Tracker's since Curo 7)

apps_usage() {
  err "Usage: curo-ctl apps [list]. Web apps live under Curo's address: /sound, /pineart; Settings, Web apps switches them."
  exit 2
}

apps_list() {
  local base p
  base="$(deploy_var DOMAIN_APP)"
  if [ -f "$DEPLOY_ENV_FILE" ] && [ ! -r "$DEPLOY_ENV_FILE" ]; then
    row apps "?" "run with sudo to see"
    return 0
  fi
  if [ -n "$base" ]; then base="https://${base}"; else base="http://<this server>:${TARGET_PORT}"; fi
  row main on "${base}/"
  for p in "${WEB_APP_PATHS[@]}"; do row "$p" path "${base}/${p}"; done
}
