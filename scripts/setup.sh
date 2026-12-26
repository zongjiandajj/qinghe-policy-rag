#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p .local
if [ ! -f .env ]; then
  umask 077
  printf 'QH_PASSWORD=%s\nQH_ROOT=%s\n' "$(openssl rand -hex 18)" "$(openssl rand -hex 24)" > .env
  if docker image inspect docker.m.daocloud.io/milvusdb/milvus:v2.6.6 >/dev/null 2>&1; then
    echo QH_IMAGE=docker.m.daocloud.io/milvusdb/milvus:v2.6.6 >> .env
  fi
fi
