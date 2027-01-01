"""Isolated read-only business adapter. No live commerce APIs or mutation methods."""

import re

from . import store as db
from .data import ORDERS


def resolve(user, code):
    order = ORDERS.get(code)
    db.require(db.allowed(user, order))
    return order.copy()


TRACKING_OPTIONS = ("退款进度", "物流进度")
CONTINUE = re.compile(r"(?:那|再看)?另(?:一)?(?:个|项)(?:呢|怎么样)?[。？！?! ]*")
# Only remove a complete, standalone progress question at one edge. In
# particular, never drop a fragment that might describe the item itself.
# Match colloquial status checks as complete clauses. For example, the 没 in
# “发货了没法改地址吗” belongs to 没法, not a request for order progress.
PREFIX = r"(?:还有)?(?:我想)?(?:同时)?(?:请问|请|帮我|能否|能)?(?:查询|查下|查一下|查|看下|看)?(?:我的|我这|这单|这笔|的)?"
CHECKED = r"(?:了(?:吗|么|没|没有)|没|没有)"
REFUND_STATUS = re.compile(
    rf"{PREFIX}(?:(?:申请的)?退款(?:进度|状态|进展|到哪了|"
    rf"(?:审核通过|成功|处理完|到[账帐]){CHECKED})|"
    rf"(?:是否|有没有)(?:已经|已)?退款|钱退(?:到(?:银行)?卡|回来){CHECKED})"
    r"(?:怎么样|呢)?"
)
SHIPPING_STATUS = re.compile(
    rf"{PREFIX}(?:(?:物流|快递|包裹|配送)(?:现在)?(?:进度|状态|进展|在哪|到哪(?:里|儿)?了|"
    rf"(?:送到|签收){CHECKED})|有没有发货|(?:货发出来|发货|签收){CHECKED})"
    r"(?:怎么样|呢)?"
)
JOIN = r"\s*(?:和|跟|与|及|、|还有)\s*"
PARCEL = r"(?:物流|快递|包裹|配送)"
BOTH = re.compile(
    rf"{PREFIX}(?:退款{JOIN}{PARCEL}|{PARCEL}{JOIN}退款)"
    r"\s*(?:的|分别|都)?\s*(?:进度|状态|进展|到哪了|到哪儿了)(?:怎么样|呢)?"
    rf"|{REFUND_STATUS.pattern}{JOIN}{SHIPPING_STATUS.pattern}"
    rf"|{SHIPPING_STATUS.pattern}{JOIN}{REFUND_STATUS.pattern}"
)
STATUS_CLAUSE = re.compile(
    rf"(?:{BOTH.pattern}|{REFUND_STATUS.pattern}|{SHIPPING_STATUS.pattern})"
)
CLAUSE = re.compile(r"[^，,。；;！？?!\n]+")
REFUND_TIME = re.compile(
    r"(?:退款|钱|款项)[^，,。；;！？?!\n]{0,14}(?:多久|几天|多长时间|几个工作日|(?:一般|通常)什么时候|多少天)"
    r"[^，,。；;！？?!\n]{0,10}(?:到[账帐]|退回(?!商品|货物|包裹)|退到(?:银行)?卡|回到卡)"
)
ORDER_ID = re.compile(r"(?<![A-Z0-9])[AB][0-9]{3,}(?![A-Z0-9])", re.I | re.ASCII)
# Strip labels together with validated IDs for intent matching only. Do
# not eat a comma, line break, or an intervening request between orders.
LABEL = r"(?:订单(?:编号|号)?[为是:： \t]*)?"
MENTION = rf"{LABEL}{ORDER_ID.pattern}"
SELECTOR = re.compile(rf"{MENTION}[呢吗？? ]*", ORDER_ID.flags)
ORDER_GROUP = re.compile(
    rf"{MENTION}(?:[ \t]*[和跟与及、][ \t]*{MENTION})*[ \t]*的?[ \t]*",
    ORDER_ID.flags,
)


def without_orders(text):
    return ORDER_GROUP.sub("", text).strip()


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
    text = without_orders(question).strip(" ，,。；;！？?!\n")
    # Consume only complete status clauses at the edges. Keep punctuation
    # and item condition statements inside the remaining question intact.
    clauses = list(CLAUSE.finditer(text))
    lo, hi = 0, len(clauses)
    while lo < hi and STATUS_CLAUSE.fullmatch(clauses[lo][0].strip()):
        lo += 1
    while lo < hi and STATUS_CLAUSE.fullmatch(clauses[hi - 1][0].strip()):
        hi -= 1
    if lo == hi or (lo == 0 and hi == len(clauses)):
        return ""
    return text[clauses[lo].start() : clauses[hi - 1].end()].strip()


