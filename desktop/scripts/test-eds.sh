#!/usr/bin/env bash
# Runs the Evolution Data Server tests in a throwaway session: its own HOME, XDG folders and D-Bus, so GNOME's real calendar
# and contacts are never touched.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
PY="${PYTHON:-.venv/bin/python}"
env -u DBUS_SESSION_BUS_ADDRESS HOME="$tmp" XDG_DATA_HOME="$tmp/d" XDG_CONFIG_HOME="$tmp/c" XDG_CACHE_HOME="$tmp/k" CURO_TEST_EDS=1 \
  dbus-run-session -- "$PY" -m pytest -q -m eds "$@" 2>&1 | grep -v '^dbus-daemon'
