"""A read-only handoff sheet, rebuilt from a manual answer for its original login."""

from . import defects, orders
from . import store as db
from .data import CATS, ORDERS, SHOPS
from .govern import TOPICS

INSTRUCTIONS = {
    defects.REASON: "核对商品全景、异常部位近照和包装照片。质量原因未核实前，不认定责任或承诺运费。",
    orders.WRONG_GOODS: "比对原订单规格、商品标签和仓库出库明细。核实前不认定责任或承诺运费。",
    orders.DELIVERY_DISPUTE: "向承运方调取签收凭证，核对投递位置、代收人和柜机取件记录。核实前不承诺退款或赔付。",
    "商品状态待核实": "核对拆封、穿洗和吊牌状态，必要时索取商品照片。",
    "模拟订单系统未查到进度": "向订单系统核实处理记录和更新时间，不推断进度。",
    "有效政策冲突": "请运营确认适用版本及例外条件，暂缓作出承诺。",
    "缺少适用条款": "请运营补查适用日期、规格及当前有效版本。",
    "前五条证据不足": "按主题查阅完整条款，核实是否遗漏例外条件。",
    "需要核实诉求或人工处理": "确认具体诉求和商品情况，涉及退款或赔付时转专员处理。",
}


def known(filters, oid):
    fields = ("shop", "cat", "size")
    if oid:
        fields += ("item", "bought", "received", "id")
    return {k: filters[k] for k in fields if k in filters}


def build(key, user, login_scope):
    with db.engine.connect() as conn:
        record = db.get(conn, db.audit, key) or {}
    trace = record.get("trace", {})
    filters = trace.get("filters")
    db.require(
        record.get("user") == user["id"]
        and record.get("handoff_scope") == db.digest([login_scope, key])
        and trace.get("route") == "人工"
        and db.allowed(user, filters),
        "交接记录不可用",
        404,
    )
    oid = trace["order"]
    facts = known(filters, oid)
    if oid:
        current = ORDERS.get(oid)
        db.require(
            current and known(current, oid) == facts,
            "订单信息已变化，请重新提问",
            409,
        )
    reason = trace.get("reason", "")
    topics = dict(TOPICS, tracking="订单进度", delivery_dispute="签收异常", wrong_goods="错发核查", quality_check="质量核查")
    subject = "、".join(topics[t] for t in trace["topics"] if t in topics)
    ids = trace.get("verified", [])
    instructions = INSTRUCTIONS.get(
        reason, "请人工查阅有效条款并核实依据，暂缓作出承诺。"
    )
    lines = [
        f"青禾 · 人工交接单　{key}",
        f"范围　{SHOPS[facts['shop']]} · {CATS[facts['cat']]}",
        "咨询主题　" + (subject or "待核实"),
        "关联订单　" + (oid or "未关联"),
    ]
    if oid:
        lines.extend(
            [
                f"商品　{facts['item']} · {facts['size']}",
                f"购买日　{facts['bought']}　签收日　{facts['received']}",
            ]
        )
    else:
        lines.append("请补充订单号，再确认日期和规格。")
    if reason == defects.REASON:
        labels = defects.checks(trace["question"])
        db.require(oid and labels and defects.compatible(labels, facts["cat"]), "请重新核对商品", 409)
        lines.append("待核实部位　" + "、".join(labels))
    if reason == orders.WRONG_GOODS:
        report = orders.fulfillment_report(trace["question"], facts["size"])
        db.require(oid and report and not report["conflict"], "请重新核对实收情况", 409)
        if report["received"]:
            lines.append("买家描述（未核实）　收到" + report["received"])
        else:
            lines.append("待补充　实收商品和标签规格")
    if reason == "商品状态待核实":
        from .engine import condition_checks

        checks = condition_checks(trace.get("question", ""))
        if checks:
            lines.append("优先核实　" + "、".join(checks))
        if "replace" in trace["topics"]:
            instructions = "核对商品照片、原规格和目标尺码，再向仓库确认库存。"
    lines.extend(
        [
            "可核对条款　" + ("、".join(ids) or "暂无"),
            "转交原因　" + (reason if reason in INSTRUCTIONS else "依据不足或状态变化"),
            "下一步　" + instructions,
        ]
    )
    # Never reissue an old reference after a withdrawal or a change in eligibility.
    current = db.identity(user["id"])
    db.require(db.allowed(current, filters), "交接记录不可用", 404)
    if reason == orders.DELIVERY_DISPUTE:
        status = orders.resolve(current, oid).get("shipping")
        db.require(
            record.get("delivery_snapshot") == db.digest([oid, status]),
            "物流记录已更新，请重新核实签收情况",
            409,
        )
        lines.insert(3, "优先核实　签收凭证、投递位置和代收情况")
    if reason == "模拟订单系统未查到进度":
        # A handoff is valid only while the selected status is still absent.
        # Reuse the read-only adapter without replaying a conversation.
        fields = orders.tracking_fields(trace["question"])
        db.require(oid and len(fields) == 1, "无法核对进度，请重新查询", 409)
        focus = {"refund": "退款进度", "shipping": "物流进度"}[fields[0]]
        db.require(
            not orders.progress(current, oid, focus),
            f"{focus}已有记录，请重新查询后再决定是否转交",
            409,
        )
        lines.insert(3, "待查进度　" + focus)
    if "snapshot" in trace:
        docs = [
            p for p in db.snapshot(current, filters) if p["topic"] in trace["topics"]
        ]
        db.require(
            db.digest(docs) == record.get("handoff_policies")
            and set(ids) <= {p["id"] for p in docs},
            "适用政策已变化，请重新提问后生成交接单",
            409,
        )
    else:
        db.require(not ids, "条款依据无法核对，请重新提问", 409)
    return dict(text="\n".join(lines), policies=ids)
