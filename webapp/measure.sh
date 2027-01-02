#!/usr/bin/env bash
# Measures the app on a throwaway copy of real data (scripts/measure.py; ./measure.sh --help lists the options).
# Runs in a scope of its own, held to 4 GB, so it cannot starve the desktop. Where there is no user systemd (a cloud
# container, CI), it runs as it is, since no desktop shares the machine (CQ-10).
set -euo pipefail
cd "$(dirname "$0")"
run=(env PYTHONPATH=src ../.venv/bin/python scripts/measure.py "$@")
if command -v systemd-run >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
  exec systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 "${run[@]}"
fi
exec "${run[@]}"
