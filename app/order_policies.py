"""Read two orders against one policy snapshot, outside chat and generation."""

from datetime import date
from difflib import SequenceMatcher

from . import orders
from . import store as db
from .data import TODAY
from .coverage import return_window
from .govern import TOPICS, safe


def summarize(order, docs, topic):
    result = dict(
        order={
            k: order[k]
            for k in ("id", "shop", "cat", "item", "size", "bought", "received")
        }
    )
    candidates = [p for p in docs if p["topic"] == topic and db.applicable(p, order)]
    if len(candidates) != 1:
        return dict(result, state="conflict" if candidates else "missing")
    policy = candidates[0]
    if not safe(policy["body"]):
        return dict(result, state="blocked")
    result.update(
        state="ok",
        basis_date=order[policy["basis"]],
        policy={
            k: policy[k]
            for k in (
                "id",
                "title",
                "version",
                "source",
                "basis",
                "start",
                "end",
                "body",
            )
        },
        parts=[{"text": policy["body"], "changed": False}],
    )
    if topic == "return":
        result["return_window"] = return_window(order, policy)
    return result


def differences(sides):
    if any(side["state"] != "ok" for side in sides):
        return "incomplete"
    first, second = (side["policy"] for side in sides)
    if first["id"] == second["id"]:
        return "same_policy"
    if first["body"] == second["body"]:
        return "same_text"
    # Bound the character comparison. Long documents retain their original text.
    if max(len(p["body"]) for p in (first, second)) <= 600:
        for side in sides:
            side["parts"] = []
        matcher = SequenceMatcher(None, first["body"], second["body"], autojunk=False)
        for op, a, b, c, d in matcher.get_opcodes():
            for side, lo, hi in ((sides[0], a, b), (sides[1], c, d)):
                if lo != hi:
                    side["parts"].append(
                        dict(text=side["policy"]["body"][lo:hi], changed=op != "equal")
                    )
    return "different"


def deadline_difference(sides):
    """Signed calendar-day differences, first order minus second."""
    first, second = (side["return_window"] for side in sides)

    def gap(key):
        return (date.fromisoformat(first[key]) - date.fromisoformat(second[key])).days

    return dict(
        received_days=gap("received"),
        term_days=first["days"] - second["days"],
        deadline_days=gap("deadline"),
    )


def compare(u, left, right, topic):
    db.require(topic in TOPICS and left != right, "请选两笔不同的订单及有效主题", 422)
    pair = [dict(orders.resolve(u, key), applied=TODAY) for key in (left, right)]

    def select():
        return [
            p
            for p in db.rows(db.policies)
            if p["topic"] == topic and any(db.applicable(p, order) for order in pair)
        ]

    docs = select()
    sides = [summarize(order, docs, topic) for order in pair]
    comparison = differences(sides)
    # A permission or policy change during rendering invalidates the whole comparison.
    current = db.identity(u["id"])
    db.require(all(db.allowed(current, order) for order in pair))
    db.require(docs == select(), "政策已更新，请重新对照", 409)
    db.require(
        pair == [dict(orders.resolve(current, key), applied=TODAY) for key in (left, right)],
        "订单已更新，请重新对照",
        409,
    )
    result = dict(
        topic=topic,
        title=TOPICS[topic],
        as_of=TODAY,
        comparison=comparison,
        sides=sides,
    )
    if topic == "return" and comparison != "incomplete":
        result["deadline_difference"] = deadline_difference(sides)
    return result
