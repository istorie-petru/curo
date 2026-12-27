# curo-ctl part: doctor (István 2026-12-27). Looks for what went wrong on servers before, says each thing it finds with what it
# would do, and with --fix does it. Nothing is deleted that cannot be made again: settings files it takes away are moved to a
# dated folder under /var/backups, with the command to put them back.

DOCTOR_KEEP_DIR="/var/backups/curo-doctor"
DOCTOR_FOUND=0
DOCTOR_CONTROL="/etc/systemd/system.control /run/systemd/system.control"  # where 'systemctl set-property' writes

doctor_usage() { err "Usage: curo-ctl doctor [--fix]   (looks; --fix also repairs what it found)"; exit 2; }

doctor_found() {  # doctor_found WHAT "what it is" "what --fix does"
  DOCTOR_FOUND=$((DOCTOR_FOUND + 1))
  row "$1" problem "$2"
  echo "      fix: $3"
}

# Moves a file aside into today's folder, keeping its path; prints where it went.
doctor_keep() {
  local file="$1" dest
  dest="${DOCTOR_KEEP_DIR}/$(date +%Y%m%d-%H%M%S)${file}"
  install -d -m 0700 "$(dirname "$dest")"
  mv "$file" "$dest"
  log "Moved ${file} to ${dest} (put it back with: sudo mv '${dest}' '${file}' && sudo systemctl daemon-reload)"
}

