"""Isolated read-only business adapter. No live commerce APIs or mutation methods."""

import re

from . import store as db
from .data import ORDERS


def resolve(user, code):
    order = ORDERS.get(code)
    db.require(db.allowed(user, order))
    return order.copy()


BOTH = re.compile(
    r"(?:退款\s*(?:和|跟|与|及|、)\s*(?:物流|快递)|(?:物流|快递)\s*(?:和|跟|与|及|、)\s*退款)"
    r"\s*(?:的|分别|都)?\s*(?:进度|状态|到哪了|到哪儿了)"
)
TRACKING_OPTIONS = ("退款进度", "物流进度")


def tracking_choice(q, pending):
    """A short reply consumes one clarification. No status values are cached."""
    if pending == "tracking":
        choice = re.fullmatch(
            r"(?:先)?(?:查询|查|看)?(退款|物流|快递)(?:进度|状态)?[。？！?! ]*", q
        )
        if choice:
            index = 0 if choice[1] == "退款" else 1
            return TRACKING_OPTIONS[index], TRACKING_OPTIONS[1 - index]
    elif pending in TRACKING_OPTIONS and re.fullmatch(
        r"(?:那|再看)?另(?:一)?(?:个|项)(?:呢|怎么样)?[。？！?! ]*", q
    ):
        return pending, ""
    return None


def tracking_fields(q):
    if BOTH.search(q):
        return ["refund", "shipping"]
    fields = []
    if re.search(
        r"(?:我的|我这|这单|这笔).{0,8}(?:退款|钱).{0,10}(?:到账|到哪|退回)|退款.{0,6}(?:还没|没到|已到)"
        r"|到账了|到账没|退款到哪|退到卡|退款状态|退款进度|退到哪|钱退了",
        q,
    ):
        fields.append("refund")
    if re.search(
        "包裹到哪|快递到哪|物流在哪|到货了吗|签收了吗|物流到|物流信息|发了没|发货了没|发货了吗|物流进度|快递在哪",
        q,
    ):
        fields.append("shipping")
    if not fields and "到哪了" in q:
        fields.append("refund" if "退款" in q else "shipping")
    return fields


def progress(user, code, question):
    order = resolve(user, code)
    fields = tracking_fields(question)
    return order[fields[0]] if len(fields) == 1 else None
