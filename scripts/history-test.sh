#!/bin/sh
# Real MySQL + Redis integration in a throwaway project. No app .env or model needed.
set -eu
cd "$(dirname "$0")/.."
python_bin=${PYTHON:-python}
tmp=$(mktemp -d)
project=qh-history-$(openssl rand -hex 8)
export QA_PASS=$(openssl rand -hex 20)
export QA_ROOT=$(openssl rand -hex 20)
cat > "$tmp/compose.yaml" <<'YAML'
services:
  mysql:
    image: mysql:8.0.43
    environment:
      MYSQL_DATABASE: history
      MYSQL_USER: qa
      MYSQL_PASSWORD: ${QA_PASS}
      MYSQL_ROOT_PASSWORD: ${QA_ROOT}
    ports: ["127.0.0.1::3306"]
    healthcheck:
      test: ["CMD-SHELL", "MYSQL_PWD=$$MYSQL_PASSWORD mysql -h127.0.0.1 -uqa history -e 'SELECT 1'"]
      interval: 2s
      timeout: 3s
      retries: 40
  redis:
    image: redis:7.2
    ports: ["127.0.0.1::6379"]
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 2s
      timeout: 3s
      retries: 15
YAML
compose_history() {
  docker compose --env-file /dev/null -f "$tmp/compose.yaml" -p "$project" "$@"
}
cleanup_history() {
  compose_history down -v
  rm -f "$tmp/compose.yaml"
  rmdir "$tmp"
}
trap cleanup_history EXIT
compose_history up -d --wait --wait-timeout 100
sql_addr=$(compose_history port mysql 3306)
redis_addr=$(compose_history port redis 6379)
export QH_DB="mysql+pymysql://qa:$QA_PASS@$sql_addr/history?charset=utf8mb4"
export QH_REDIS="redis://$redis_addr/0" QH_WORKER=0
unset QH_API_KEY QH_ENDPOINT QH_MODE
"$python_bin" - <<'PY'
from fastapi.testclient import TestClient
from app.main import app
from app import store as db

