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
CONTINUE = re.compile(r"(?:那|再看)?另(?:一)?(?:个|项)(?:呢|怎么样)?[。？！?! ]*")
# Only remove a complete, standalone progress question at one edge. In
# particular, never drop a fragment that might describe the item itself.
STATUS_CLAUSE = re.compile(
    r"(?:请问|请|帮我)?(?:查询|查下|查一下|查|看下|看)?(?:我的|这单|这笔)?"
    rf"(?:{BOTH.pattern}|退款(?:进度|状态|到账了吗|到账没|到哪了)|物流(?:进度|在哪|到哪了)|"
    r"(?:快递|包裹)到哪了|快递在哪|发货了吗|签收了吗)"
)
ORDER_ID = re.compile(r"(?<![A-Z0-9])[AB][0-9]{3,}(?![A-Z0-9])", re.I | re.ASCII)
# Only fold the width of characters inside a recognized order number. Do not
# normalize unrelated words, names or punctuation in the original utterance.
WIDTH = str.maketrans({i + 0xFEE0: i for i in range(33, 127)})
REFERENCE = re.compile(
    r"(?<![A-Z0-9])(?:[AB][ \t-]*[0-9](?=[0-9]|[OI][0-9])|(?:[A-Z]|[AB]{2})[ \t-]*[0-9]{3})[A-Z0-9_-]*"
    r"|(?:订单号|订单编号)[为是: ]*(?P<named>[A-Z0-9_-]+)",
    re.I | re.ASCII,
)


CONTACT = re.compile(r"(?:微信号?|邮箱|联系号|账号|货号|型号|款号|编码)[为是: ]*$")


def references(question):
    """Return the canonical question, complete IDs, and any incomplete selector."""
    codes, parts = [], []
    invalid, start = False, 0
    folded = question.translate(WIDTH)
    for match in REFERENCE.finditer(folded):
        if CONTACT.search(folded[: match.start()]) or folded[match.end() :].startswith(
            "@"
        ):
            continue
        left, right = match.span("named" if match["named"] else 0)
        token = folded[left:right].upper()
        if not ORDER_ID.fullmatch(token):
            invalid = True
            continue
        codes.append(token)
        parts.extend([question[start:left], token])
        start = right
    return "".join([*parts, question[start:]]), codes, invalid


def separate_progress(question):
    text = ORDER_ID.sub("", question).strip(" ，,。；;！？?!\n")
    # Consume only complete status clauses at the edges. Keep punctuation
    # and item condition statements inside the remaining question intact.
    clauses = list(re.finditer(r"[^，,。；;！？?!\n]+", text))
    lo, hi = 0, len(clauses)
    while lo < hi and STATUS_CLAUSE.fullmatch(clauses[lo][0].strip()):
        lo += 1
    while lo < hi and STATUS_CLAUSE.fullmatch(clauses[hi - 1][0].strip()):
        hi -= 1
    if lo == hi or (lo == 0 and hi == len(clauses)):
        return ""
    return text[clauses[lo].start() : clauses[hi - 1].end()].strip()


def tracking_choice(q, pending):
    """A short reply consumes one clarification. No status values are cached."""
    if pending == "tracking":
        choice = re.fullmatch(
            r"(?:先)?(?:查询|查|看)?(退款|物流|快递)(?:进度|状态)?[。？！?! ]*", q
        )
        if choice:
            index = 0 if choice[1] == "退款" else 1
            return TRACKING_OPTIONS[index], TRACKING_OPTIONS[1 - index]
    elif pending in TRACKING_OPTIONS and (q == pending or CONTINUE.fullmatch(q)):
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
