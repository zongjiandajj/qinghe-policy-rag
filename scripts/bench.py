"""Run from the repository root with python -m scripts.bench in an isolated QA environment."""

import json
import os
import random
import sys
import time
from importlib.metadata import version
from pathlib import Path

from fastapi.testclient import TestClient

from app import engine, govern, search
from app import eval as ev
from app import store as db
from app.data import seed
from app.main import app
from app.vector import BUDGET, COL, client

OUT = Path("docs/results")
OUT.mkdir(exist_ok=True)


def save(name, x):
    (OUT / (name + ".json")).write_text(
        json.dumps(x, ensure_ascii=False, indent=2) + "\n"
    )


def bootstrap():
    assert (
        os.environ["QH_MODE"] == "BGE-M3"
        and COL.startswith("qh_qa_")
        and db.engine.url.database.startswith("qh_qa_")
    )
    assert os.environ["QH_REDIS"].endswith("/9")
    assert not engine.online()
    db.init()
    for j in db.rows(db.jobs):
        if j["state"] != "done":
            result = govern.process(j["id"], True)
            print(result, flush=True)
            assert result["state"] == "done"
    return db.identity("ops")


def evaluate(u):
    docs = db.rows(db.policies)
    limits = {
        "documents": len(docs),
        "children": sum(len(search.chunks(p)) for p in docs),
        "sha256": db.digest(docs),
        "budget": BUDGET,
        "seed": 17,
        "mode": "INT8 CPU / BGE-M3 + bge-reranker-v2-m3",
        "source": "合成数据，按预设业务规则指定证据",
    }
    limits["packages"] = {
        k: version(k)
        for k in ("onnxruntime", "pymilvus", "tokenizers", "numpy", "jieba")
    }
    limits["server"] = client().get_server_version()
    limits["threads"] = int(os.getenv("QH_THREADS", "4"))
    expected_ids = {k for p in docs for k in search.chunks(p)}
    got = client().query(
        COL, filter="", limit=1000, output_fields=["id"], consistency_level="Strong"
    )
    assert {x["id"] for x in got} == expected_ids
    limits["indexed"] = len(got)
    assert sorted(seed(), key=lambda p: p["id"]) == docs
    random.seed(17)
    ev.compare(u, "换货", "A101", "hybrid")  # warm both models
    dev = [ev.run(u, "dev", "hybrid", w) for w in [0.6, 0.3, 0.8]]
    best = max(dev, key=lambda r: (r["recall"], r["rr"]))["weight"]
    print("selected weight", best, flush=True)
    os.environ["QH_WEIGHT"] = str(best)
    test = [ev.run(u, "test", m, best) for m in ("dense", "hybrid")]
    challenge = [ev.run(u, "challenge", m, best) for m in ("dense", "hybrid")]
    save(
        "retrieval",
        dict(config=limits, dev=dev, weight=best, test=test, challenge=challenge),
    )
    # The serving application initializes jieba in its FastAPI lifespan.
    begin = time.perf_counter()
    search.jieba.initialize()
    init_ms = round(1000 * (time.perf_counter() - begin), 2)
    print([{k: v for k, v in r.items() if k != "rows"} for r in test], flush=True)
    cases = [
        ("退货运费谁承担", "02"),
        ("优惠券可以叠加吗", "03"),
        ("多久发货", "04"),
        ("退款一般多久到账", "05"),
        ("怎么开发票", "07"),
        ("大号尺寸是多少", "09"),
        ("这单拆封了还能退吗？", "01"),
        ("不支持七天无理由", "01"),
        ("支持七天无理由", "01"),
        ("能换一件吗", "06"),
        ("什么时候发货", "04"),
        ("运费要我付吗", "02"),
        ("小号尺寸是多少", ""),
        ("能赔付吗", ""),
        ("我的退款到账了吗？", ""),
        ("怎么申请发票", "07"),
    ]
    trace = []
    for q, target in cases:
        a = engine.ask(u, engine.Ask(q=q, order="A101", fresh=True, session="bench"))
        trace.append(dict(q=q, target=ev.gold("A101", target), answer=a))
    faq = [r for r in trace if r["answer"]["route"] == "FAQ"]
    errs = [
        r
        for r in faq
        if [p["id"] for p in r["answer"]["refs"]] != r["target"]
        or r["answer"]["text"] != r["answer"]["refs"][0]["body"]
    ]
    summary = dict(
        jieba_init_ms=init_ms,
        n=len(trace),
        direct=len(faq),
        wrong=len(errs),
        p95=ev.pct([r["answer"]["trace"]["ms"]["总计"] for r in faq]),
        extract_p95=ev.pct(
            [
                r["answer"]["trace"]["ms"]["生成"]
                for r in trace
                if "生成" in r["answer"]["trace"]["ms"]
            ]
        ),
    )
    latencies = []
    with TestClient(app) as c:
        c.headers["authorization"] = c.post("/api/login/ops").json()["token"]
        for _ in range(5):
            for x in faq:
                begin = time.perf_counter()
                r = (
                    c.post(
                        "/api/ask",
                        json=dict(q=x["q"], order="A101", fresh=True, session="timing"),
                    )
                    .raise_for_status()
                    .json()
                )
                elapsed = round(1000 * (time.perf_counter() - begin), 2)
                assert r["route"] == "FAQ" and not any(r["trace"]["calls"].values())
                latencies.append(dict(q=x["q"], ms=elapsed, id=r["id"]))
    summary.update(asgi_p95=ev.pct([x["ms"] for x in latencies]), asgi_n=len(latencies))
    save("routing", dict(summary=summary, rows=trace, asgi=latencies))
    print(summary, flush=True)
    assert not errs and all(
        sum(x["answer"]["trace"]["calls"].values()) == 0 for x in faq
    )