with TestClient(app) as c:
    mode = c.get("/health").raise_for_status().json()
    assert mode["sql"] == "mysql" and mode["cache"] == "Redis"
    c.headers["authorization"] = c.post("/api/login/ops").json()["token"]

    masked = c.post("/api/ask", json={
        "order":"A101","q":"电话 139-0000-0000，退款进度"
    }).raise_for_status().json()
    assert "※" in masked["masked_input"]
    with db.engine.connect() as conn:
        saved = db.get(conn, db.audit, masked["id"])["trace"]["question"]
    assert "139-0000-0000" not in saved and "※" in saved
    sessions = [db.cache.redis.get(k) for k in db.cache.redis.scan_iter("qh:session:*")]
    assert sessions and all(b"139-0000-0000" not in value for value in sessions)
    print("PASS MySQL / Redis: contacts masked before trace and conversation persistence")
    policies = c.get("/api/order-policies?left=A090&right=A104&topic=return").raise_for_status().json()
    assert policies["comparison"] == "different"
    assert [side["return_window"]["remaining"] for side in policies["sides"]] == [8,-3]

    def ask():
        return c.post("/api/ask", json={"order": "A101", "q": "退货运费谁承担"}).raise_for_status().json()

    assert ask()["route"] == "FAQ"
    cached = []
    for _ in range(27):
        answer = ask()
        assert answer["route"] == "缓存"
        cached.append(answer["id"])
    citation = "/api/answers/" + cached[-1] + "/source/A-WEAR-02-v1"
    assert c.get(citation).raise_for_status().json()["date"] == "2026-12-15"
    logs = c.get("/api/log").raise_for_status().json()
    assert [log["id"] for log in logs] == list(reversed(cached[-25:]))
    first_token = c.headers["authorization"]
    c.headers["authorization"] = c.post("/api/login/ops").raise_for_status().json()["token"]
    assert c.get(citation).status_code == 404
    def followup():
        return c.post("/api/ask", json={"q": "这单呢"}).raise_for_status().json()
    assert not followup()["order"]
    c.headers["authorization"] = first_token
    assert followup()["order"] == "A101"
    def session_keys():
        return set(db.cache.redis.scan_iter("qh:session:*"))
    keys = session_keys()
    assert len(keys) == 2
    db.cache.expire_answers()
    assert c.post("/api/replay/" + cached[-1]).raise_for_status().json()["after"]["route"] == "FAQ"
    assert session_keys() == keys and ask()["route"] == "FAQ"
    def status(question, order=""):
        return c.post("/api/ask", json={"q": question, "order": order}).raise_for_status().json()

    assert status("退款和快递进度", "A101")["choices"] == ["退款进度", "物流进度"]
    first = status("先查退款")
    assert first["next_query"] == "物流进度" and "审核中" in first["text"]
    c.headers["authorization"] = c.post("/api/login/ops").raise_for_status().json()["token"]
    assert status("另一项呢")["route"] != "订单"
    c.headers["authorization"] = first_token
    assert "签收" in status("另一项呢")["text"]
    assert status("另一项呢")["route"] != "订单"
    print("PASS Redis: pending order choice scoped to login, consumed by next turn")

    mixed = status("快递到哪了？退货运费谁承担", "A101")
    assert mixed["next_query"] == "退货运费谁承担" and not mixed["refs"]
    c.headers["authorization"] = c.post("/api/login/ops").raise_for_status().json()["token"]
    assert not status("另一项呢")["refs"]
    c.headers["authorization"] = first_token
    manual = status("剪掉吊牌了，拆封还能退吗", "A101")
    sheet = "/api/handoff/" + manual["id"]
    assert "吊牌" in c.get(sheet).raise_for_status().json()["text"]
    c.headers["authorization"] = c.post("/api/login/ops").raise_for_status().json()["token"]
    assert c.get(sheet).status_code == 404
    c.headers["authorization"] = first_token
    mixed = status("快递到哪了？退货运费谁承担", "A101")
    key = "A-WEAR-02-v1"
    impact = c.get("/api/impact/" + key).raise_for_status().json()
    assert impact["gaps"] == 4
    c.post("/api/withdraw/" + key, headers={"X-Policy-Snapshot": impact["stamp"]}).raise_for_status()
    assert c.get(citation).status_code == 409
    print("PASS MySQL / Redis: original login, order date and stale citation refusal")
    assert c.get(sheet).status_code == 200
    c.post("/api/withdraw/A-WEAR-01-v2").raise_for_status()
    assert c.get(sheet).status_code == 409
    print("PASS MySQL / Redis: handoff limited to original login and current snapshot")
    policy = status("另一项呢")
    assert policy["order"] == "A101" and policy["reason"] == "缺少适用条款"
    assert not policy["refs"] and policy["route"] == "人工"
    print("PASS Redis: mixed follow-up rechecks MySQL version after withdrawal")
    trial = c.post("/api/replay/" + cached[-1]).raise_for_status().json()
    assert trial["after"]["route"] == "人工"
    assert trial["changes"] == {"added": [], "removed": [key], "answer": "changed"}
    assert ask()["route"] == "人工"
    mobile = status("Ａ１０３的退款进度", "A101")
    assert mobile["order"] == "A103" and "19 日到账" in mobile["text"]
    bad = status("A101X的物流进度", "A103")
    assert bad["route"] == "追问" and not bad["order"]
    assert status("这笔呢")["route"] != "订单"
    print("PASS Redis: ambiguous mobile order cannot reuse a selected order")
    plan = status("A101退款进度，A103物流状态", "A101")
    assert plan["choice_topics"] == {"A101":"退款进度", "A103":"物流进度"}
    c.headers["authorization"] = c.post("/api/login/ops").raise_for_status().json()["token"]
    assert status("A103")["route"] != "订单"
    c.headers["authorization"] = first_token
    selected = status("A103")
    assert selected["trace"]["question"] == "物流进度" and "签收" in selected["text"]
    named = status("订单号 A101 的退款进展，订单编号为 Ａ１０３ 的物流状态")
    assert named["choice_topics"] == plan["choice_topics"]
    assert "审核中" in status("订单编号：Ａ１０１")["text"]
    assert status("订单号 A101 和订单编号 A103 的退款进展")["choices"] == ["A101", "A103"]
    assert "19 日到账" in status("订单号是 A103")["text"]
    pair = status("订单号A101的退款进展与快递进度，拆封了还能退吗")
    assert pair["choices"] == ["退款进度", "物流进度"]
    assert status("先看物流")["next_query"] == "退款进度"
    assert status("另一项呢")["next_query"] == "拆封了还能退吗"
    assert status("另一项呢")["reason"] == "缺少适用条款"
    assert status("退款和物流进展，拆封了还能退吗", "A101")["choices"] == ["退款进度", "物流进度"]
    assert status("订单号：Ａ１０１，先查快递状态")["next_query"] == "退款进度"
    assert status("A101 的退款进展")["next_query"] == "拆封了还能退吗"
    assert status("订单号 A101，另一项呢")["reason"] == "缺少适用条款"
    print("PASS Redis: same-order selectors keep pending questions and recheck withdrawal")
    print("PASS Redis: progress intent bound to selected order and original login")
    combined = status("我的退款一般多久到账？退款审核通过了吗", "A101")
    assert combined["route"] == "订单" and "审核中" in combined["text"]
    assert combined["next_query"] == "我的退款一般多久到账"
    second = status("另一项呢")
    assert [p["id"] for p in second["refs"]] == ["A-WEAR-05-v1"]
    assert status("退款进展", "A103")["text"] == "已于 12 月 19 日到账"
    print("PASS MySQL / Redis: separate progress from general timing, switch order")
    print("PASS MySQL / Redis: newest 25, login isolation, replay, withdrawal, stale cache exclusion")

    import json
    import os
    from pathlib import Path
    from scripts.lifecycle import run

    lifecycle = run(c, database=os.environ["QH_DB"])
    assert lifecycle["passed"] == lifecycle["total"] == 20
    assert lifecycle == json.loads(Path("docs/results/policy-lifecycle.json").read_text())
    print("PASS MySQL / Redis: 20 coupon lifecycle steps match isolated SQLite replay")
PY
compose_history stop redis
"$python_bin" - <<'PY'
from fastapi.testclient import TestClient
from app.main import app

with TestClient(app) as c:
    for result in (c.get("/health"), c.post("/api/login/ops")):
        assert result.status_code == 503 and "缓存服务" in result.json()["detail"]
    print("PASS unavailable Redis returns 503")
PY
