# curo-ctl, network part: reaching Curo from outside (nginx on 127.0.0.1:8380, a Cloudflare Tunnel or your own proxy)
# and the firewall. The separate web apps have their own part and only lean on this one.
# Sourced by scripts/curo-ctl, never run on its own.

network_usage() {
  err "Usage: curo-ctl network setup [--domain=HOST] [--proxy=cloudflare|manual] [--reconfigure] | status | remove (Curo replaces Curodav: curo-ctl takeover)"
  exit 2
}

# DOMAIN_APP, TUNNEL_NAME and PROXY_MODE in deploy.env: given as options, kept from the last run, or asked once.
network_collect() {
  local domain="$1" proxy="$2" reconfigure="$3" tunnel
  if [ -e "$DEPLOY_ENV_FILE" ] && ! trusted_file "$DEPLOY_ENV_FILE"; then
    err "${DEPLOY_ENV_FILE} does not belong to root; check its contents, then 'chown root:root' it."
    exit 1
  fi
  [ -n "$proxy" ] || proxy="$(deploy_var PROXY_MODE)"
  [ -n "$proxy" ] || proxy=cloudflare
  if [ -z "$domain" ]; then
    domain="$(deploy_var DOMAIN_APP)"
    if [ -z "$domain" ] || [ "$reconfigure" -eq 1 ]; then
      while true; do
        domain="$(prompt_default "Public hostname, for example curo.example.com" "$domain")"
        looks_like_hostname "$domain" && break
        warn "That does not look like a hostname -- try again."
      done
    else
      log "Reusing ${DEPLOY_ENV_FILE}: ${domain} through ${proxy} (--reconfigure to change it)."
    fi
  fi
  looks_like_hostname "$domain" || { err "'${domain}' is not a hostname."; exit 2; }
  tunnel="$(deploy_var TUNNEL_NAME)"
  if [ "$proxy" = cloudflare ] && { [ -z "$tunnel" ] || [ "$reconfigure" -eq 1 ]; }; then
    tunnel="$(prompt_default "Cloudflare Tunnel name" "${tunnel:-$APP_NAME}")"
  fi
  deploy_set DOMAIN_APP "$domain"
  deploy_set PROXY_MODE "$proxy"
  deploy_set TUNNEL_NAME "${tunnel:-$APP_NAME}"
}

# The tunnel's route follows deploy.env: DOMAIN_APP, Curo's one address (the web apps are paths under it).
network_route() {
  local deploy
  deploy="$(deploy_dir)"
  if [ "$(deploy_var PROXY_MODE)" = beside ]; then
    beside_routes add
    return
  fi
  if [ "$(deploy_var PROXY_MODE)" = manual ]; then
    log "Your own proxy: point $(deploy_var DOMAIN_APP) at http://127.0.0.1:${NGINX_PORT}, with TLS on your side."
    return 0
  fi
  log "Setting up the Cloudflare Tunnel (the first time it waits for a browser login)..."
  DEPLOY_ENV_FILE="$DEPLOY_ENV_FILE" bash "${deploy}/cloudflared/install-cloudflared.sh"
}

network_setup() {
  local domain="" proxy="" reconfigure=0 arg deploy
  for arg in "$@"; do
    case "$arg" in
      --domain=?*) domain="${arg#--domain=}" ;;
      --proxy=cloudflare | --proxy=manual) proxy="${arg#--proxy=}" ;;
      --reconfigure) reconfigure=1 ;;
      --take-over) err "Curo replaces Curodav with 'sudo curo-ctl takeover' ('takeover --check' first shows what changes)."; exit 2 ;;
      *) network_usage ;;
    esac
  done
  require_root
  # Curodav on this host owns the tunnel: Curo gets a host of its own on that same tunnel and Curodav keeps its address.
  if [ "$(deploy_var PROXY_MODE)" = takeover ]; then
    log "Curo took Curodav's place on its tunnel; the routes stay as 'takeover' left them. Bringing nginx up to date..."
    bash "$(deploy_dir)/nginx/install-nginx.sh"
    network_status
    return
  fi
  if curodav_owns_tunnel; then
    [ "$proxy" != manual ] || { err "Beside Curodav, Curo rides Curodav's Cloudflare Tunnel; --proxy=manual needs 'curo-ctl takeover' first."; exit 2; }
    network_beside "$domain" "$reconfigure"
    return
  fi
  deploy="$(deploy_dir)"
  # a host set up before this curo-ctl: what is there is written down first, so the rewrite keeps it
  [ -e "$ADOPT_MARKER" ] || adopt_host
  network_collect "$domain" "$proxy" "$reconfigure"
  firewall_setup
  log "Installing nginx on 127.0.0.1:${NGINX_PORT}, in front of Curo..."
  bash "${deploy}/nginx/install-nginx.sh"
  network_route
  log "Curo is at https://$(deploy_var DOMAIN_APP)/ once DNS has caught up; its web apps are at /sound, /pineart and the like."
  outside_check "$(deploy_var DOMAIN_APP)"
  network_status
}

