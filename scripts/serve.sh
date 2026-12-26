#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/env.sh
exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18762