def withdrawal(u):
    k = "A-WEAR-02-v1"

    def count():
        return len(
            client().query(
                COL,
                filter=f'parent == "{k}"',
                output_fields=["id"],
                consistency_level="Strong",
            )
        )

    checks = []

    def query(q):
        r = engine.ask(u, engine.Ask(q=q, order="A101", session="withdraw"))
        checks.append([q, r["route"], [p["id"] for p in r["refs"]]])
        return r

    qs = ["退货运费谁承担", "退货的邮费算谁的"]
    db.cache.expire_answers()
    for q, route in zip(qs, ["FAQ", "RAG"]):
        assert query(q)["route"] == route
        assert query(q)["route"] == "缓存"
    before = count()
    govern.paused.set()
    govern.change(k, "withdraw", u)
    during = count()
    assert before == during > 0
    assert db.cache.redis.exists(*list(db.cache.redis.scan_iter("qh:answer:*"))) >= 2
    for q in qs:
        assert not query(q)["refs"]
    assert db.cache.read("faq:" + k)
    govern.paused.clear()
    for task in [k + ":withdrawn", k + ":withdrawn", k + ":live"]:
        assert govern.process(task, True)["state"] == "done"
    after = count()
    assert after == 0 and not db.cache.read("faq:" + k)
    save(
        "withdraw",
        dict(checks=checks, before=before, during=during, after=after, wrong=0),
    )
    print("withdraw ok", flush=True)


def access():
    with TestClient(app) as c:
        c.headers["authorization"] = c.post("/api/login/one").json()["token"]
        results = {}
        for q in ["退货运费谁承担", "拆封了能退吗", "我的退款到账了吗？"]:
            for oid in ["B201", "A102"]:
                r = c.post("/api/ask", json=dict(q=q, order=oid))
                results[q + oid] = r.status_code
                assert r.status_code == 403
        for path in ["source/B-WEAR-01-v1", "log", "manage"]:
            r = c.get("/api/" + path)
            results[path] = r.status_code
            assert r.status_code in (403, 404)
        r = c.post("/api/compare", json=dict(q="拆封了能退吗", order="B201"))
        results["compare"] = r.status_code
        assert r.status_code == 403
        for scope in [dict(shop="B", cat="wear"), dict(shop="A", cat="care")]:
            r = c.post("/api/ask", json=dict(q="退货运费谁承担", **scope))
            assert r.status_code == 403
            results[str(scope)] = r.status_code
        # Confirm that an already warm answer cannot survive a grant revocation.
        body = dict(q="退货运费谁承担", order="A101")
        assert c.post("/api/ask", json=body).json()["route"] == "FAQ"
        assert c.post("/api/ask", json=body).json()["route"] == "缓存"
        old = db.identity("one")
        try:
            with db.engine.begin() as conn:
                db.update(conn, db.users, "one", dict(old, scopes=[]))
            r = c.post("/api/ask", json=body)
            assert r.status_code == 403 and "买家" not in r.text
            results["warm_revoke"] = r.status_code
        finally:
            with db.engine.begin() as conn:
                db.update(conn, db.users, "one", old)
        save("access", dict(checks=results, leaks=0))
        print("access ok", flush=True)


def business(u):
    checks = []
    for oid, question, expected, contains in [
        ("A101", "这单拆封了还能退吗？", "RAG", "吊牌"),
        ("A102", "这单拆封了还能退吗？", "RAG", "不支持"),
        ("B201", "这单拆封了还能退吗？", "RAG", "不支持"),
        ("A090", "这单拆封了还能退吗？", "RAG", "可申请"),
        ("A104", "这单拆封了还能退吗？", "RAG", "超过"),
        ("A101", "大号尺寸是多少", "FAQ", "112"),
        ("A103", "小号尺寸是多少", "FAQ", "96"),
        ("A101", "我的退款到账了吗？", "订单", "尚未到账"),
        ("A102", "我的退款到账了吗？", "人工", "核实"),
    ]:
        r = engine.ask(
            u,
            engine.Ask(
                q=question,
                order=oid,
                shop=oid[0],
                cat="care" if oid == "A102" else "wear",
                fresh=True,
            ),
        )
        checks.append(r)
        assert r["route"] == expected and contains in r["text"], r
        if oid == "A090":
            assert r["refs"][0]["version"] == 1
        for field in ["dense", "sparse", "fusion", "rerank"]:
            for chunk, score in r["trace"].get(field, []):
                assert chunk.startswith(
                    oid[0] + ("-CARE-" if oid == "A102" else "-WEAR-")
                )
    f = govern.Form(
        shop="A",
        cat="wear",
        topic="promo",
        code="03",
        start="2026-12-13",
        basis="bought",
        title="优惠叠加",
        faq="优惠券可以叠加吗",
    )
    p = govern.preview(f, "政策示例.md", Path("examples/政策示例.md").read_bytes(), u)
    for op in ["review", "publish"]:
        govern.change(p["id"], op, u)
    assert govern.process(p["id"] + ":live")["state"] == "done"
    for oid, v in [("A090", 1), ("A101", 2)]:
        r = engine.ask(u, engine.Ask(q=f.faq, order=oid, fresh=True))
        assert r["refs"][0]["version"] == v
        checks.append(r)
    save("business", checks)
    print("business ok", flush=True)


if __name__ == "__main__":
    u = bootstrap()
    if "skip-eval" not in sys.argv:
        evaluate(u)
    access()
    business(u)
    withdrawal(u)