def tracking_choice(q, pending):
    """Only consume a complete choice for this clarification, not a new request."""
    if pending not in ("tracking", *TRACKING_OPTIONS):
        return None
    if pending in TRACKING_OPTIONS and CONTINUE.fullmatch(q):
        return pending, ""
    request = re.sub(r"^(?:先|再)", "", q.rstrip("。？！?! ")).strip()
    # A bare topic chooses from the initial menu only. After that, require
    # the continuation cue or an explicit request for the remaining status.
    menu = pending == "tracking"
    index = None
    if REFUND_STATUS.fullmatch(request) or (
        menu and re.fullmatch(r"(?:查询|查|看)?退款", request)
    ):
        index = 0
    elif SHIPPING_STATUS.fullmatch(request) or (
        menu and re.fullmatch(rf"(?:查询|查|看)?{PARCEL}", request)
    ):
        index = 1
    if index is None:
        return None
    selected = TRACKING_OPTIONS[index]
    if pending == "tracking":
        return selected, TRACKING_OPTIONS[1 - index]
    return (selected, "") if selected == pending else None


def tracking_fields(q):
    fields = set()
    for part in CLAUSE.findall(without_orders(q)):
        part = part.strip()
        if BOTH.fullmatch(part):
            return ["refund", "shipping"]
        if REFUND_STATUS.fullmatch(part) or (
            (not REFUND_TIME.search(part) or "还要" in part or "还需" in part)
            and re.search(
                r"(?:我的|我这|这单|这笔).{0,8}(?:退款|钱).{0,10}(?:到账|到哪|退回)|退款.{0,6}(?:还没|没到|已到)"
                r"|到账了|到账没|退款到哪|退到卡|退款状态|退款进度|退到哪|钱退了",
                part,
            )
        ):
            fields.add("refund")
        if SHIPPING_STATUS.fullmatch(part) or re.search(
            r"包裹到哪|快递到哪|物流在哪|到货了吗|签收了吗|物流到|物流信息|发了没(?!法)|发货了没(?!法)|发货了吗|物流进度|快递在哪",
            part,
        ):
            fields.add("shipping")
    if not fields and "到哪了" in q:
        fields.add("refund" if "退款" in q else "shipping")
    return [key for key in ("refund", "shipping") if key in fields]


def progress(user, code, question):
    order = resolve(user, code)
    fields = tracking_fields(question)
    return order[fields[0]] if len(fields) == 1 else None


def related_lookup(route, question, refs):
    """Suggest a fixed, independent query. Never read status or policy here."""
    if route == "订单":
        fields = tracking_fields(question)
        if fields == ["refund"]:
            return {"label": "查看一般退款时效", "query": "退款一般多久到账"}
        if fields == ["shipping"]:
            return {"label": "查看一般发货时效", "query": "多久发货"}
    if route in {"FAQ", "缓存", "RAG"} and len(refs) == 1:
        if refs[0]["topic"] == "refund":
            return {"label": "核对本单退款进度", "query": "退款进度"}
        if refs[0]["topic"] == "dispatch":
            return {"label": "核对本单物流进度", "query": "物流进度"}
    return None


def progress_by_order(question, codes):
    """Accept a list only if every clause binds one distinct ID to one lookup."""
    plan = {}
    for clause in CLAUSE.findall(question):
        if not clause.strip():
            continue
        ids = ORDER_ID.findall(clause)
        if len(ids) != 1 or ids[0] in plan:
            return {}
        request = without_orders(clause)
        if REFUND_STATUS.fullmatch(request):
            plan[ids[0]] = TRACKING_OPTIONS[0]
        elif SHIPPING_STATUS.fullmatch(request):
            plan[ids[0]] = TRACKING_OPTIONS[1]
        else:
            return {}
    return plan if list(plan) == codes and len(plan) > 1 else {}


def separate_requests(question):
    """A status phrase between IDs cannot be shared by all listed orders."""
    parts = re.split(MENTION, question, flags=ORDER_ID.flags)
    between = [part.strip(" ，,。;；！？?!和跟与及、的") for part in parts[1:-1]]
    return any(tracking_fields(part) for part in between) or (
        bool(tracking_fields(question)) and any(between)
    )


