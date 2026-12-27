# curo-ctl part: the one-way mirrors (D33, István 2026-12-27). A paired computer reads Music, Books and Films with rsync over
# SSH: Curo's own sshd instance on MIRROR_PORT (the machine's sshd is not touched), one user (curo-mirror) whose login shell is
# mirror-serve, keys only, each key written by mirror-keys from what the app keeps, home network and Tailscale only.

MIRROR_PORT=2222
MIRROR_USER=curo-mirror
MIRROR_CONF_DIR=/etc/curo/mirror-sshd
MIRROR_LIB_DIR=/usr/local/lib/curo
MIRROR_UNIT=/etc/systemd/system/curo-mirror-sshd.service

# Where rrsync is on this system (Debian ships it with rsync, some older ones only as a script under the docs).
mirror_rrsync() {
  local p
  for p in "$(command -v rrsync 2>/dev/null || true)" /usr/bin/rrsync /usr/share/rsync/scripts/rrsync /usr/share/doc/rsync/scripts/rrsync; do
    [ -n "$p" ] && [ -f "$p" ] && { echo "$p"; return 0; }
  done
  return 1
}

# The folders mirror-serve may hand out from: Curo's data folder and its files folder.
mirror_roots() {
  local files
  files="$(env_var CURO_FILES_DIR)"
  [ -n "$files" ] || files="$(env_var CC_FILES_DIR)"
  echo "${DATA_DIR}${files:+:${files}}"
}

# Fills the @…@ places of one deploy/mirror file and installs it, root's and read-only; says "changed" when it did.
mirror_put() {
  local src="$1" dest="$2" mode="$3" rrsync tmp
  rrsync="$(mirror_rrsync || echo /usr/bin/rrsync)"
  tmp="$(mktemp)"
  sed -e "s#@PORT@#${MIRROR_PORT}#g" -e "s#@CONF_DIR@#${MIRROR_CONF_DIR}#g" -e "s#@LIB_DIR@#${MIRROR_LIB_DIR}#g" \
      -e "s#@DATA_DIR@#${DATA_DIR}#g" -e "s#@ROOTS@#$(mirror_roots)#g" -e "s#@RRSYNC@#${rrsync}#g" "$src" > "$tmp"
  if [ -f "$dest" ] && cmp -s "$tmp" "$dest"; then rm -f "$tmp"; return 0; fi
  install -o root -g root -m "$mode" "$tmp" "$dest"
  rm -f "$tmp"
  echo changed
}

# Run at install and at every update; changes only what differs, and reloads the door only then.
mirror_setup() {
  local src changed=""
  src="$(deploy_dir)/mirror"
  [ -d "$src" ] || return 0
  if [ ! -x /usr/sbin/sshd ] || ! mirror_rrsync >/dev/null; then
    warn "rsync or the SSH server is missing: the one-way mirrors wait ('curo-ctl update' installs them)."
    return 0
  fi
  if ! id -u "$MIRROR_USER" >/dev/null 2>&1; then
    useradd --system --home-dir "${DATA_DIR}/mirror" --no-create-home --shell "${MIRROR_LIB_DIR}/mirror-serve" "$MIRROR_USER"
    changed=1
  fi
  usermod -p '*' "$MIRROR_USER"  # no password, and not locked: a locked account is refused even with a key
  usermod -s "${MIRROR_LIB_DIR}/mirror-serve" "$MIRROR_USER"
  id -nG "$MIRROR_USER" | tr ' ' '\n' | grep -qx "$APP_USER" || { usermod -aG "$APP_USER" "$MIRROR_USER"; changed=1; }  # to read the libraries
  install -d -o root -g root -m 0755 /etc/curo "$MIRROR_CONF_DIR" "$MIRROR_LIB_DIR"
  install -d -o "$APP_USER" -g "$APP_USER" -m 0750 "${DATA_DIR}/mirror"
  if [ ! -f "${MIRROR_CONF_DIR}/ssh_host_ed25519_key" ]; then
    ssh-keygen -q -t ed25519 -N '' -C "curo-mirror@$(hostname)" -f "${MIRROR_CONF_DIR}/ssh_host_ed25519_key"
    changed=1
  fi
  install -o "$APP_USER" -g "$APP_USER" -m 0644 "${MIRROR_CONF_DIR}/ssh_host_ed25519_key.pub" "${DATA_DIR}/mirror/host_key.pub"
  [ -n "$(mirror_put "${src}/mirror-keys" "${MIRROR_LIB_DIR}/mirror-keys" 0755)" ] && changed=1
  [ -n "$(mirror_put "${src}/mirror-serve" "${MIRROR_LIB_DIR}/mirror-serve" 0755)" ] && changed=1
  [ -n "$(mirror_put "${src}/sshd_config" "${MIRROR_CONF_DIR}/sshd_config" 0644)" ] && changed=1
  if [ -n "$(mirror_put "${src}/curo-mirror-sshd.service" "$MIRROR_UNIT" 0644)" ]; then changed=1; systemctl daemon-reload; fi
  if ! /usr/sbin/sshd -t -f "${MIRROR_CONF_DIR}/sshd_config"; then
    warn "The mirrors' SSH settings do not check out; the mirrors stay off until 'curo-ctl update' fixes them."
    return 0
  fi
  systemctl enable curo-mirror-sshd.service >/dev/null 2>&1 || true
  if [ -n "$changed" ] || ! systemctl is-active --quiet curo-mirror-sshd.service; then
    systemctl restart curo-mirror-sshd.service || warn "The mirrors' SSH door did not start: 'journalctl -u curo-mirror-sshd' says why."
  fi
}

mirror_status() {
  local state
  state="$(unit_state curo-mirror-sshd)"
  case "$state" in
    running) row mirrors running "rsync over SSH on port ${MIRROR_PORT}, home network only; $(mirror_keys_count) computer(s)" ;;
    *) row mirrors "$state" "'curo-ctl update' sets them up" ;;
  esac
}

mirror_keys_count() {
  python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))))' "${DATA_DIR}/mirror/keys.json" 2>/dev/null || echo 0
}
