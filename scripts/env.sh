set -a
. ./.env
QH_DB="mysql+pymysql://policy:$QH_PASSWORD@127.0.0.1:23706/policy?charset=utf8mb4"
QH_REDIS=redis://127.0.0.1:23709/0
QH_MILVUS=http://127.0.0.1:23730
unset QH_ROOT QH_PASSWORD
set +a
