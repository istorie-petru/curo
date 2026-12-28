# curo-ctl, takeover part: Curo replaces the Curodav that runs on this host, for good, and can give it back.
#   takeover --check   reads only: what would change (Curodav's services, its addresses, its nginx site, the ports, the files the
#                      two still share)
#   takeover [--yes]   Curodav's addresses on its own tunnel lead to Curo (no new tunnel, no Cloudflare login); its old app hosts
#                      (pineart.<zone>) redirect to their path under the main address; Curodav's nginx site and services stop;
#                      the files Curo shares with Curodav (hard links from the import) become Curo's. /srv/curodav is never
#                      changed or deleted, Curo is never restarted, so nobody is signed out of it.
#   takeover --undo    puts it all back from the record in shared/takeover: the tunnel's config, nginx, the files' owners and
#                      Curodav's services. Curo keeps running at its own address.
# Sourced by scripts/curo-ctl, never run on its own.

CURODAV_BASE="${CURODAV_BASE:-/srv/curodav}"
TAKEOVER_DIR="${SHARED_DIR}/takeover"
TAKEOVER_STATE="${TAKEOVER_DIR}/state"
SYSTEMD_DIR="${SYSTEMD_DIR:-/etc/systemd/system}"
NGINX_AVAILABLE="${NGINX_AVAILABLE:-/etc/nginx/sites-available}"
NGINX_ENABLED="${NGINX_ENABLED:-/etc/nginx/sites-enabled}"
TAKEOVER_SITE_NAME="curo-takeover"
# Curodav's own services, as its curodav-ctl writes them: the app (its Syncthing and its backups run inside it), the watchdog,
# the read-aloud voices; radicale only on a Curodav from before 5.4.1.
CURODAV_UNIT_GLOBS=("curodav*.service" "curodav*.timer" "radicale.service")
# Curodav's app hosts (APP_<NAME> in its deploy.env, or the first label of the host) and where each is under Curo's address.
TAKEOVER_PATHS="sound:/sound pineart:/pineart captures:/pineart plack:/curofinn"

takeover_usage() {
  err "Usage: curo-ctl takeover [--final] --check | takeover [--yes] | takeover --undo [--yes] | takeover --final"
  err "  --final  takes over and then removes Curodav for good: only the container's snapshot brings it back"
  exit 2
}

cmd_takeover() {
  local mode=run yes=0 final=0 a
  for a in "$@"; do
    case "$a" in
      --check) mode=check ;;
      --undo) mode=undo ;;
      --final) final=1 ;;
      --yes) yes=1 ;;
      *) takeover_usage ;;
    esac
  done
  require_root
  case "$mode:$final" in
    check:0) log "takeover --check: reads only, nothing is changed."; takeover_check ;;
    check:1) log "takeover --final --check: reads only, nothing is changed. It lists the takeover, then what --final removes."
             TAKEOVER_FINAL=1; takeover_check; takeover_final_check ;;
    undo:*) takeover_undo "$yes" ;;
    run:0) takeover_run "$yes" ;;
    run:1) log "takeover --final: Curo takes over, then Curodav is removed for good (you are asked to type remove first)."
           takeover_final ;;
  esac
}

takeover_done() { [ -f "$TAKEOVER_STATE" ] && grep -q '^DONE=' "$TAKEOVER_STATE"; }
takeover_var() { file_var "$TAKEOVER_STATE" "$1"; }
CURODAV_USER="${CURODAV_USER:-curodav}"
# Curodav's user: only its files are handed over (the import gave Curo the rest already; root's own files stay root's).
curodav_uid() { id -u "$CURODAV_USER"; }

# Curodav's units present on this host, one per line.
curodav_units() {
  local g f
  for g in "${CURODAV_UNIT_GLOBS[@]}"; do
    for f in "$SYSTEMD_DIR"/$g; do if [ -f "$f" ]; then basename "$f"; fi; done
  done | sort -u
}

