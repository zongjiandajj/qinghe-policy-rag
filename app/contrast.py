"""Same question and policy snapshot for both sides of the operator comparison."""

import os

from . import engine, search
from . import store as db
from .data import ORDERS, TODAY
from .eval import rank_snapshot
from .govern import safe


def candidates(trace, docs):
    # First occurrence of a parent is its highest ranked matching chunk.
    index = {p["id"]: p for p in docs}
    found = set()
    output = []
    for key, score in trace.get("lexical", trace.get("rerank", [])):
        parent = key.partition("#")[0]
        if parent in found or parent not in index:
            continue
        doc = index[parent]
        chunk = search.chunks(doc).get(key)
        if chunk is None:
            continue
        found.add(parent)
        output.append(
            {
                "id": parent,
                "chunk": key,
                "score": score,
                "title": doc["title"],
                "text": chunk if safe(doc["body"]) else None,
            }
        )
        if len(output) == 5:
            break
    return output


def compare(u, request):
    q = request.q.strip()
    db.require(q, "请输入对照问题", 422)
    db.require(db.allowed(u, ORDERS.get(request.order)))
    order = dict(ORDERS[request.order], applied=TODAY)
    docs = db.snapshot(u, order)
    use_vector = os.getenv("QH_MODE") == "BGE-M3"
    modes = ("dense", "hybrid") if use_vector else ("literal", "expanded")
    weight = float(os.getenv("QH_WEIGHT", ".6")) if use_vector else 0.6
    traces = []
    for mode in modes:
        hints = engine.topics(q) if mode == "expanded" else []
        trace = rank_snapshot(q, order, docs, mode, weight, hints)
        trace["candidates"] = candidates(trace, docs)
        trace["snapshot"] = db.digest(docs)
        traces.append(trace)
    current = db.identity(u["id"])
    db.require(current["ops"] and db.allowed(current, order))
    db.require(docs == db.snapshot(current, order), "对照期间政策变化", 409)
    return traces
