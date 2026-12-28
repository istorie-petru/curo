# curo-ctl, import part: brings a Curodav server's data into this Curo, once (webapp/src/curodav_import.py does the work).
# Sourced by scripts/curo-ctl, never run on its own.
#
# Curodav is only read: its database through SQLite's backup API (safe while it runs), its files copied. It keeps running.
# Curo is stopped while its database is put in place, then started and health-checked.

import_usage() {
  err "Usage: curo-ctl import --from /srv/curodav [--dry-run] [--library=copy|share|skip] [--media=auto|copy|link] [--replace] [--yes-big] [--yes]"
  err "  --dry-run    read only: what would come over, how big it is, whether it fits"
  err "  --library    copy the book library (default), share it with Curodav, or leave it out"
  err "  --media      link: songs, films, books and pictures are hard links to Curodav's files (no second copy on the disk);"
  err "               copy: every file copied; auto (default): links only when a full copy would not fit"
  err "  --yes-big    allow a real copy over 20 GB or a quarter of the free space (check the host's thin disk first)"
  err "  --replace    Curo already has data: keep it aside (renamed) and import anyway"
  exit 2
}

# Gives Curo's user its folders and the files that are its own. A file with more than one link is shared with Curodav
# (--media=link): it stays Curodav's, owner and mode untouched, since changing it would change Curodav's own file.
own_copies() {
  find "$1" -xdev \( -type d -o -links 1 \) -exec chown -h "${APP_USER}:${APP_USER}" {} +
}

cmd_import() {
  local from="/srv/curodav" dry=0 library="copy" media="auto" replace=0 yes_big=0 yes=0 a was_running=0 py
  for a in "$@"; do
    case "$a" in
      --from=*) from="${a#--from=}" ;;
      --dry-run) dry=1 ;;
      --library=copy | --library=share | --library=skip) library="${a#--library=}" ;;
      --media=auto | --media=copy | --media=link) media="${a#--media=}" ;;
      --replace) replace=1 ;;
      --yes-big) yes_big=1 ;;
      --yes) yes=1 ;;
      --from) ;;  # its value follows
      -*) import_usage ;;
      *) [ "${prev:-}" = --from ] && from="$a" || import_usage ;;
    esac
    prev="$a"
  done
  require_root
  [ -d "$from" ] || { err "No Curodav at ${from}."; exit 1; }
  [ "$(readlink -f "$from")" != "$(readlink -f "$BASE_DIR")" ] || { err "${from} is Curo itself."; exit 1; }
  [ -L "$CURRENT_LINK" ] || { err "Curo is not installed yet: 'sudo ./scripts/curo-ctl install' from a clone first."; exit 1; }
  py="${CURRENT_LINK}/.venv/bin/python"

  local args=(--from "$from" --data "$DATA_DIR" --env "$ENV_FILE" --library "$library" --media "$media")
  [ "$replace" -eq 1 ] && args+=(--replace)
  [ "$yes_big" -eq 1 ] && args+=(--yes-big)
  run_import() {
    # Curo's own settings are loaded so the migrations see the same folders the app will; runs as root to read Curodav's files.
    bash -c 'set -a; [ -f "$1" ] && . "$1"; set +a; cd "$2/webapp" && exec "$3" -m src.curodav_import "${@:4}"' _ \
      "$ENV_FILE" "$CURRENT_LINK" "$py" "$@"
  }

  if [ "$dry" -eq 1 ]; then
    run_import "${args[@]}" --dry-run
    return
  fi
  run_import "${args[@]}" --dry-run || exit 1
  echo
  if [ "$yes" -ne 1 ]; then
    read -r -p "Bring this over into Curo now? Curo stops for the copy; Curodav keeps running. [y/N] " a
    [[ "$a" =~ ^[Yy] ]] || { log "Nothing was done."; return 0; }
  fi
  if [ "$(unit_state "$APP_NAME")" = running ]; then
    was_running=1
    log "Stopping Curo for the copy..."
    systemctl stop "${APP_NAME}.service"
  fi
  if ! run_import "${args[@]}"; then
    err "The import stopped; Curodav was not touched. Run the same command again: it continues where it stopped, keeping what is copied."
    [ "$was_running" -eq 1 ] && systemctl start "${APP_NAME}.service"
    exit 1
  fi
  own_copies "$DATA_DIR"
  chown "${APP_USER}:${APP_USER}" "$ENV_FILE" 2>/dev/null || true
  local lib
  lib="$(env_var CURO_LIBRARY_PATH)"
  if [ "$library" = copy ] && [ -n "$lib" ] && [ -d "$lib" ]; then
    own_copies "$lib"
  elif [ "$library" = share ] && [ -n "$lib" ]; then
    warn "The book library ${lib} stays Curodav's; Curo reads it, and writes to it only if you give its user the right to."
  fi
  # the import gives Curo its own folder sync port beside Curodav (CURO_SYNCTHING_PORT, 22100): let home addresses reach it
  home_access
  log "Starting Curo..."
  systemctl start "${APP_NAME}.service"
  if health_check; then
    log "Curo runs on your Curodav data: http://$(hostname -I 2>/dev/null | awk '{print $1}'):${TARGET_PORT}/ (sign in with Curodav's account)."
  else
    err "Curo did not come up healthy; 'curo-ctl logs core' shows why. Curodav is untouched."
    exit 1
  fi
}