# Settings for curo.service that curo-ctl did not write: 'systemctl set-property' leaves files in system.control that win over
# curo-ctl's limits (a MemoryHigh from a test once stalled every page), and stray drop-ins beside 10-limits.conf.
doctor_overrides() {
  local fix="$1" f stale=() changed=0
  local control
  for control in $DOCTOR_CONTROL; do
    for f in "${control}/${APP_NAME}.service.d"/*.conf; do
      if [ -f "$f" ]; then stale+=("$f"); fi
    done
  done
  for f in "${UNIT_FILE}.d"/*.conf; do
    [ -f "$f" ] || continue
    case "$(basename "$f")" in
      10-limits.conf | 20-*.conf) ;;  # curo-ctl's own, and the place for the owner's own changes
      *) grep -q "managed by curo-ctl" "$f" || stale+=("$f") ;;
    esac
  done
  if [ "${#stale[@]}" -eq 0 ]; then row overrides ok "only curo-ctl's own settings for ${APP_NAME}.service"; return 0; fi
  for f in "${stale[@]}"; do
    doctor_found overrides "${f} changes ${APP_NAME}.service: $(grep -hE '^[A-Za-z]+=' "$f" | tr '\n' ' ')" "moved to ${DOCTOR_KEEP_DIR}, then systemd reloads"
    if [ "$fix" -eq 1 ]; then doctor_keep "$f"; changed=1; fi
  done
  if [ "$changed" -eq 1 ]; then
    systemctl daemon-reload
    log "Restart Curo for the settings to apply: sudo curo-ctl restart core"
  fi
}

# Temporary files left from before (the folder is emptied at each start, so anything a day old belongs to a run that died),
# an import's staging copy with no import that stopped to continue, and parts of uploads that never finished.
doctor_leftovers() {
  local fix="$1" size n start="$DOCTOR_FOUND"
  n="$( (find "$TMP_DIR" -mindepth 1 -maxdepth 1 -mmin +1440 2>/dev/null || true) | wc -l)"
  if [ "$n" -gt 0 ]; then
    size="$(du -sh "$TMP_DIR" 2>/dev/null | cut -f1)"
    doctor_found leftovers "${n} temporary file(s) older than a day in ${TMP_DIR} (${size})" "deleted (temporary files only)"
    if [ "$fix" -eq 1 ]; then find "$TMP_DIR" -mindepth 1 -maxdepth 1 -mmin +1440 -exec rm -rf {} +; log "Deleted them."; fi
  fi
  if ls "${DATA_DIR}"/*.importing >/dev/null 2>&1; then
    if [ -f "${DATA_DIR}/.import-running" ]; then
      row import stopped "an import stopped halfway; run the same 'curo-ctl import' command again: it continues"
    else
      doctor_found leftovers "an import's staging copy with no import to continue: $(ls "${DATA_DIR}"/*.importing* | tr '\n' ' ')" \
        "moved to ${DOCTOR_KEEP_DIR}"
      if [ "$fix" -eq 1 ]; then for f in "${DATA_DIR}"/*.importing*; do doctor_keep "$f"; done; fi
    fi
  fi
  n="$( (find "${DATA_DIR}/upload_tmp" -type f -mmin +2880 2>/dev/null || true) | wc -l)"
  if [ "$n" -gt 0 ]; then
    doctor_found leftovers "${n} part(s) of uploads that never finished, older than two days" "deleted"
    if [ "$fix" -eq 1 ]; then find "${DATA_DIR}/upload_tmp" -type f -mmin +2880 -delete; log "Deleted them."; fi
  fi
  [ "$DOCTOR_FOUND" -gt "$start" ] || row leftovers ok "no temporary or half-done files left behind"
}

doctor_firewall() {
  local fix="$1" rules port missing=()
  command -v ufw >/dev/null 2>&1 || return 0
  rules="$(ufw status 2>/dev/null || true)"
  grep -q '^Status: active' <<<"$rules" || return 0
  for port in "$TARGET_PORT" "$(sync_port)" "${MIRROR_PORT:-2222}"; do
    grep -qE "^${port}(/tcp)? .*ALLOW.*192\.168\." <<<"$rules" || missing+=("$port")
  done
  if [ "${#missing[@]}" -eq 0 ]; then row firewall ok "8300, the folder sync and the mirrors open at home"; return 0; fi
  doctor_found firewall "port(s) ${missing[*]} closed to the home network (page ${TARGET_PORT}, folder sync $(sync_port), mirrors ${MIRROR_PORT:-2222})" \
    "opened to home and Tailscale addresses only"
  if [ "$fix" -eq 1 ]; then home_access; fi
}

# Asks one DNS server for NAME's address (A record), without dig: prints "ok", "none" (the server says no such name) or "?".
dns_ask() {
  python3 - "$1" "$2" <<'PY' 2>/dev/null || echo "?"
import os, socket, struct, sys
name, server = sys.argv[1], sys.argv[2]
qid = int.from_bytes(os.urandom(2), "big")
q = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0" + struct.pack(">HH", 1, 1)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(4)
s.sendto(q, (server, 53))
data = s.recv(2048)
rcode, answers = data[3] & 0x0F, struct.unpack(">H", data[6:8])[0]
print("ok" if rcode == 0 and answers else "none" if rcode in (0, 3) else "?")
PY
}

# This machine's resolver against a public one: a resolver that remembers "not found" (or has none) makes updates, the tunnel
# and the import fail with errors that do not say DNS.
doctor_dns() {
  local fix="$1" domain here there start="$DOCTOR_FOUND"
  if ! grep -qE '^nameserver ' /etc/resolv.conf 2>/dev/null; then
    doctor_found dns "/etc/resolv.conf names no DNS server" "nothing by itself: set one (on Proxmox: pct set <id> -nameserver 1.1.1.1)"
    return 0
  fi
  if ! getent ahosts github.com >/dev/null 2>&1; then
    doctor_found dns "this machine cannot look up github.com: updates cannot reach the code" \
      "nothing by itself: check /etc/resolv.conf (on Proxmox: pct set <id> -nameserver 1.1.1.1)"
  fi
  domain="$(deploy_var DOMAIN_APP 2>/dev/null || true)"
  if [ -z "$domain" ]; then [ "$DOCTOR_FOUND" -gt "$start" ] || row dns ok "looks names up"; return 0; fi
  there="$(dns_ask "$domain" 1.1.1.1)"
  if getent ahosts "$domain" >/dev/null 2>&1; then here=ok; else here=none; fi
  if [ "$there" = ok ] && [ "$here" = none ]; then
    doctor_found dns "${domain} is in public DNS, but this machine's resolver still says it is not (it remembers a 'not found')" \
      "the resolver's memory is emptied where it is this machine's own (systemd-resolved); else wait a few minutes or restart the router"
    if [ "$fix" -eq 1 ] && command -v resolvectl >/dev/null 2>&1; then resolvectl flush-caches; log "Emptied."; fi
  elif [ "$there" = none ]; then
    doctor_found dns "${domain} is not in public DNS (1.1.1.1 does not know it)" "nothing by itself: 'sudo curo-ctl network setup' adds the record"
  else
    row dns ok "${domain} is found here and in public DNS"
  fi
}

cmd_doctor() {
  local fix=0 a
  for a in "$@"; do case "$a" in --fix) fix=1 ;; *) doctor_usage ;; esac; done
  require_root
  DOCTOR_FOUND=0
  doctor_overrides "$fix"
  doctor_leftovers "$fix"
  doctor_firewall "$fix"
  doctor_dns "$fix"
  echo
  if [ "$DOCTOR_FOUND" -eq 0 ]; then log "Nothing to fix."
  elif [ "$fix" -eq 1 ]; then log "Fixed what could be fixed here; 'sudo curo-ctl doctor' looks again."
  else warn "Found ${DOCTOR_FOUND} thing(s). 'sudo curo-ctl doctor --fix' does what each 'fix:' line says."; fi
}
