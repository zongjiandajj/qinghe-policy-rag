#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export QH_ACCEPTANCE=1
tmp=$(mktemp -d .local/check.XXXXXX)
QH_DB="sqlite:///$tmp/ui.db" .venv/bin/python -m uvicorn app.main:app --port 18763 >"$tmp/server.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
curl -sf --retry 10 --retry-connrefused --retry-delay 1 http://127.0.0.1:18763/health
.venv/bin/python scripts/manage_walk.py
