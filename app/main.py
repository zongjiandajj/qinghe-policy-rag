import os
import secrets
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Form, Header, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from redis.exceptions import RedisError

from . import citations, engine, govern, handoff
from . import store as db
from .data import CATS, ORDERS, SHOPS, TODAY


@asynccontextmanager
async def lifespan(app):
    db.init()
    engine.search.jieba.initialize()
    stop = threading.Event()
    if os.getenv("QH_WORKER", "1") == "1":
        th = threading.Thread(target=govern.worker, args=(stop,), daemon=True)
        th.start()
    try:
        yield
    finally:
        stop.set()
        if os.getenv("QH_WORKER", "1") == "1":
            th.join(10)


app = FastAPI(title="青禾 · 政策问答", lifespan=lifespan)


@app.exception_handler(RedisError)
async def cache_unavailable(request, exc):
    return JSONResponse(
        status_code=503, content={"detail": "缓存服务暂时不可用，请稍后重试"}
    )


def user(authorization: str = Header("")):
    k = db.cache.read("login:" + authorization)
    db.require(isinstance(k, str) and k, "请选择模拟身份", 401)
    return db.identity(k)


def admin(u=Depends(user)):
    db.require(u["ops"])
    return u


@app.get("/health")
def health():
    with db.engine.connect() as c:
        c.execute(db.sa.text("SELECT 1"))
    if db.cache.redis:
        db.cache.redis.ping()
    if os.getenv("QH_MODE") == "BGE-M3":
        from .vector import client

        client().get_server_version()
    return runtime_mode()


def runtime_mode():
    return dict(
        sql=db.engine.name,
        cache="Redis" if db.cache.redis else "内存",
        search=os.getenv("QH_MODE", "BM25"),
        generation=os.getenv("QH_MODEL", "deepseek-v4.1-flash")
        if os.getenv("QH_API_KEY") or os.getenv("QH_ENDPOINT")
        else "离线原文提取",
    )


@app.get("/ready")
def ready():
    mode = health()
    outstanding = [
        j
        for j in db.rows(db.jobs)
        if j.get("backend") != mode["search"] or j["state"] != "done"
    ]
    return dict(
        ready=not outstanding,
        pending=len(outstanding),
        failed=sum(j["state"] == "failed" for j in outstanding),
        **mode,
    )


@app.post("/api/login/{key}")
def login(key: str):
    u = db.identity(key)
    token = secrets.token_urlsafe(24)
    db.cache.set("login:" + token, key, 86400)
    return dict(
        token=token,
        user=u,
        orders=[handoff.known(o, o["id"]) for o in ORDERS.values() if db.allowed(u, o)],
        shops=SHOPS,
        cats=CATS,
        today=TODAY,
        topics=govern.TOPICS,
        mode=runtime_mode(),
    )


@app.post("/api/ask")
def ask(a: engine.Ask, u=Depends(user), authorization: str = Header("")):
    # Identical mock operators may have independent browser logins.
    return engine.ask(u, a, login_scope=db.digest(authorization))


@app.get("/api/handoff/{key}")
def sheet(key: str, u=Depends(user), authorization: str = Header("")):
    data = handoff.build(key, u, db.digest(authorization))
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


@app.get("/api/answers/{answer}/source/{key}")
def citation(answer: str, key: str, u=Depends(user), authorization: str = Header("")):
    data = citations.read(answer, key, u, db.digest(authorization))
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


@app.get("/api/source/{key}")
def source(key: str, u=Depends(user)):
    with db.engine.connect() as c:
        p = db.get(c, db.policies, key)
    db.require(db.allowed(u, p) and p["status"] == "live", "条款不可用", 404)
    return p


@app.get("/api/order-policies")
def order_policies(left: str, right: str, topic: str, u=Depends(user)):
    from .order_policies import compare as lookup

    return lookup(u, left, right, topic)


@app.get("/api/manage")
def manage(u=Depends(admin)):
    docs = [p for p in db.rows(db.policies) if db.allowed(u, p)]
    keys = {p["id"] for p in docs}
    return dict(
        docs=[govern.display(p, docs) for p in docs],
        jobs=[j for j in db.rows(db.jobs) if j["target"] in keys],
        paused=govern.paused.is_set(),
        topics=govern.TOPICS,
    )


@app.get("/api/impact/{key}")
def impact(key: str, u=Depends(admin)):
    return govern.impact(key, u)


@app.post("/api/import")
def upload(file: UploadFile, meta: str = Form(), u=Depends(admin)):
    try:
        f = govern.Form.model_validate_json(meta)
    except ValidationError:
        raise db.HTTPException(422, "检查编号、日期、主题和标题")
    return govern.preview(f, file.filename, file.file.read(3000001), u)


@app.post("/api/sync/{op}")
def control(op: str, u=Depends(admin)):
    if op == "pause":
        govern.paused.set()
    elif op == "resume":
        govern.paused.clear()
    else:
        with db.engine.connect() as c:
            j = db.get(c, db.jobs, op)
            db.require(j and db.allowed(u, db.get(c, db.policies, j["target"])))
        return govern.process(op, True)
    return {"paused": govern.paused.is_set()}


@app.post("/api/compare")
def compare(a: engine.Ask, u=Depends(admin)):
    from .contrast import compare as contrast

    return contrast(u, a)


@app.get("/api/lifecycle")
def lifecycle_example(u=Depends(admin)):
    from .lifecycle import example

    return example()


@app.get("/api/log")
def history(u=Depends(admin)):
    return db.recent_traces(u)


@app.post("/api/replay/{key}")
def replay(key: str, u=Depends(admin)):
    return engine.replay(u, key)


@app.post("/api/{op}/{key}")
def change(
    op: str, key: str, u=Depends(admin), x_policy_snapshot: str | None = Header(None)
):
    db.require(op in ("review", "publish", "withdraw"), "未知操作", 404)
    return govern.change(key, op, u, x_policy_snapshot)


app.mount("/", StaticFiles(directory="app/static", html=True))
