#!/usr/bin/env bash
# Runs the contract (core) tests first, then everything, in parallel. ./check.sh -k name narrows it.
set -euo pipefail
cd "$(dirname "$0")"
uv run --quiet pytest -q -m core "$@"
uv run --quiet pytest -q -n auto "$@"
