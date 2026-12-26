#!/usr/bin/env bash
# A scratch Curo server for core/sdk's ContractTest: a fresh seeded database in /tmp, sign-in on, one token per phone app.
#   tools/contract_server.sh [PORT]      (default 8471), then in another shell:
#   CURODAV_CONTRACT=/tmp/curo-contract-PORT/contract.json CURODAV_CONTRACT_URL=http://127.0.0.1:PORT \
#     ./gradlew :core:sdk:testDebugUnitTest --tests '*ContractTest*'
# It never reads or writes ~/.curo and never touches a running Curo. Delete the folder to start fresh.
set -euo pipefail
PORT="${1:-8471}"
WEB="$(cd "$(dirname "$0")/../../webapp" && pwd)"
DATA="/tmp/curo-contract-$PORT"
rm -rf "$DATA" && mkdir -p "$DATA"
cd "$WEB"
unset CC_FILES_DIR CC_MUSIC_DIR CC_BACKUP_DIR CC_ENV_FILE CURODAV_DB_PATH
export CC_DB_PATH="$DATA/curo.sqlite" CC_DEPLOY_MODE=local CC_MODULES="notebook,library,finance,academic,teaching,feeds,texign"
export CC_AUTH_USERNAME=contract CC_AUTH_PASSWORD="contract-$RANDOM-$RANDOM" PYTHONPATH="$WEB:$WEB/src"
uv sync --quiet
CC_SKIP_AUTH=1 uv run --quiet python scripts/seed_preview.py "$CC_DB_PATH" >/dev/null
CC_SKIP_AUTH=1 uv run --quiet python scripts/seed_preview_academic.py "$CC_DB_PATH" >/dev/null || echo "!!> Academic data could not be added" >&2
uv run --quiet python ../android/tools/contract_seed.py "$CC_DB_PATH" "$DATA/contract.json"
echo "==> Contract server on http://127.0.0.1:$PORT, seed in $DATA/contract.json"
exec uv run --quiet uvicorn src.main:app --host 127.0.0.1 --port "$PORT"
