"""Re-open a verified citation in the context of the answer that named it."""

from . import store as db
from .data import ORDERS

PUBLIC = ("id", "title", "version", "body", "parts", "source", "basis", "start", "end")


def stamp(docs):
    # A scheduled successor can shorten the current interval without changing
    # coverage of an earlier order. snapshot() checks the interval on every read.
    fields = (*PUBLIC, "shop", "cat", "topic", "size", "days", "allow")
    return db.digest([{k: p.get(k) for k in fields if k != "end"} for p in docs])


def read(answer, key, user, login_scope):
    from .handoff import known

    with db.engine.connect() as conn:
        record = db.get(conn, db.audit, answer) or {}
    trace = record.get("trace", {})
    filters = trace.get("filters")
    db.require(
        record.get("user") == user["id"]
        and record.get("citation_scope") == db.digest([login_scope, answer])
        and key in trace.get("verified", [])
        and db.allowed(user, filters),
        "原回答引用不可用，请重新提问",
        404,
    )
    oid = trace["order"]
    if oid:
        order = ORDERS.get(oid)
        db.require(
            order and known(order, oid) == known(filters, oid),
            "订单信息已变化，请重新提问",
            409,
        )
    current = db.identity(user["id"])
    db.require(db.allowed(current, filters), "原回答引用不可用，请重新提问", 404)
    docs = [p for p in db.snapshot(current, filters) if p["topic"] in trace["topics"]]
    policy = next((p for p in docs if p["id"] == key), None)
    db.require(
        policy and stamp(docs) == record.get("citation_policies"),
        "原回答的适用政策已变化，请重新提问",
        409,
    )
    return {
        "policy": {k: policy[k] for k in PUBLIC if k in policy},
        "order": oid,
        "shop": filters["shop"],
        "cat": filters["cat"],
        "date": filters[policy["basis"]],
    }
