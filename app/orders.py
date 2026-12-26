"""Isolated read-only business adapter. No live commerce APIs or mutation methods."""

import re

from . import store as db
from .data import ORDERS


def resolve(user, code):
    order = ORDERS.get(code)
    db.require(db.allowed(user, order))
    return order.copy()


def tracking_fields(q):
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