# A route of the tunnel that leads to Curodav: its nginx (8080) or the app itself (8000).
curodav_service() { [[ "$1" =~ ^https?://(127\.0\.0\.1|localhost):(8080|8000)/?$ ]]; }

# Curodav's hosts on the tunnel, one per line.
curodav_hosts() {
  local host service
  while read -r host service; do
    [ -n "$host" ] && curodav_service "$service" && echo "$host"
  done < <(cloudflared_rules "$CLOUDFLARED_CONFIG")
  return 0
}

# Curodav's main address: DOMAIN_APP in its deploy.env, else its first host on the tunnel.
curodav_main() {
  local main
  main="$(file_var "$CURODAV_DEPLOY_ENV" DOMAIN_APP)"
  [ -n "$main" ] || main="$(curodav_hosts | head -n1)"
  echo "$main"
}

# Where a Curodav host leads under Curo's address: "" for the main one, else the path of its app ("/" when unknown).
takeover_path() {
  local host="$1" main="$2" pair name path
  [ "$host" = "$main" ] && return 0
  for pair in $TAKEOVER_PATHS; do
    name="${pair%%:*}"; path="${pair#*:}"
    if [ "$(file_var "$CURODAV_DEPLOY_ENV" "APP_$(echo "$name" | tr a-z A-Z)")" = "$host" ]; then echo "$path"; return 0; fi
  done
  for pair in $TAKEOVER_PATHS; do
    name="${pair%%:*}"; path="${pair#*:}"
    if [ "${host%%.*}" = "$name" ]; then echo "$path"; return 0; fi
  done
  echo "/"
}

# The folders whose files become Curo's: its data, and its book library unless that is still in Curodav's folder.
takeover_folders() {
  local lib
  echo "$DATA_DIR"
  lib="$(env_var CURO_LIBRARY_PATH)"
  if [ -n "$lib" ] && [ -d "$lib" ] && [[ "$(readlink -f "$lib")/" != "$(readlink -f "$CURODAV_BASE")/"* ]] && [[ "$lib/" != "$DATA_DIR/"* ]]; then
    echo "$lib"
  fi
}

takeover_library_left() {
  local lib
  lib="$(env_var CURO_LIBRARY_PATH)"
  [ -n "$lib" ] && [ -d "$CURODAV_BASE" ] && [[ "$(readlink -f "$lib")/" == "$(readlink -f "$CURODAV_BASE")/"* ]] && echo "$lib"
  return 0
}

# --check: reads only.
takeover_check() {
  local about="${1:-}" main hosts h path u units folders n linked lib
  if takeover_done; then
    log "Curo took over from Curodav on $(takeover_var DONE); 'sudo curo-ctl takeover --undo' gives it back."
    return 0
  fi
  [ -d "$CURODAV_BASE" ] || [ -n "$(curodav_units)" ] || { log "No Curodav on this host; there is nothing to take over."; return 0; }
  main="$(curodav_main)"
  hosts="$(curodav_hosts)"
  if [ "$about" = run ]; then log "What changes:"; else log "What 'sudo curo-ctl takeover' would change (nothing is changed now):"; fi
  echo
  echo "  Curodav's services stop and stay off:"
  units="$(curodav_units)"
  if [ -n "$units" ]; then
    for u in $units; do
      printf '    %-28s %s, %s\n' "$u" "$(systemctl is-enabled "$u" 2>/dev/null || true)" "$(systemctl is-active "$u" 2>/dev/null || true)"
    done
    echo "    (Curodav's Syncthing and its backups run inside curodav.service and stop with it.)"
  else
    echo "    none found in ${SYSTEMD_DIR}"
  fi
  echo
  echo "  Addresses, on the same tunnel (no new tunnel, no Cloudflare login):"
  if [ -z "$hosts" ]; then
    echo "    ${CLOUDFLARED_CONFIG} routes nothing to Curodav (8080 or 8000)."
  fi
  for h in $hosts; do
    path="$(takeover_path "$h" "$main")"
    if [ -z "$path" ]; then echo "    https://${h}/  ->  Curo (the main address from now on)"
    else echo "    https://${h}/  ->  redirect to https://${main}${path}"; fi
  done
  [ -z "$(deploy_var DOMAIN_APP)" ] || [ "$(deploy_var DOMAIN_APP)" = "$main" ] || echo "    https://$(deploy_var DOMAIN_APP)/  ->  Curo, as now"
  echo
  echo "  nginx:"
  [ -e "${NGINX_ENABLED}/curodav" ] && echo "    Curodav's site (${NGINX_ENABLED}/curodav, 127.0.0.1:8080) is switched off; the file stays."
  [ -n "$hosts" ] && echo "    ${NGINX_AVAILABLE}/${TAKEOVER_SITE_NAME} is added for the redirects; Curo's own site stays as it is."
  echo
  echo "  Ports: 8000 (Curodav), 8080 (its nginx) and 22000 (its Syncthing) are freed."
  echo "         Curo stays on 8300, nginx 8380, Syncthing $(sync_port): paired computers keep their pairing."
  echo
  echo "  Files Curo still shares with Curodav:"
  folders="$(takeover_folders)"
  n=0; linked=0
  if curodav_uid >/dev/null 2>&1; then
    # shellcheck disable=SC2086
    n="$(find $folders -xdev -uid "$(curodav_uid)" -printf . 2>/dev/null | wc -c || true)"
    # shellcheck disable=SC2086
    linked="$(find $folders -xdev -uid "$(curodav_uid)" -type f -links +1 -printf . 2>/dev/null | wc -c || true)"
  fi
  echo "    ${n} files and folders in $(echo $folders | sed 's/ /, /g') are Curodav's (${linked} of them hard links to its files)."
  echo "    They become Curo's (owner only, nothing is copied), so tag edits work; --undo gives them back."
  lib="$(takeover_library_left)"
  [ -z "$lib" ] || echo "    The book library ${lib} is Curodav's folder (import --library=share): it stays as it is; Curo reads it."
  echo
  [ "${TAKEOVER_FINAL:-0}" = 1 ] || echo "  ${CURODAV_BASE} is not changed or deleted."
  echo "  Curo is not restarted: nobody is signed out of it."
  echo "  Curodav's sign-ins end with Curodav: sign in to Curo at https://${main}/ with Curo's account."
  echo
  [ "$about" = run ] || log "Nothing was changed. 'sudo curo-ctl takeover' does it; 'sudo curo-ctl takeover --undo' gives it back."
}

# The tunnel's config with Curodav's routes led to Curo's nginx, on stdout.
takeover_rewrite_config() {
  python3 -I - "$CLOUDFLARED_CONFIG" "http://127.0.0.1:${NGINX_PORT}" <<'PY'
import re, sys
path, curo = sys.argv[1], sys.argv[2]
CURODAV = re.compile(r"^(\s*-?\s*service:\s*)['\"]?https?://(127\.0\.0\.1|localhost):(8080|8000)/?['\"]?(\s*(#.*)?)$")
out = []
for line in open(path, encoding="utf-8").read().splitlines():
    m = CURODAV.match(line)
    out.append(m.group(1) + curo + (m.group(4) or "") if m else line)
print("\n".join(out))
PY
}

# Puts a new tunnel config in place: checked by cloudflared first, the tunnel restarted, the old one back if it does not come up.
takeover_put_config() {
  local new="$1" before
  if cmp -s "$CLOUDFLARED_CONFIG" "$new"; then return 0; fi
  cloudflared tunnel --config "$new" ingress validate >/dev/null || { err "cloudflared refuses the new routes; the tunnel was not changed."; return 1; }
  before="$(mktemp)"
  cp -p "$CLOUDFLARED_CONFIG" "$before"
  cat "$new" > "$CLOUDFLARED_CONFIG"  # keeps the file's owner and mode
  log "Restarting the tunnel (the public address pauses for a few seconds)..."
  systemctl restart cloudflared.service
  sleep 3
  if ! systemctl is-active --quiet cloudflared.service; then
    cat "$before" > "$CLOUDFLARED_CONFIG"
    systemctl restart cloudflared.service
    rm -f "$before"
    err "The tunnel did not come back with the new routes; its config is as it was. 'journalctl -u cloudflared -e' says why."
    return 1
  fi
  rm -f "$before"
}

takeover_site() {
  local main="$1" h path
  echo "# ${TAKEOVER_SITE_NAME} -- written by 'curo-ctl takeover': Curodav's old app addresses lead to their place under Curo's."
  echo "# 'curo-ctl takeover --undo' takes it away."
  for h in $(curodav_hosts); do
    path="$(takeover_path "$h" "$main")"
    [ -n "$path" ] || continue
    printf 'server {\n    listen 127.0.0.1:%s;\n    server_name %s;\n    return 301 https://%s%s$request_uri;\n}\n' "$NGINX_PORT" "$h" "$main" "${path%/}"
  done
}

nginx_reload() {
  nginx -t >/dev/null 2>&1 || { err "nginx refuses its configuration: $(nginx -t 2>&1 | tail -n1)"; return 1; }
  systemctl reload nginx
}

takeover_run() {
  local yes="$1" main old_domain old_proxy u tmp
  if takeover_done; then
    log "Curo already took over from Curodav on $(takeover_var DONE); nothing to do. 'sudo curo-ctl takeover --undo' gives it back."
    return 0
  fi
  [ -f "$CLOUDFLARED_CONFIG" ] || { err "No ${CLOUDFLARED_CONFIG}: there is no tunnel of Curodav's to take over."; exit 1; }
  main="$(curodav_main)"
  [ -n "$main" ] || { err "No Curodav address found (in ${CURODAV_DEPLOY_ENV} or on the tunnel); nothing was changed."; exit 1; }
  if ! curl -fsS -m 5 -o /dev/null "http://127.0.0.1:${TARGET_PORT}${HEALTH_PATH}" 2>/dev/null; then
    err "Curo does not answer on 127.0.0.1:${TARGET_PORT}; it must run before it takes Curodav's place. Nothing was changed."
    exit 1
  fi
  takeover_check run
  if [ "$yes" -ne 1 ]; then
    read -r -p "Type 'yes' to let Curo take Curodav's place: " a
    [ "${a:-}" = yes ] || { err "Aborted; nothing was changed."; exit 1; }
  fi
  old_domain="$(deploy_var DOMAIN_APP)"
  old_proxy="$(deploy_var PROXY_MODE)"
  rm -rf "$TAKEOVER_DIR"
  install -d -m 0700 "$TAKEOVER_DIR"
  cp -p "$CLOUDFLARED_CONFIG" "${TAKEOVER_DIR}/config.yml"
  {
    echo "MAIN=${main}"
    echo "OLD_DOMAIN=${old_domain}"
    echo "OLD_PROXY=${old_proxy}"
  } > "$TAKEOVER_STATE"
  : > "${TAKEOVER_DIR}/units"
  for u in $(curodav_units); do
    echo "${u} $(systemctl is-enabled --quiet "$u" 2>/dev/null && echo enabled || echo disabled) $(systemctl is-active --quiet "$u" 2>/dev/null && echo active || echo inactive)" >> "${TAKEOVER_DIR}/units"
  done

  # 1. the addresses: Curo answers them before Curodav stops, so the address only pauses while the tunnel restarts
  if [ -n "$(curodav_hosts)" ]; then
    takeover_site "$main" > "${NGINX_AVAILABLE}/${TAKEOVER_SITE_NAME}"
    ln -sf "${NGINX_AVAILABLE}/${TAKEOVER_SITE_NAME}" "${NGINX_ENABLED}/${TAKEOVER_SITE_NAME}"
    nginx_reload || { rm -f "${NGINX_ENABLED}/${TAKEOVER_SITE_NAME}" "${NGINX_AVAILABLE}/${TAKEOVER_SITE_NAME}"; rm -rf "$TAKEOVER_DIR"; err "Nothing was changed."; exit 1; }
    tmp="$(mktemp)"
    takeover_rewrite_config > "$tmp"
    if ! takeover_put_config "$tmp"; then
      rm -f "$tmp" "${NGINX_ENABLED}/${TAKEOVER_SITE_NAME}" "${NGINX_AVAILABLE}/${TAKEOVER_SITE_NAME}"; nginx_reload || true
      rm -rf "$TAKEOVER_DIR"; err "Nothing was changed."; exit 1
    fi
    rm -f "$tmp"
    log "Curodav's addresses lead to Curo now: https://${main}/ is Curo's main address."
  fi
  # 2. Curodav's nginx site goes off (the file stays)
  if [ -L "${NGINX_ENABLED}/curodav" ] || [ -e "${NGINX_ENABLED}/curodav" ]; then
    echo "NGINX_SITE_LINK=$(readlink "${NGINX_ENABLED}/curodav" || true)" >> "$TAKEOVER_STATE"
    rm -f "${NGINX_ENABLED}/curodav"
    nginx_reload || warn "nginx did not reload; 'nginx -t' says why."
    log "Curodav's nginx site is off (${NGINX_AVAILABLE}/curodav stays)."
  fi
  # 3. Curodav's services stop and stay off
  for u in $(cut -d' ' -f1 "${TAKEOVER_DIR}/units"); do
    systemctl disable --now "$u" >/dev/null 2>&1 || systemctl stop "$u" >/dev/null 2>&1 || true
    log "Stopped and switched off ${u}."
  done
  # 4. the files the two share become Curo's: owners only, written down first so --undo gives them back
  takeover_own_files
  deploy_set DOMAIN_APP "$main"
  deploy_set PROXY_MODE takeover
  echo "DONE=$(date -Is)" >> "$TAKEOVER_STATE"
  echo
  log "Curo took over from Curodav. https://${main}/ is Curo${old_domain:+; https://${old_domain}/ still leads to it too}."
  [ "${TAKEOVER_FINAL:-0}" = 1 ] || log "Curodav is stopped, its files in ${CURODAV_BASE} are as they were. 'sudo curo-ctl takeover --undo' gives it back."
}

takeover_own_files() {
  local folders uid
  uid="$(curodav_uid 2>/dev/null)" || { log "No user ${CURODAV_USER} here: no files to hand over."; return 0; }
  folders="$(takeover_folders)"
  # shellcheck disable=SC2086
  find $folders -xdev -uid "$uid" -printf '%U:%G\t%p\0' 2>/dev/null > "${TAKEOVER_DIR}/owners" || true
  if [ -s "${TAKEOVER_DIR}/owners" ]; then
    # the paths alone, NUL-separated, to one chown per batch (a path's own tab or newline stays inside it)
    python3 -I -c 'import sys; sys.stdout.buffer.write(b"\0".join(r.split(b"\t", 1)[1] for r in sys.stdin.buffer.read().split(b"\0") if b"\t" in r))' \
      < "${TAKEOVER_DIR}/owners" | xargs -0 -r chown -h "${APP_USER}:${APP_USER}" || warn "Some files could not be given to ${APP_USER}; 'takeover --undo' still gives back those that were."
    log "$(tr -cd '\0' < "${TAKEOVER_DIR}/owners" | wc -c) files and folders are Curo's now (owners only; nothing was copied)."
  fi
  local lib
  lib="$(takeover_library_left)"
  [ -z "$lib" ] || warn "The book library ${lib} is in Curodav's folder and stays Curodav's; Curo reads it."
}

takeover_undo() {
  local yes="$1" owner path u enabled active link tmp main
  if [ ! -f "$TAKEOVER_STATE" ]; then log "Curo has not taken over from Curodav here; nothing to undo."; return 0; fi
  if grep -q '^REMOVED=' "$TAKEOVER_STATE"; then
    err "Curodav was removed from this server on $(takeover_var REMOVED); only the container's snapshot brings it back."
    exit 1
  fi
  if [ "$yes" -ne 1 ]; then
    warn "Curodav gets its addresses, its nginx site, its files and its services back; Curo keeps running at $(takeover_var OLD_DOMAIN)."
    read -r -p "Type 'yes' to confirm: " a
    [ "${a:-}" = yes ] || { err "Aborted; nothing was changed."; exit 1; }
  fi
  # the files' owners first, so Curodav finds its own files when it starts
  if [ -s "${TAKEOVER_DIR}/owners" ]; then
    while IFS=$'\t' read -r -d '' owner path; do
      [ -e "$path" ] || [ -L "$path" ] || continue
      chown -h "$owner" "$path" 2>/dev/null || warn "Could not give ${path} back to ${owner}."
    done < "${TAKEOVER_DIR}/owners"
    log "The files Curo shared with Curodav have their old owners again."
  fi
  if [ -f "${TAKEOVER_DIR}/config.yml" ]; then
    tmp="$(mktemp)"; cat "${TAKEOVER_DIR}/config.yml" > "$tmp"
    takeover_put_config "$tmp" || { rm -f "$tmp"; err "The tunnel kept the routes to Curo; run 'sudo curo-ctl takeover --undo' again."; exit 1; }
    rm -f "$tmp"
    log "The tunnel's config is as it was before the takeover."
  fi
  rm -f "${NGINX_ENABLED}/${TAKEOVER_SITE_NAME}" "${NGINX_AVAILABLE}/${TAKEOVER_SITE_NAME}"
  link="$(takeover_var NGINX_SITE_LINK)"
  [ -z "$link" ] || ln -sfn "$link" "${NGINX_ENABLED}/curodav"
  nginx_reload || warn "nginx did not reload; 'nginx -t' says why."
  while read -r u enabled active; do
    [ -n "$u" ] || continue
    [ "$enabled" = enabled ] && systemctl enable "$u" >/dev/null 2>&1
    [ "$active" = active ] && systemctl start "$u" >/dev/null 2>&1
    log "${u}: ${enabled}, ${active} again."
  done < "${TAKEOVER_DIR}/units"
  main="$(takeover_var MAIN)"
  deploy_set DOMAIN_APP "$(takeover_var OLD_DOMAIN)"
  deploy_set PROXY_MODE "$(takeover_var OLD_PROXY)"
  mv "$TAKEOVER_DIR" "${TAKEOVER_DIR}.undone-$(date +%Y%m%d-%H%M%S)"
  log "Curodav is back at https://${main}/; Curo stays at https://$(deploy_var DOMAIN_APP)/ and kept running."
}

takeover_status() {
  if [ -f "$TAKEOVER_STATE" ] && grep -q '^REMOVED=' "$TAKEOVER_STATE"; then
    row takeover done "took over from Curodav on $(takeover_var DONE | cut -c1-16 | tr T ' '); Curodav removed on $(takeover_var REMOVED | cut -c1-16 | tr T ' ')"
  elif takeover_done; then
    row takeover done "took over from Curodav on $(takeover_var DONE | cut -c1-16 | tr T ' '); 'sudo curo-ctl takeover --undo' gives it back"
  elif [ -d "$CURODAV_BASE" ] && [ -r "$CLOUDFLARED_CONFIG" ] && [ -n "$(curodav_hosts)" ]; then
    row takeover beside "Curodav keeps its address; 'sudo curo-ctl takeover --check' shows what replacing it changes"
  fi
  return 0
}

# --- --final: Curodav goes for good -----------------------------------------------------------------------------------------
# Everything is checked before anything changes; the container's snapshot is the only way back afterwards.

CURODAV_BIN_DIR="${CURODAV_BIN_DIR:-/usr/local/bin}"
CURODAV_LIB_DIR="${CURODAV_LIB_DIR:-/usr/local/lib}"
CURODAV_VAR_LIB="${CURODAV_VAR_LIB:-/var/lib}"
CURODAV_ETC="${CURODAV_ETC:-/etc}"

takeover_removed() { [ -f "$TAKEOVER_STATE" ] && grep -q '^REMOVED=' "$TAKEOVER_STATE"; }

# Curodav's folders outside /srv/curodav named by its settings (its library, files, backups), and the leftovers of older work
# beside it (/srv/curodav-*, /srv/radicale and its archive). One per line; never one Curo uses or lives in.
curodav_folders() {
  local env="${CURODAV_BASE}/shared/.env" srv f r key
  {
    echo "$CURODAV_BASE"
    if [ -r "$env" ]; then
      for key in LIBRARY_PATH FILES_DIR BACKUP_DIR; do
        grep -E "^[A-Z_]*${key}=" "$env" | tail -n1 | cut -d= -f2- | sed -e 's/^"\(.*\)"$/\1/' || true
      done
    fi
    srv="$(dirname "$CURODAV_BASE")"
    # an if, not [ ] && echo: a last name that does not exist must not fail the group (pipefail ends curo-ctl without a word)
    for f in "$srv"/curodav-* "$srv"/radicale "$srv"/radicale[.-]*; do if [ -e "$f" ]; then echo "$f"; fi; done
  } | while read -r f; do
    [ -n "$f" ] && { [ -e "$f" ] || [ -L "$f" ]; } || continue
    r="$(readlink -f "$f")"
    # never Curo's own home, nor a folder holding it or held by it; a link goes as a link, never what it leads to
    case "$(readlink -f "$BASE_DIR")/" in "$r"/*) continue ;; esac
    case "$r/" in "$(readlink -f "$BASE_DIR")"/*) continue ;; esac
    echo "${f%/}"
  done | sort -u
}

# Curo's files, settings and Syncthing folders that lead into a folder about to go, one reason per line.
takeover_final_blockers() {
  local doomed="$1" folders d lib f hits
  folders="$(takeover_folders)"
  lib="$(env_var CURO_LIBRARY_PATH)"
  for d in $doomed; do
    d="$(readlink -f "$d")"
    if [ -n "$lib" ] && [[ "$(readlink -f "$lib")/" == "$d/"* ]]; then
      echo "Curo's book library ${lib} is in ${d} (import --library=share): it must be Curo's own copy before Curodav goes."
    fi
    for f in "$ENV_FILE" "$DEPLOY_ENV_FILE" "$DATA_DIR"/syncthing/config.xml "$DATA_DIR"/syncthing/*/config.xml; do
      if [ -f "$f" ] && grep -qF "$d" "$f"; then echo "$(basename "$f") (${f}) names ${d}: Curo still uses something there."; fi
    done
    # symlinks anywhere in Curo's folders that resolve into it (hard links are fine: their data stays with Curo)
    # shellcheck disable=SC2086
    hits="$(find $folders -xdev -type l -printf '%p\n' 2>/dev/null | while read -r f; do
      case "$(readlink -f "$f" 2>/dev/null)/" in "$d"/*) echo "$f" ;; esac
    done | head -n 5 || true)"
    [ -z "$hits" ] || echo "Links in Curo lead into ${d}: $(echo $hits | sed 's/ /, /g')"
  done
  if curodav_uid >/dev/null 2>&1; then
    # shellcheck disable=SC2086
    hits="$(find $folders -xdev -uid "$(curodav_uid)" -printf '%p\n' 2>/dev/null | head -n 3 || true)"
    [ -z "$hits" ] || echo "Files in Curo still belong to ${CURODAV_USER} (the takeover gives them to Curo first): $(echo $hits | sed 's/ /, /g')"
  fi
  curl -fsS -m 5 -o /dev/null "http://127.0.0.1:${TARGET_PORT}${HEALTH_PATH}" 2>/dev/null || echo "Curo does not answer on 127.0.0.1:${TARGET_PORT}."
  return 0
}

# What goes besides the folders: units, nginx site, commands, its watchdog state, cron, logrotate, sudoers.
curodav_bits() {
  local u f
  for u in $(curodav_units); do echo "${SYSTEMD_DIR}/${u}"; if [ -d "${SYSTEMD_DIR}/${u}.d" ]; then echo "${SYSTEMD_DIR}/${u}.d"; fi; done
  for f in "${NGINX_ENABLED}/curodav" "${NGINX_AVAILABLE}/curodav" "${CURODAV_BIN_DIR}/curodav-ctl" "${CURODAV_BIN_DIR}/curodav-update" \
           "${CURODAV_LIB_DIR}/curodav" "${CURODAV_VAR_LIB}/curodav-watchdog" "${CURODAV_ETC}"/cron.d/curodav* \
           "${CURODAV_ETC}"/logrotate.d/curodav* "${CURODAV_ETC}"/sudoers.d/curodav*; do
    if [ -e "$f" ] || [ -L "$f" ]; then echo "$f"; fi
  done
  return 0
}

# Bytes the folders free: files with no link left elsewhere (a file Curo shares by hard link stays on the disk).
takeover_freed() {
  local kb=0 d
  for d in "$@"; do
    kb=$((kb + $(find "$d" -xdev -type f -links 1 -printf '%k\n' 2>/dev/null | awk '{s+=$1} END {print s+0}')))
  done
  awk -v k="$kb" 'BEGIN { if (k >= 1048576) printf "%.1f GB", k/1048576; else printf "%d MB", k/1024 }'
}

takeover_ct_id() {
  local id
  id="$(grep -ohE '/lxc/[0-9]+' /proc/1/cgroup /proc/self/cgroup 2>/dev/null | head -n1 | tr -cd 0-9)"
  echo "${id:-<CT id>}"
}

# --final --check: reads only.
takeover_final_check() {
  local doomed blockers d
  if takeover_removed; then log "Curodav was removed on $(takeover_var REMOVED); there is nothing left to remove."; return 0; fi
  doomed="$(curodav_folders)"
  echo
  log "With --final, Curodav then goes for good:"
  for d in $doomed; do printf '    %-48s %s\n' "$d" "$(du -sh "$d" 2>/dev/null | cut -f1)"; done
  curodav_bits | sed 's/^/    /'
  id "$CURODAV_USER" >/dev/null 2>&1 && echo "    the user and group ${CURODAV_USER}"
  echo "  About $(takeover_freed $doomed) of disk is freed (files Curo shares by hard link stay)."
  blockers="$(takeover_final_blockers "$doomed")"
  takeover_done || blockers="$(echo "$blockers" | grep -v "still belong to ${CURODAV_USER}" || true)"  # the takeover hands those over first
  if [ -n "$blockers" ]; then
    warn "It would refuse now:"
    echo "$blockers" | sed 's/^/    /'
  fi
  echo "  Only the container's snapshot brings Curodav back afterwards. On the Proxmox host, before:"
  echo "    pct snapshot $(takeover_ct_id) before-curo-6"
}

takeover_final() {
  local doomed blockers bits d a
  if takeover_removed; then
    log "Curodav was removed from this server on $(takeover_var REMOVED); nothing to do."
    return 0
  fi
  doomed="$(curodav_folders)"
  # the takeover's own hand-over of files comes later, so a file still Curodav's is not a reason yet; every other one is
  blockers="$(takeover_final_blockers "$doomed" | grep -v "still belong to ${CURODAV_USER}" || true)"
  if [ -n "$blockers" ]; then
    err "Curodav cannot be removed yet; nothing was changed:"
    echo "$blockers" | sed 's/^/    /' >&2
    exit 1
  fi
  TAKEOVER_FINAL=1
  takeover_check run
  takeover_final_check
  echo
  warn "Curodav is deleted for good: its app, data, Syncthing, backups and library, and the folders above."
  warn "Only the Proxmox snapshot brings it back (pct rollback $(takeover_ct_id) before-curo-6)."
  read -r -p "Type 'remove' to let Curo take over and remove Curodav: " a
  [ "${a:-}" = remove ] || { err "Aborted; nothing was changed."; exit 1; }
  takeover_done || takeover_run 1
  blockers="$(takeover_final_blockers "$doomed")"
  if [ -n "$blockers" ]; then
    err "Curo took over, but Curodav was not removed:"
    echo "$blockers" | sed 's/^/    /' >&2
    err "Fix that and run 'sudo curo-ctl takeover --final' again; 'takeover --undo' still gives Curodav back."
    exit 1
  fi
  bits="$(curodav_bits)"
  log "Removing Curodav..."
  for d in $bits; do rm -rf -- "$d"; echo "    removed ${d}"; done
  systemctl daemon-reload >/dev/null 2>&1 || true
  for d in $doomed; do rm -rf --one-file-system -- "$d"; echo "    removed ${d}"; done
  if id "$CURODAV_USER" >/dev/null 2>&1; then
    userdel "$CURODAV_USER" >/dev/null 2>&1 && echo "    removed the user ${CURODAV_USER}" || warn "The user ${CURODAV_USER} could not be removed: 'userdel ${CURODAV_USER}' says why."
  fi
  if getent group "$CURODAV_USER" >/dev/null 2>&1; then
    groupdel "$CURODAV_USER" >/dev/null 2>&1 && echo "    removed the group ${CURODAV_USER}" || warn "The group ${CURODAV_USER} stays (some user has it as their own)."
  fi
  nginx_reload || true
  echo "REMOVED=$(date -Is)" >> "$TAKEOVER_STATE"
  log "Curodav is gone; Curo runs this server at https://$(deploy_var DOMAIN_APP)/. Only the container's snapshot brings Curodav back."
}
