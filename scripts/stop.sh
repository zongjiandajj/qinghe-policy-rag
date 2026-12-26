#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ -f .local/web.pid ]; then
  pid=$(cat .local/web.pid)
  if ps -p "$pid" -o args= | grep -q 'uvicorn app.main:app .*18762' && lsof -a -p "$pid" -d cwd -Fn | grep -Fxq "n$PWD"; then
    kill -TERM "$pid"
    for n in 1 2 3 4 5 6 7 8 9 10 11 12; do
      if ! kill -0 "$pid" 2>/dev/null; then break; fi
      sleep 1
    done
  fi
fi
docker compose --profile web stop
