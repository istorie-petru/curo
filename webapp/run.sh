#!/usr/bin/env bash
# One-command launch of the web app on http://127.0.0.1:8300 with your own data.
#
#   ./run.sh                   the app 
#   ./run.sh skipauth          no login for this run (loopback only); the saved account and password are untouched
#   ./run.sh preview [PORT]    a throwaway copy for checking work: its own seeded database in /tmp, all modules on,
#                              no login, first free port from 8310. It never reads or writes ~/.curo, never uses
#                              port 8300, and never touches a running server or its login.
set -euo pipefail
cd "$(dirname "$0")"

PREVIEW=0
PREVIEW_PORT=""
for arg in "$@"; do
  case "$arg" in
    skipauth|--skipauth|--skip-auth) export CC_SKIP_AUTH=1; echo "==> Login skipped for this run (loopback only)." ;;
    preview|--preview) PREVIEW=1 ;;
    [0-9]*) PREVIEW_PORT="$arg" ;;
    *) echo "Unknown option: $arg (supported: skipauth, preview [PORT])" >&2; exit 2 ;;
  esac
done

port_taken() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

# 5.4.1 dropped caldav, whose urllib3-future shared the urllib3 folder; uninstalling it can leave urllib3 half gone.
repair_urllib3() { uv run python -c "import urllib3" 2>/dev/null || uv sync --quiet --reinstall-package urllib3; }

if [[ "$PREVIEW" == 1 ]]; then
  PORT="${PREVIEW_PORT:-8310}"  # Curodav's previews keep 8100 and up
  if [[ -z "$PREVIEW_PORT" ]]; then
    while port_taken "$PORT"; do PORT=$((PORT + 1)); done
  elif port_taken "$PORT"; then
    echo "!!> Port $PORT is already in use." >&2; exit 1
  fi
  [[ "$PORT" != 8300 ]] || { echo "!!> Port 8300 is the real app's; pick another." >&2; exit 1; }
  DATA="/tmp/curo-preview-$PORT"
  mkdir -p "$DATA"
  unset CC_AUTH_USERNAME CC_AUTH_PASSWORD CC_AUTH_SECRET CC_ENV_FILE CC_FILES_DIR CC_MUSIC_DIR CC_BACKUP_DIR CC_PHOTO_CACHE_DIR \
        CURODAV_AUTH_USERNAME CURODAV_AUTH_PASSWORD CURODAV_AUTH_SECRET CURODAV_ENV_FILE CURODAV_FILES_DIR CURODAV_MUSIC_DIR \
        CURODAV_DB_PATH CURODAV_BACKUP_DIR CURODAV_PHOTO_CACHE_DIR
  export CC_DB_PATH="$DATA/curo.sqlite" CC_SKIP_AUTH=1 CC_DEPLOY_MODE=local
  export CURO_PORT="$PORT"
  # The modules a preview forces on (Settings, Plugins says Always on); CC_MODULES= ./run.sh preview forces none, to try the switches.
  export CC_MODULES="${CC_MODULES-notebook,library,pineart,finance,academic,teaching,captures,accounts,texign}"
  uv sync --quiet --extra ai  # Captures' AI packages too, so a preview can try the models (plain uv sync would remove them)
  repair_urllib3
  uv run --quiet python scripts/build_static_bundle.py
  if [[ ! -f "$CC_DB_PATH" ]]; then
    echo "==> Seeding a new preview database in $DATA ..."
    PYTHONPATH=src uv run --quiet python scripts/seed_preview.py "$CC_DB_PATH"
  fi
  # Documents to explore (My details, notes to copy in, one document of every kind, a template); added once per database.
  PYTHONPATH=src uv run --quiet python scripts/seed_preview_documents.py "$CC_DB_PATH" || echo "!!> Documents preview data could not be added." >&2
  # Feeds: three made-up feeds read from text, never fetched (added once per database).
  PYTHONPATH=src uv run --quiet python scripts/seed_preview_feeds.py "$CC_DB_PATH" || echo "!!> Feeds preview data could not be added." >&2
  # Academic: a university semester and a school year you teach in, both running today (added once per database).
  PYTHONPATH=src uv run --quiet python scripts/seed_preview_academic.py "$CC_DB_PATH" || echo "!!> Academic preview data could not be added." >&2
  # Feeds, Tracker and Music: something in each, so scripts/measure_windows.js can open their windows (added once per database).
  PYTHONPATH=src uv run --quiet python scripts/seed_preview_plugins.py "$CC_DB_PATH" || echo "!!> Plugin preview data could not be added." >&2
  echo "==> Preview on http://127.0.0.1:$PORT (data in $DATA, delete the folder to start fresh)"
  exec uv run --quiet uvicorn src.main:app --host 127.0.0.1 --port "$PORT"
fi

# A leftover server on :8300 would keep answering (with its old login
# setting) while the new one fails to bind, so refuse to start instead.
if port_taken 8300; then
  echo "!!> Port 8300 is already in use (an earlier run still going?). Stop it and retry." >&2
  exit 1
fi

echo "==> Syncing dependencies (uv sync)..."
uv sync
repair_urllib3
uv run python scripts/build_static_bundle.py

echo "==> Starting web app on http://127.0.0.1:8300 ..."
uv run python -m src.main
