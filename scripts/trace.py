"""Capture only the two specified synthetic requests with no login credentials."""

import json
import uuid
from pathlib import Path

import httpx

from app import store as db

c = httpx.Client(base_url="http://127.0.0.1:18762", timeout=60, trust_env=False)
c.headers["authorization"] = c.post("/api/login/ops").raise_for_status().json()["token"]
sid = uuid.uuid4().hex
out = []
for q in ["这单拆封了还能退吗？", "A101"]:
    r = (
        c.post("/api/ask", json=dict(q=q, session=sid, fresh=True))
        .raise_for_status()
        .json()
    )
    with db.engine.connect() as conn:
        audit = db.get(conn, db.audit, r["id"])
        assert audit["trace"] == r["trace"]
    out.append(dict(input=q, response=r, audit=audit))
    print(r["route"], r["text"], r["id"])
assert r["route"] == "RAG" and r["trace"]["calls"] == dict(vector=3, cross=1, model=0)
ref = r["refs"][0]["id"]
with db.engine.connect() as conn:
    policy = db.get(conn, db.policies, ref)
    job = db.get(conn, db.jobs, ref + ":live")
assert policy == c.get("/api/source/" + ref).raise_for_status().json()
Path("docs/results").mkdir(exist_ok=True)
Path("docs/results/request.json").write_text(
    json.dumps(dict(turns=out, policy=policy, job=job), ensure_ascii=False, indent=2)
    + "\n"
)
