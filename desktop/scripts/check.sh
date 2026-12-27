#!/bin/sh
# Every test, the windows included, on a hidden display (GTK's Broadway) and a private session bus: nothing shows on the
# desktop, nothing reaches the real GNOME calendar, keyring or Syncthing, and no sound is played. Run before each commit;
# CI runs the same. Needs gtk4-broadwayd (gtk4) and dbus-run-session (dbus).
set -eu
cd "$(dirname "$0")/.."
PY="${PYTHON:-.venv/bin/python}"
[ -x "$PY" ] || PY=python3
D=$(( 40 + $$ % 50 ))
HOME_DIR=$(mktemp -d "${TMPDIR:-/tmp}/curodav-check.XXXXXX")
# its own runtime folder too: GNOME's file and portal helpers started on the private bus can't reach the desktop's
RUN_DIR="$HOME_DIR/run"
mkdir -m 700 "$RUN_DIR"
XDG_RUNTIME_DIR="$RUN_DIR" gtk4-broadwayd ":$D" >/dev/null 2>&1 &
B=$!
trap 'kill $B 2>/dev/null || true; rm -rf "$HOME_DIR"' EXIT INT TERM
sleep 0.5
XDG_RUNTIME_DIR="$RUN_DIR" GIO_USE_VFS=local GDK_DEBUG=no-portals dbus-run-session -- env -u WAYLAND_DISPLAY -u DISPLAY GDK_BACKEND=broadway BROADWAY_DISPLAY=":$D" CURO_HIDDEN=1 \
  CURO_AUDIO_SINK=fakesink CURO_NO_KEYRING=1 CURO_HOME="$HOME_DIR" \
  nice "$PY" -m pytest -q "$@"
