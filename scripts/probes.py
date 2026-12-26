"""Save two synthetic human hand-offs for the operator's recent history."""

import json
import uuid
from pathlib import Path

import httpx

with httpx.Client(base_url="http://127.0.0.1:18762", trust_env=False, timeout=45) as c:
    auth = c.post("/api/login/ops").raise_for_status().json()
    assert auth["mode"]["generation"] == "离线原文提取"
    c.headers["authorization"] = auth["token"]
    rows = []
    for q, oid, cat, reason in [
        ("盒子撕掉了还能反悔吗", "B201", "wear", "需要核实诉求或人工处理"),
        ("我的退款到账了吗？", "A102", "care", "模拟订单系统未查到进度"),
    ]:
        r = (
            c.post(
                "/api/ask",
                json=dict(
                    q=q,
                    order=oid,
                    shop=oid[0],
                    cat=cat,
                    session=uuid.uuid4().hex,
                    fresh=True,
                ),
            )
            .raise_for_status()
            .json()
        )
        assert r["route"] == "人工" and not r["refs"] and r["reason"] == reason
        rows.append(r)
        print(r["id"], reason)
    Path("docs/results").mkdir(exist_ok=True)
    Path("docs/results/handoffs.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    )
