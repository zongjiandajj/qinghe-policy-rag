#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
unset QH_REDIS QH_MODE QH_API_KEY QH_ENDPOINT QH_MILVUS
export QH_ACCEPTANCE=1
mkdir -p .local
if curl -s --max-time 2 http://127.0.0.1:18763/health >/dev/null; then
  echo '验收端口已被占用，请勿在其他实例上执行写入测试'
  exit 1
fi
tmp=$(mktemp -d .local/check.XXXXXX)
QH_DB="sqlite:///$tmp/ui.db" .venv/bin/python -m uvicorn app.main:app --port 18763 >"$tmp/server.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
curl -sf --retry 10 --retry-connrefused --retry-delay 1 http://127.0.0.1:18763/health
kill -0 "$pid"
.venv/bin/python scripts/manage_walk.py