# What to run on another computer to see the address from outside, past a router that remembers "not found".
outside_check() {
  local host="$1"
  [ -n "$host" ] || return 0
  cat <<EOF

Check from outside, on your PC or phone (not on this server):
  nslookup ${host} 1.1.1.1
      asks Cloudflare's DNS directly: an "Address:" line means the record is there.
  curl -sS -o /dev/null -w '%{http_code}\n' --resolve ${host}:443:ADDRESS https://${host}${HEALTH_PATH}
      with ADDRESS from the line above: 200 means Curo answers through the tunnel, whatever your own DNS says.
If both work but the browser still says the site is not found, your router (or the computer) remembers the "not found" from
before the record existed, usually for 5 to 30 minutes: wait, or on the computer run 'sudo resolvectl flush-caches'
(Windows: ipconfig /flushdns), or restart the router.
EOF
}

network_status() {
  local domain proxy code state
  if [ -f "$DEPLOY_ENV_FILE" ] && [ ! -r "$DEPLOY_ENV_FILE" ]; then
    row network "?" "run with sudo to see"
    return 0
  fi
  domain="$(deploy_var DOMAIN_APP)"
  proxy="$(deploy_var PROXY_MODE)"
  if [ -z "$domain" ]; then
    row network "not set up" "reachable on this network only; 'network setup' reaches it from outside"
    return 0
  fi
  state="$(unit_state nginx | sed 's/^none$/not installed/')"
  code="$(http_code "http://127.0.0.1:${NGINX_PORT}${HEALTH_PATH}")"
  if [ "$state" = running ] && [ "$code" = 200 ]; then row nginx running "127.0.0.1:${NGINX_PORT} answers"
  else row nginx problem "${state}, 127.0.0.1:${NGINX_PORT} gives HTTP ${code}; 'curo-ctl logs network'"; fi
  if [ "$proxy" = beside ] || [ "$proxy" = takeover ]; then
    state="$(unit_state cloudflared | sed 's/^none$/not installed/')"
    if [ "$state" = running ]; then row tunnel running "$([ "$proxy" = beside ] && echo "Curodav's tunnel, shared" || echo "Curodav's tunnel, now Curo's")"; else row tunnel problem "cloudflared is ${state}"; fi
  elif [ "${proxy:-cloudflare}" = cloudflare ]; then
    state="$(unit_state cloudflared | sed 's/^none$/not installed/')"
    if [ "$state" = running ]; then row tunnel running "$(deploy_var TUNNEL_NAME)"; else row tunnel problem "cloudflared is ${state}"; fi
  else
    row proxy manual "your own proxy, pointed at 127.0.0.1:${NGINX_PORT}"
  fi
  code="$(http_code "https://${domain}${HEALTH_PATH}" 10)"
  if [ "$code" = 200 ]; then row public running "https://${domain}/"
  elif [ "$code" = 000 ] && ! resolves "$domain"; then row public waiting "${domain} is not in DNS yet (a new record takes a few minutes)"
  else row public problem "https://${domain}/ gives HTTP ${code}"; fi
  tls_check "$domain"
}

