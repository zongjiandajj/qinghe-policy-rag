"""Same question and policy snapshot for both sides of the operator comparison."""

import os

from . import engine, orders, search
from . import store as db
from .data import ORDERS, TODAY, seed
from .eval import CASES, gold, rank_snapshot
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


def benchmark(q, order, docs):
    """Only score exact examples when all applicable policy versions still match."""
    for split, _, question, oid, codes in CASES:
        if (q, order["id"]) != (question, oid):
            continue
        expected = {p["id"]: p for p in seed() if db.applicable(p, order)}
        if expected != {p["id"]: p for p in docs}:
            return None
        return {"split": split, "target": sorted(gold(oid, codes))}
    return None


def compare(u, request):
    from .privacy import mask_contacts

    q = mask_contacts(request.q.strip())
    db.require(q, "请输入对照问题", 422)
    db.require(db.allowed(u, ORDERS.get(request.order)))
    q, codes, invalid = orders.references(q)
    db.require(
        not invalid and all(code == request.order for code in codes),
        "请核对问题中的订单号，须与所选订单一致",
        422,
    )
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
    # Attach the label after both rankings, never as a search input.
    reference = benchmark(q, order, docs)
    if reference:
        for trace in traces:
            trace["benchmark"] = reference
    current = db.identity(u["id"])
    db.require(current["ops"] and db.allowed(current, order))
    db.require(docs == db.snapshot(current, order), "对照期间政策变化", 409)
    return traces
