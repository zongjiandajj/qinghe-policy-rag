#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
scripts/check-models.sh
. scripts/env.sh
key=qh_qa_$(openssl rand -hex 5)
docker compose exec -T mysql sh -c 'MYSQL_PWD=$MYSQL_ROOT_PASSWORD mysql -uroot' <<SQL
CREATE DATABASE $key CHARACTER SET utf8mb4;
GRANT ALL ON $key.* TO 'policy'@'%';
SQL
export QH_DB="${QH_DB%/policy*}/$key?charset=utf8mb4" QH_REDIS=redis://127.0.0.1:23709/9 QH_WORKER=0 QH_MODE=BGE-M3 QH_COLLECTION="$key"
unset QH_API_KEY QH_ENDPOINT
echo "$key" > .local/last-qa
.venv/bin/python -m scripts.bench "$@"
