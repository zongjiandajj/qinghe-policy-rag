#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
scripts/setup.sh
if curl -fsS --max-time 2 http://127.0.0.1:18762/health >/dev/null 2>&1; then
  echo '端口 18762 已有服务，请检查或先运行 scripts/stop.sh'
  exit 1
fi
if [ "${1:-}" = docker ]; then
  docker compose --profile web up --build -d --wait
elif [ "${1:-}" = docker-search ]; then
  scripts/check-models.sh
  QH_SEARCH=1 QH_MODE=BGE-M3 docker compose --profile web up --build -d --wait
else
  docker compose up -d --wait mysql redis minio milvus
  if [ ! -x .venv/bin/python ]; then
    uv venv --python 3.11
    uv pip install -r requirements.txt -r requirements-search.txt pytest playwright
  fi
  if [ -f models/enc.onnx ] && [ -f models/rank.onnx ]; then
    scripts/check-models.sh
    export QH_MODE=BGE-M3
  fi
  exec scripts/serve.sh
fi
if [ "${1:-}" = docker-search ]; then
  echo "等待索引任务同步（首次启动可能需要几分钟）"
  n=0
  until curl -fsS --max-time 10 http://127.0.0.1:18762/ready | grep -q '"ready":true'; do
    n=$((n+1))
    if [ "$n" -ge 100 ]; then
      echo '服务已启动，索引仍未就绪，请检查知识管理台的任务与 /ready'
      exit 1
    fi
    sleep 2
  done
fi
echo http://127.0.0.1:18762
