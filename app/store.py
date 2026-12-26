import hashlib
import json
import os
import time
from pathlib import Path

import sqlalchemy as sa
from fastapi import HTTPException

from .data import USERS, seed

Path(".local").mkdir(exist_ok=True)
url = os.getenv("QH_DB", "sqlite:///.local/demo.db")
engine = sa.create_engine(url, pool_pre_ping=True)
meta = sa.MetaData()


def table(name):
    return sa.Table(
        name,
        meta,
        sa.Column("id", sa.String(110), primary_key=True),
        sa.Column("data", sa.JSON, nullable=False),
    )


policies = table("policies")
users = table("permissions")
jobs = table("outbox")
audit = table("audit")


def put(c, t, k, v):
    c.execute(t.insert().values(id=k, data=v))


def update(c, t, k, v):
    c.execute(t.update().where(t.c.id == k).values(data=v))


def get(c, t, k, lock=False):
    s = sa.select(t.c.data).where(t.c.id == k)
    return c.scalar(s.with_for_update() if lock else s)


def rows(t, c=None):
    if c is None:
        with engine.connect() as db:
            return rows(t, db)
    return list(c.scalars(sa.select(t.c.data).order_by(t.c.id)))


def digest(o):
    return hashlib.sha256(
        json.dumps(o, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def job(c, p):
    k = p["id"] + ":" + p["status"]
    put(
        c,
        jobs,
        k,
        dict(id=k, target=p["id"], state="pending", attempts=0, at=time.time()),
    )


def init():
    meta.create_all(engine)
    with engine.begin() as c:
        if not rows(users, c):
            for k, (name, scopes) in USERS.items():
                put(c, users, k, dict(id=k, name=name, scopes=scopes, ops=k == "ops"))
            for p in seed():
                put(c, policies, p["id"], p)
                job(c, p)


def require(ok, message="超出当前身份的授权范围", code=403):
    if not ok:
        raise HTTPException(code, message)


def identity(k):
    with engine.connect() as c:
        u = get(c, users, k)
    require(u)
    return u


def allowed(u, p):
    return p and p["shop"] + "/" + p["cat"] in u["scopes"]


def applicable(p, o):
    d = o.get(p["basis"])
    return (
        p["status"] == "live"
        and p["shop"] == o["shop"]
        and p["cat"] == o["cat"]
        and (not p["size"] or p["size"] == o["size"])
        and d
        and p["start"] <= d
        and (not p["end"] or d < p["end"])
    )


def snapshot(u, o):
    require(allowed(u, o))
    return [p for p in rows(policies) if applicable(p, o)]


class Cache:
    def __init__(self):
        self.local = {}
        self.redis = None
        if os.getenv("QH_REDIS"):
            import redis

            self.redis = redis.from_url(
                os.environ["QH_REDIS"], socket_timeout=2, socket_connect_timeout=2
            )

    def read(self, key):
        if self.redis:
            value = self.redis.get("qh:" + key)
            try:
                return json.loads(value) if value else None
            except (ValueError, RecursionError):
                # A bad entry cannot establish identity or supply an answer.
                return None
        until, v = self.local.get(key, (0, None))
        return v if until > time.time() else None

    def set(self, key, v, ttl=600):
        if self.redis:
            self.redis.setex("qh:" + key, ttl, json.dumps(v))
        else:
            self.local[key] = (time.time() + ttl, v)

    def expire_answers(self):
        if self.redis:
            for k in self.redis.scan_iter("qh:answer:*"):
                self.redis.unlink(k)
        else:
            self.local = {
                k: v for k, v in self.local.items() if not k.startswith("answer:")
            }


cache = Cache()


def recent_traces(u, limit=25):
    """Filter before limiting. Admin actions and other operators share this table."""
    data = audit.c.data
    filters = data["trace"]["filters"]
    scopes = []
    for scope in u["scopes"]:
        shop, cat = scope.split("/")
        scopes.append(
            sa.and_(
                filters["shop"].as_string() == shop,
                filters["cat"].as_string() == cat,
            )
        )
    if not scopes:
        return []
    query = (
        sa.select(data)
        .where(data["user"].as_string() == u["id"], sa.or_(*scopes))
        .order_by(
            sa.cast(data["ts"].as_string(), sa.Numeric(24, 6)).desc(),
            audit.c.id.desc(),
        )
        .limit(limit)
    )
    with engine.connect() as c:
        rows = c.scalars(query)
        return [
            row["trace"]
            for row in rows
            if row["user"] == u["id"] and allowed(u, row["trace"]["filters"])
        ]