# The certificate the public address shows (days left) and whether it still accepts TLS 1.0 or 1.1. Read only: it opens a
# few connections to the address, as any browser would. OpenSSL refuses the old versions itself unless asked with
# SECLEVEL=0, so a "refused" here means the server refused them.
tls_check() {
  local host="$1" end now days old="" v
  if ! command -v openssl >/dev/null 2>&1; then row tls "?" "openssl is not installed"; return 0; fi
  end="$(timeout 10 openssl s_client -connect "${host}:443" -servername "$host" </dev/null 2>/dev/null \
    | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2)" || true  # x509 stops reading at the certificate's end: s_client may then die of SIGPIPE, which pipefail would make fatal
  if [ -z "$end" ]; then row tls problem "no certificate answered on ${host}:443"; return 0; fi
  now="$(date +%s)"
  # OpenSSL writes the date in English ("Jan 01 …"); a server set to another language must still read it.
  days=$(( ($(LC_ALL=C date -d "$end" +%s) - now) / 86400 ))
  for v in "tls1 TLS 1.0" "tls1_1 TLS 1.1"; do
    if timeout 10 openssl s_client -connect "${host}:443" -servername "$host" "-${v%% *}" -cipher 'DEFAULT@SECLEVEL=0' </dev/null >/dev/null 2>&1; then
      old="${old:+$old and }${v#* }"
    fi
  done
  if [ "$days" -lt 14 ]; then row tls problem "certificate ends in ${days} days (${end})"
  elif [ -n "$old" ]; then row tls problem "certificate good for ${days} days, but ${old} is still accepted; turn it off at your proxy"
  else row tls running "certificate good for ${days} days; TLS 1.0 and 1.1 refused"; fi
}

network_remove() {
  require_root
  if [ ! -f "$NGINX_SITE" ] && ! has_unit cloudflared; then log "The network side is not set up; nothing to do."; return 0; fi
  if [ "$(deploy_var PROXY_MODE)" = takeover ]; then
    err "Curo took Curodav's place; 'sudo curo-ctl takeover --undo' gives Curodav its addresses back first."
    exit 1
  fi
  if [ "$(deploy_var PROXY_MODE)" = beside ]; then
    warn "Curo's own address goes; Curodav and its tunnel stay as they are."
    read -r -p "Type 'yes' to confirm: " confirm
    [ "$confirm" = yes ] || { err "Aborted."; exit 1; }
    beside_routes remove
    rm -f /etc/nginx/sites-enabled/"${APP_NAME}" "$NGINX_SITE"
    nginx -t >/dev/null 2>&1 && systemctl reload nginx
    deploy_set PROXY_MODE ""
    log "Removed. Curo is still at home on port ${TARGET_PORT}; delete the DNS record $(deploy_var DOMAIN_APP) in Cloudflare if you like."
    return 0
  fi
  warn "Curo and its web apps will no longer be reachable from outside; this network keeps working."
  read -r -p "Type 'yes' to confirm: " confirm
  [ "$confirm" = yes ] || { err "Aborted."; exit 1; }
  if has_unit cloudflared; then
    systemctl disable --now cloudflared.service 2>/dev/null || true
    rm -f /etc/systemd/system/cloudflared.service
    systemctl daemon-reload
  fi
  rm -f /etc/nginx/sites-enabled/"${APP_NAME}" "$NGINX_SITE" /etc/nginx/conf.d/"${APP_NAME}"-ratelimit.conf
  if has_unit nginx; then systemctl reload nginx 2>/dev/null || true; fi
  log "Removed. ${DEPLOY_ENV_FILE} is kept, so 'network setup' brings the same names back; the firewall stays as it is."
  log "The tunnel and its DNS records stay in your Cloudflare account; delete them there if you no longer want them."
}

# --- Beside Curodav -----------------------------------------------------------------------------------------------------
# While Curodav runs on this host its tunnel and nginx stay its own. Curo only adds: its nginx site on 127.0.0.1:8380 and one
# route per Curo host in Curodav's tunnel config, put in front of the catch-all. Curodav's routes, options, firewall and
# login are never touched; Curodav's own 'network setup' keeps routes that are not its nginx, so Curo's survive it too.

CURODAV_DEPLOY_ENV="/srv/curodav/shared/deploy.env"

curodav_owns_tunnel() {
  [ -d /srv/curodav ] && grep -qsE "127\.0\.0\.1:8080|localhost:8080|:8000" "$CLOUDFLARED_CONFIG"
}

# "app.example.com" -> "curo.example.com"; "example.com" -> "curo.example.com"
beside_suggest() {
  local main
  main="$(file_var "$CURODAV_DEPLOY_ENV" DOMAIN_APP)"
  [ -n "$main" ] || main="$(sed -nE 's/^\s*-\s*hostname:\s*["'"'"']?([^"'"'"' ]+).*/\1/p' "$CLOUDFLARED_CONFIG" | head -n1)"
  [ -n "$main" ] || return 0
  if [ "$(echo "$main" | tr -cd . | wc -c)" -ge 2 ]; then echo "curo.${main#*.}"; else echo "curo.${main}"; fi
}

resolves() { getent ahosts "$1" >/dev/null 2>&1; }

