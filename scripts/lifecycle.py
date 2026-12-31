"""Exercise promotion policy replacement in an isolated API client, without the worker."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

QUESTION = "优惠券可以叠加吗"
V1 = "A-WEAR-03-v1"
V2 = "A-WEAR-03-v2"
TEXT = {
    V1: "店铺优惠券每单限用 1 张，不能与满减叠加。",
    V2: "店铺优惠券每单限用 2 张，不能与满减叠加。",
    "": "暂时无法确认，请转交专员核实。",
}


def run(client, *, database):
    """Mutating fixture for a fresh test database only. Never use a live HTTP client."""
    from fastapi.testclient import TestClient
    from sqlalchemy.engine import make_url

    from app import store as db

    url = db.engine.url
    if not isinstance(client, TestClient) or url != make_url(database):
        raise ValueError("仅允许对指定隔离库运行测试客户端")
    if url.get_backend_name() == "sqlite":
        safe = db.cache.redis is None and Path(url.database).name in {
            "qa.db",
            "lifecycle.db",
        }
    else:
        safe = (
            url.get_backend_name() == "mysql"
            and url.host == "127.0.0.1"
            and url.database == "history"
            and url.username == "qa"
            and db.cache.redis is not None
            and db.cache.redis.connection_pool.connection_kwargs["host"] == "127.0.0.1"
        )
    if not safe or os.getenv("QH_WORKER") != "0":
        raise ValueError("请使用隔离测试配置")
    with db.engine.connect() as conn:
        if db.get(conn, db.policies, V2):
            raise ValueError("请使用全新隔离测试库")
    rows = []

    def record(phase, label, expected, observed):
        rows.append(
            dict(
                phase=phase,
                step=label,
                expected=expected,
                observed=observed,
                passed=expected == observed,
            )
        )

    def login():
        return {
            "authorization": client.post("/api/login/ops")
            .raise_for_status()
            .json()["token"]
        }

    user = login()
    other = login()

    def ask(phase, oid, route, key):
        answer = (
            client.post(
                "/api/ask",
                headers=user,
                json=dict(q=QUESTION, order=oid, session="promo"),
            )
            .raise_for_status()
            .json()
        )
        record(
            phase,
            "提问 · " + oid,
            dict(order=oid, route=route, refs=[key] if key else [], text=TEXT[key]),
            dict(
                order=answer["order"],
                route=answer["route"],
                refs=[p["id"] for p in answer["refs"]],
                text=answer["text"],
            ),
        )
        return answer["id"]

    def cite(phase, message, trace, key, status, oid="", date="", headers=None):
        res = client.get(f"/api/answers/{trace}/source/{key}", headers=headers or user)
        data = res.json()
        expected = dict(status=status)
        observed = dict(status=res.status_code)
        if status == 200:
            expected.update(order=oid, date=date, policy=key, body=TEXT[key])
        else:
            expected["detail"] = {
                404: "原回答引用不可用，请重新提问",
                409: "原回答的适用政策已变化，请重新提问",
            }[status]
        if res.is_success:
            observed.update(
                order=data["order"],
                date=data["date"],
                policy=data["policy"]["id"],
                body=data["policy"]["body"],
            )
        else:
            observed["detail"] = data.get("detail")
            if set(data) != {"detail"}:
                observed["unexpected_fields"] = True
        record(phase, message, expected, observed)

    def replay(phase, trace, before, after, route):
        result = (
            client.post("/api/replay/" + trace, headers=user).raise_for_status().json()
        )
        record(
            phase,
            "重跑原问题 · A101",
            dict(
                route=route,
                answer="changed",
                added=[after] if after else [],
                removed=[before],
            ),
            dict(route=result["after"]["route"], **result["changes"]),
        )

    phase = "原版生效"
    old = ask(phase, "A101", "FAQ", V1)
    cached = ask(phase, "A101", "缓存", V1)
    early = ask(phase, "A090", "FAQ", V1)
    cite(phase, "另一个登录打开缓存引用", cached, V1, 404, headers=other)
    cite(phase, "原登录打开缓存引用", cached, V1, 200, "A101", "2026-12-15")

    phase = "审核未发布"
    form = dict(
        shop="A",
        cat="wear",
        topic="promo",
        code="03",
        title="优惠叠加",
        basis="bought",
        start="2026-12-13",
        faq=QUESTION,
    )
    draft = (
        client.post(
            "/api/import",
            headers=user,
            files={"file": ("新券规.md", TEXT[V2])},
            data={"meta": json.dumps(form)},
        )
        .raise_for_status()
        .json()
    )
    if draft["id"] != V2:
        raise ValueError("请使用全新隔离测试库")
    client.post("/api/review/" + V2, headers=user).raise_for_status()
    ask(phase, "A101", "缓存", V1)
    cite(phase, "回查原版", old, V1, 200, "A101", "2026-12-15")

    def change(op):
        impact = client.get("/api/impact/" + V2, headers=user).raise_for_status().json()
        client.post(
            f"/api/{op}/{V2}", headers={**user, "X-Policy-Snapshot": impact["stamp"]}
        ).raise_for_status()

    phase = "换版后"
    change("publish")
    cite(phase, "A101 旧引用失效", cached, V1, 409)
    cite(phase, "A090 原引用仍适用", early, V1, 200, "A090", "2026-11-26")
    current = ask(phase, "A101", "FAQ", V2)
    ask(phase, "A101", "缓存", V2)
    ask(phase, "A090", "FAQ", V1)
    replay(phase, old, V1, V2, "FAQ")
    cite(phase, "核实新版购买日", current, V2, 200, "A101", "2026-12-15")

    phase = "撤回后"
    change("withdraw")
    cite(phase, "A101 新引用失效", current, V2, 409)
    cite(phase, "A101 原版不可复活", old, V1, 409)
    ask(phase, "A101", "人工", "")
    ask(phase, "A090", "缓存", V1)
    cite(phase, "A090 原引用仍适用", early, V1, 200, "A090", "2026-11-26")
    replay(phase, current, V2, "", "人工")
    return dict(
        question=QUESTION,
        total=len(rows),
        passed=sum(r["passed"] for r in rows),
        rows=rows,
    )


def isolated():
    # Run only as the script entry point. Set the database before importing app.
    import sys
    from unittest.mock import patch

    if "app.store" in sys.modules:
        raise RuntimeError("请在独立 Python 进程中执行回放")
    with TemporaryDirectory() as tmp, patch.dict(os.environ):
        os.environ.update(
            QH_DB="sqlite:///" + str(Path(tmp) / "lifecycle.db"), QH_WORKER="0"
        )
        for key in ("QH_REDIS", "QH_MODE", "QH_ENDPOINT", "QH_API_KEY", "QH_MILVUS"):
            os.environ.pop(key, None)
        from fastapi.testclient import TestClient

        from app.main import app

        with TestClient(app) as client:
            return run(client, database=os.environ["QH_DB"])


if __name__ == "__main__":
    import contextlib
    import sys

    with contextlib.redirect_stdout(sys.stderr):
        report = isolated()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["passed"] != report["total"] or report["total"] != 20:
        raise SystemExit(1)
