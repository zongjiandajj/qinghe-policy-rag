"""Isolated read-only business adapter. No live commerce APIs or mutation methods."""

from . import store as db
from .data import ORDERS


def resolve(user, code):
    order = ORDERS.get(code)
    db.require(db.allowed(user, order))
    return order.copy()


def progress(user, code, question):
    order = resolve(user, code)
    field = "refund" if "退" in question or "到账" in question else "shipping"
    return order[field]