DELIVERY_DISPUTE = "签收与实收情况待核实"
DELIVERED = re.compile(
    r"(?:显示|记录为|提示|标记为)(?:已经?|成功)?(?:签收|送达|投递)"
    r"|已(?:经)?(?:签收|送达|投递)|签收了"
)
PARCEL_OBJECT = r"(?:货物?|快递|商品|包裹|东西|件)(?!物|款|号|单|员|照片|图片|通知|短信|凭证|信息)"
NOT_RECEIVED = r"(?:没(?:有)?|未)(?:收到|拿到|取到)"
MISSING_PARCEL = re.compile(
    r"(?:本人|我)(?:并)?(?:未|没有|没)签收"
    rf"|{NOT_RECEIVED}(?:{PARCEL_OBJECT}|(?=$|[，,。!！；;？?\n]|怎么|能否|为什么))"
)
NON_PARCEL = re.compile(
    r"(?:优惠券|退款|发票|赠品|取件码|短信|款项|钱|货款)[，,]?(?:我|本人)?"
    r"(?:到现在|一直|至今|现在)?(?:也|都)?还?$"
)
FOUND_PARCEL = re.compile(
    rf"(?:(?:找到|拿到|收到|取到)了?{PARCEL_OBJECT}"
    rf"|{PARCEL_OBJECT}(?:我)?(?:已|已经|刚刚|刚才)?(?:找到|拿到|收到|取到)了)"
    r"(?:了)?(?:[。！!，,；;]|$)"
)
UNCONFIRMED_RECEIPT = re.compile(
    r"没|未|不|如果|要是|假如|万一|是否|可能|说|听说|问|等到|希望|据称|声称"
)


def disputed_delivery(q):
    """Use the last concrete parcel report, without assuming payment is delivery."""
    q = re.sub(r"[ \t]+", "", q)
    if not DELIVERED.search(q):
        return False
    start = None
    for claim in MISSING_PARCEL.finditer(q):
        # An omitted object can refer to a refund, invoice or pickup code.
        if re.fullmatch(NOT_RECEIVED, claim[0]) and NON_PARCEL.search(q[:claim.start()]):
            continue
        if re.search(r"(?:不是|并非|从没说|没说)$", q[:claim.start()]):
            continue
        start = claim.end()
    if start is None:
        return False
    for found in FOUND_PARCEL.finditer(q, start):
        prefix = re.split(r"[，,。!！；;？?\n]", q[:found.start()])[-1]
        if not UNCONFIRMED_RECEIPT.search(prefix):
            return False
    return True


WRONG_GOODS = "实收商品与订单待核对"
ORDERED_SIZE = re.compile(r"(?:买|拍|订|下单)(?:了|的)?(?:是)?(大号|小号|标准装)")
RECEIVED_SIZE = re.compile(
    r"(?:收到|拿到|发来|寄来)(?:了|的)?(?:却|也)?(?:是)?(大号|小号|标准装)"
    r"(?!会|的话|的通知)"
)
WRONG_ITEM = re.compile(
    r"(?:发|寄|送)错了?(?:货|商品|尺码|款式|规格)"
    r"|(?:货|商品|尺码|款式|规格)(?:给我)?(?:发|寄|送)错了?"
)
NOT_REPORTED = re.compile(
    r"如果|假如|万一|要是|担心|害怕|假设|以防|千万别|会不会|不要|避免|能不能|不希望"
    r"|(?:没(?:有)?|不是|并非|别|想|希望|未|不想|还没|不会|要求|可以)(?:给我|你们|商家|把)?(?:商品|货|尺码|规格)?$"
)


def fulfillment_report(q, size):
    """Only literal observations may become a (still unverified) handoff fact."""
    expected, received = set(), set()
    reported = False
    for part in CLAUSE.findall(without_orders(q)):
        for pattern, group in (
            (ORDERED_SIZE, expected),
            (RECEIVED_SIZE, received),
            (WRONG_ITEM, None),
        ):
            for match in pattern.finditer(part):
                if NOT_REPORTED.search(part[:match.start()].rstrip()):
                    continue
                if group is None:
                    reported = True
                else:
                    group.add(match[1])
    if not reported and not (
        received and (not size or received != {size} or expected - {size})
    ):
        return None
    return dict(
        conflict=bool(size and expected - {size}) or len(received) > 1,
        received=next(iter(received)) if len(received) == 1 else "",
    )