network_beside() {
  local domain="$1" reconfigure="$2" deploy
  deploy="$(deploy_dir)"
  if [ -e "$DEPLOY_ENV_FILE" ] && ! trusted_file "$DEPLOY_ENV_FILE"; then
    err "${DEPLOY_ENV_FILE} does not belong to root; check its contents, then 'chown root:root' it."
    exit 1
  fi
  log "Curodav keeps its address and its tunnel; Curo gets a host of its own on that same tunnel."
  [ -n "$domain" ] || { [ "$reconfigure" -eq 1 ] || domain="$(deploy_var DOMAIN_APP)"; }
  if [ -z "$domain" ]; then
    while true; do
      domain="$(prompt_default "Curo's own public hostname" "$(beside_suggest)")"
      looks_like_hostname "$domain" && break
      warn "That does not look like a hostname -- try again."
    done
  fi
  looks_like_hostname "$domain" || { err "'${domain}' is not a hostname."; exit 2; }
  deploy_set DOMAIN_APP "$domain"
  deploy_set PROXY_MODE beside
  log "Adding Curo's nginx site on 127.0.0.1:${NGINX_PORT} (Curodav's site stays as it is)..."
  NGINX_BESIDE=1 bash "${deploy}/nginx/install-nginx.sh"
  beside_routes add
  log "Curo is at https://${domain}/ once DNS has caught up (a minute or two). Curodav is where it was."
  outside_check "$domain"
  network_status
}

# add | remove: Curo's address (DOMAIN_APP) in Curodav's tunnel config. The old config is kept beside it; one
# that cloudflared refuses, or a tunnel that does not come back, puts the old one back.
beside_routes() {
  local action="$1" hosts tunnel backup tmp h
  hosts="$(deploy_var DOMAIN_APP)"
  [ -f "$CLOUDFLARED_CONFIG" ] || { err "No ${CLOUDFLARED_CONFIG}: Curodav's tunnel is not set up here."; exit 1; }
  command -v cloudflared >/dev/null 2>&1 || { err "cloudflared is not installed."; exit 1; }
  tunnel="$(sed -nE 's/^tunnel:\s*["'"'"']?([^"'"'"' ]+).*/\1/p' "$CLOUDFLARED_CONFIG" | head -n1)"
  [ -n "$tunnel" ] || { err "${CLOUDFLARED_CONFIG} names no tunnel."; exit 1; }
  tmp="$(mktemp)"
  # shellcheck disable=SC2086
  if ! python3 -I - "$CLOUDFLARED_CONFIG" "$action" "http://127.0.0.1:${NGINX_PORT}" $hosts > "$tmp" <<'PY'
import re, sys
path, action, service, hosts = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
MARK = "# Curo, beside Curodav (curo-ctl network setup)"
lines = open(path, encoding="utf-8").read().splitlines()
def host_of(line):
    m = re.match(r"\s*-\s*hostname:\s*['\"]?([^'\"\s#]+)", line)
    return m.group(1) if m else None
# each route: its "- hostname:" line and the more-indented lines under it
out, i, present = [], 0, {}
while i < len(lines):
    h = host_of(lines[i])
    if h is None:
        if not (action == "remove" and lines[i].strip() == MARK):
            out.append(lines[i])
        i += 1; continue
    indent = len(lines[i]) - len(lines[i].lstrip())
    block = [lines[i]]; i += 1
    while i < len(lines) and lines[i].strip() and not lines[i].lstrip().startswith("-") \
            and len(lines[i]) - len(lines[i].lstrip()) > indent:
        block.append(lines[i]); i += 1
    svc = next((re.sub(r"^\s*service:\s*", "", b).strip().strip("'\"") for b in block if re.match(r"\s*service:", b)), "")
    if h in hosts:
        if svc.rstrip("/") not in (service, service.replace("127.0.0.1", "localhost")):
            sys.exit(f"{h} already goes to {svc} in {path}; pick another name for Curo.")
        present[h] = True
        if action == "remove":
            continue
    out.extend(block)
if action == "add":
    catch = next((n for n, l in enumerate(out) if re.match(r"\s*-\s*service:\s*http_status:", l)), None)
    if catch is None:
        sys.exit(f"{path} has no catch-all route (- service: http_status:404); not changing it.")
    pad = out[catch][: len(out[catch]) - len(out[catch].lstrip())]
    new = []
    for h in hosts:
        if h not in present:
            new += [f"{pad}- hostname: {h}", f"{pad}  service: {service}"]
    if new and not any(l.strip() == MARK for l in out):
        new.insert(0, pad + MARK)
    out[catch:catch] = new
print("\n".join(out))
PY
  then
    rm -f "$tmp"; exit 1
  fi
  if cmp -s "$CLOUDFLARED_CONFIG" "$tmp"; then
    rm -f "$tmp"
    log "The tunnel already has Curo's routes as they should be."
  else
    cloudflared tunnel --config "$tmp" ingress validate >/dev/null || { rm -f "$tmp"; err "cloudflared refuses the new routes; nothing was changed."; exit 1; }
    backup="${CLOUDFLARED_CONFIG}.bak-curo-$(date +%Y%m%d-%H%M%S)"
    cp -p "$CLOUDFLARED_CONFIG" "$backup"
    cat "$tmp" > "$CLOUDFLARED_CONFIG"  # keeps the file's owner and mode
    rm -f "$tmp"
    log "Restarting the tunnel (Curodav's public address pauses for a few seconds; nobody is signed out)..."
    systemctl restart cloudflared.service
    sleep 3
    if ! systemctl is-active --quiet cloudflared.service; then
      cp -p "$backup" "$CLOUDFLARED_CONFIG"
      systemctl restart cloudflared.service
      err "The tunnel did not come back with Curo's routes; Curodav's config is back as it was. 'journalctl -u cloudflared -e' says why."
      exit 1
    fi
    log "Tunnel config changed; the old one is ${backup}."
  fi
  [ "$action" = add ] || return 0
  for h in $hosts; do
    log "Pointing ${h} at the tunnel..."
    if ! cloudflared tunnel route dns "$tunnel" "$h" 2>&1 | sed 's/^/    /'; then
      warn "Could not add the DNS record: in Cloudflare, add a CNAME ${h} -> ${tunnel}.cfargotunnel.com (proxied)."
    fi
  done
}

firewall_setup() {
  require_root
  log "Locking the firewall down to ssh..."
  # firewall.sh refuses when sshd is not on 22, rather than lock the host out:
  #   sudo FIREWALL_SSH_PORT=<port> curo-ctl firewall setup
  bash "$(deploy_dir)/firewall.sh"
}

firewall_status() {
  if ! command -v ufw >/dev/null 2>&1; then row firewall "not set up" "'firewall setup' allows ssh only"; return 0; fi
  if [ "$(id -u)" -ne 0 ]; then row firewall "?" "run with sudo to see"; return 0; fi
  local rules sync home
  rules="$(ufw status 2>/dev/null || true)"
  if ! grep -q '^Status: active' <<<"$rules"; then row firewall off "ufw is installed but inactive"; return 0; fi
  sync="$(sync_port)"
  home="page ${TARGET_PORT} $(grep -qE "^${TARGET_PORT}(/tcp)? .*ALLOW.*192\.168\." <<<"$rules" && echo open || echo closed)"
  home="${home}, folder sync ${sync} $(grep -qE "^${sync}(/tcp)? .*ALLOW.*192\.168\." <<<"$rules" && echo open || echo closed)"
  home="${home}, mirrors ${MIRROR_PORT:-2222} $(grep -qE "^${MIRROR_PORT:-2222}(/tcp)? .*ALLOW.*192\.168\." <<<"$rules" && echo open || echo closed) at home"
  row firewall running "ufw, $(grep -c ALLOW <<<"$rules") allow rules; ${home}"
  grep -qE "^${sync}(/tcp)? .*ALLOW.*192\.168\." <<<"$rules" || warn "Desktops at home cannot reach Curo's folder sync: 'curo-ctl update' opens port ${sync} to the home network."
  grep -qE "^${MIRROR_PORT:-2222}(/tcp)? .*ALLOW.*192\.168\." <<<"$rules" || warn "Desktops at home cannot read Music, Books and Films: 'curo-ctl update' opens port ${MIRROR_PORT:-2222} to the home network."
}

# A site installed before 5.1.4 stops uploads at 50 MB; only that line of the installed nginx configuration is changed.
ensure_upload_limit() {
  [ -f "$NGINX_SITE" ] && grep -q "client_max_body_size 50M;" "$NGINX_SITE" || return 0
  log "Raising nginx's upload limit..."
  sed -i "s/client_max_body_size 50M;/client_max_body_size 4100M;/" "$NGINX_SITE"
  if nginx -t >/dev/null 2>&1; then
    systemctl reload nginx || warn "Could not reload nginx; the new limit applies after 'systemctl restart nginx'."
  else
    warn "nginx rejects its configuration; check 'nginx -t'."
  fi
}
