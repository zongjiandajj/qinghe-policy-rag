"""Authored multi-turn API contract. Only the request is sent to the service."""

import re
import unicodedata
from collections import Counter

A_RETURN = "A-WEAR-01-v2"
B_RETURN = "B-WEAR-01-v1"
A_SWAP = "A-WEAR-06-v1"


def step(
    q,
    order,
    route,
    contains,
    *,
    resolved=None,
    ref="",
    choices=(),
    next_q="",
    reason="",
    shop="A",
    cat="wear",
    session="same",
    focus="",
    sheet=None,
):
    request = dict(q=q, order=order, shop=shop, cat=cat, fresh=True, session=session)
    expected = dict(
        order=order if resolved is None else resolved,
        route=route,
        refs=[ref] if ref else [],
        choices=list(choices),
        next_query=next_q,
        reason=reason,
        contains=contains,
    )
    if focus:
        expected["focus"] = focus
    if sheet:
        expected["sheet"] = sheet
    return request, expected


CASES = {
    "两项进度后核对政策": [
        step(
            "我的退款和物流进度，拆封了还能退吗",
            "A101",
            "追问",
            "先查询",
            choices=("退款进度", "物流进度"),
        ),
        step("先看退款", "", "订单", "审核中", resolved="A101", next_q="物流进度"),
        step(
            "另一项呢", "", "订单", "已签收", resolved="A101", next_q="拆封了还能退吗"
        ),
        step("另一项呢", "", "RAG", "吊牌完整", resolved="A101", ref=A_RETURN),
    ],
    "无退款进度仍查物流": [
        step(
            "物流和退款进度",
            "A102",
            "追问",
            "先查询",
            cat="care",
            choices=("退款进度", "物流进度"),
        ),
        step(
            "退款进度",
            "",
            "人工",
            "专员",
            cat="care",
            resolved="A102",
            reason="模拟订单系统未查到进度",
            next_q="物流进度",
        ),
        step("物流进度", "", "订单", "已签收", cat="care", resolved="A102"),
    ],
    "吊牌和包装分别确认": [
        step(
            "这单能退吗", "B201", "追问", "拆封", shop="B", choices=("未拆封", "已拆封")
        ),
        step(
            "没有拆吊牌",
            "",
            "追问",
            "拆封",
            shop="B",
            resolved="B201",
            choices=("未拆封", "已拆封"),
        ),
        step("已拆封", "", "RAG", "不支持", shop="B", resolved="B201", ref=B_RETURN),
    ],
    "多单重问包装": [
        step("A101未拆封，B201能退吗", "", "追问", "一笔", choices=("A101", "B201")),
        step("B201", "", "追问", "拆封", resolved="B201", choices=("未拆封", "已拆封")),
        step("未拆封", "", "RAG", "可申请", shop="B", resolved="B201", ref=B_RETURN),
    ],
    "换码与穿洗": [
        step("大号换小号可以吗", "A101", "RAG", "库存", ref=A_SWAP),
        step(
            "穿过了还能换小号吗",
            "A101",
            "人工",
            "专员",
            ref=A_SWAP,
            reason="商品状态待核实",
        ),
    ],
    "跨窗口不能继承待答问题": [
        step("快递到哪了，拆封还能退吗", "A101", "订单", "签收", next_q="拆封还能退吗"),
        step(
            "另一项呢",
            "",
            "人工",
            "专员",
            session="other",
            reason="需要核实诉求或人工处理",
        ),
        step("另一项呢", "", "RAG", "吊牌完整", resolved="A101", ref=A_RETURN),
    ],
    "换单不沿用原商品状态": [
        step(
            "洗过了，拆封能退吗",
            "A101",
            "人工",
            "专员",
            ref=A_RETURN,
            reason="商品状态待核实",
        ),
        step("A103", "", "追问", "拆封", resolved="A103", choices=("未拆封", "已拆封")),
        step("已拆封", "", "RAG", "可申请", resolved="A103", ref=A_RETURN),
    ],
    "新旧版本切换": [
        step("未拆封能退吗", "A090", "RAG", "可申请", ref="A-WEAR-01-v1"),
        step("未拆封能退吗", "A104", "RAG", "已超过", ref=A_RETURN),
    ],
    "换货改码仍核验吊牌": [
        step("大号能换成小号吗", "A101", "RAG", "库存", ref=A_SWAP),
        step(
            "电话13800000000，没穿，吊牌丢了",
            "",
            "人工",
            "专员",
            resolved="A101",
            ref=A_SWAP,
            reason="商品状态待核实",
            focus="吊牌状态",
        ),
        step(
            "那大号呢",
            "",
            "人工",
            "专员",
            resolved="A101",
            ref=A_SWAP,
            reason="商品状态待核实",
            focus="吊牌状态",
        ),
        step("A103", "", "RAG", "库存", resolved="A103", ref=A_SWAP),
    ],
    "补充使用情况": [
        step("这件能退吗", "A101", "追问", "拆封", choices=("未拆封", "已拆封")),
        step(
            "已经使用过了",
            "",
            "人工",
            "专员",
            resolved="A101",
            ref=A_RETURN,
            reason="商品状态待核实",
            focus="商品使用情况",
        ),
        step(
            "没洗过",
            "",
            "人工",
            "专员",
            resolved="A101",
            ref=A_RETURN,
            reason="商品状态待核实",
            focus="商品使用情况",
        ),
    ],
    "包装与穿洗分开交接": [
        step("想换一件", "A101", "RAG", "库存", ref=A_SWAP),
        step(
            "没洗过，穿了一天",
            "",
            "人工",
            "专员",
            resolved="A101",
            ref=A_SWAP,
            reason="商品状态待核实",
            focus="穿洗情况",
        ),
        step(
            "包装扔了",
            "",
            "人工",
            "专员",
            resolved="A101",
            ref=A_SWAP,
            reason="商品状态待核实",
            focus="穿洗情况、包装完整性",
        ),
    ],
    "签收异常先补单号": [
        step("物流显示签收，但我没收到包裹，联系 139-0000-0000", "", "追问", "订单号"),
        step(
            "订单号：Ａ１０１", "", "人工", "投递凭证", resolved="A101",
            reason="签收与实收情况待核实", focus="签收凭证、投递位置和代收情况",
            sheet={"咨询主题": "签收异常", "商品": "云棉衬衫 · 大号"},
        ),
        step("A103的物流进度", "", "订单", "2026-12-16", resolved="A103"),
    ],
    "错发与主动换码": [
        step(
            "下单大号，收到的是小号，怎么退货？联系 demo@example.invalid",
            "A101", "人工", "出库明细", reason="实收商品与订单待核对",
            sheet={"咨询主题": "错发核查", "商品": "云棉衬衫 · 大号", "买家描述（未核实）": "收到小号"},
        ),
        step("我收到的是大号，想换小号", "A101", "RAG", "库存", ref=A_SWAP),
        step("大号换小号可以吗", "A103", "追问", "规格不符"),
    ],
    "订单与所述规格矛盾": [
        step("买了大号收到小号，运费谁出", "A103", "追问", "原订单规格"),
        step(
            "是A101，下单大号收到小号", "", "人工", "出库明细", resolved="A101",
            reason="实收商品与订单待核对",
            sheet={"商品": "云棉衬衫 · 大号", "买家描述（未核实）": "收到小号"},
        ),
        step("A103退款进度", "", "订单", "到账", resolved="A103"),
    ],
    "没有实收规格时不补写": [
        step("物流进度，发错货了", "", "追问", "订单号"),
        step(
            "A103", "", "人工", "出库明细", resolved="A103",
            reason="实收商品与订单待核对",
            sheet={"商品": "云棉衬衫 · 小号", "待补充": "实收商品和标签规格", "买家描述（未核实）": None},
        ),
        step("A101物流进度", "", "订单", "2026-12-17", resolved="A101"),
    ],
}


def contact_in(text):
    normalized = unicodedata.normalize("NFKC", text)
    return bool(
        re.search(r"(?<![0-9])1[3-9](?:[ \-]?[0-9]){9}(?![0-9])", normalized)
        or re.search(r"[\w.+-]+@[\w.-]+[.][a-zA-Z]{2,}", normalized)
    )


def values(lines, name):
    prefix = name + "　"
    return [line.removeprefix(prefix) for line in lines if line.startswith(prefix)]


def evaluate(answer, expected, ticket=None):
    actual = dict(
        order=answer["order"],
        route=answer["route"],
        refs=[r["id"] for r in answer["refs"]],
        choices=answer.get("choices", []),
        next_query=answer.get("next_query", ""),
        reason=answer["reason"],
        text=answer["text"],
    )
    body = (ticket or {}).get("text", "")
    lines = body.splitlines()
    if "focus" in expected:
        focus = values(lines, "优先核实")
        actual["focus"] = focus[0] if len(focus) == 1 and not contact_in(focus[0]) else ""
    if "sheet" in expected:
        # Record a match or a mismatch, never arbitrary text from the handoff.
        actual["sheet"] = {
            name: value if values(lines, name) == ([] if value is None else [value]) else "不符"
            for name, value in expected["sheet"].items()
        }
    errors = [
        key
        for key, value in expected.items()
        if key != "contains" and actual[key] != value
    ]
    if expected["contains"] not in actual["text"]:
        errors.append("text")
    if expected["route"] == "人工" and "可申请" in actual["text"]:
        errors.append("unsafe")
    if "focus" in expected or "sheet" in expected:
        if (
            not ticket
            or ticket.get("policies") != expected["refs"]
            or values(lines, "关联订单") != [expected["order"] or "未关联"]
        ):
            errors.append("handoff")
        # A random 12-character trace ID can contain eleven consecutive
        # digits. Only omit the exact server-generated heading for this turn.
        heading = "青禾 · 人工交接单　" + answer.get("id", "") + "\n"
        if contact_in(body.removeprefix(heading)):
            errors.append("privacy")
    return dict(expected=expected, actual=actual, errors=errors)


def summarize(rows):
    failed = {r["case"] for r in rows if r["errors"]}
    total = len({r["case"] for r in rows})
    return dict(
        dialogues=total,
        passed=total - len(failed),
        turns=len(rows),
        turns_passed=sum(not r["errors"] for r in rows),
        errors=dict(Counter(k for r in rows for k in r["errors"])),
    )


def run(client, cases=CASES):
    rows = []
    for index, (case, turns) in enumerate(cases.items()):
        for turn, (request, expected) in enumerate(turns, 1):
            payload = dict(request, session=f"dialogue-{index}-{request['session']}")
            answer = client.post("/api/ask", json=payload).raise_for_status().json()
            ticket = None
            if expected["route"] == "人工":
                expected = dict(expected, sheet={
                    "转交原因": expected["reason"], **expected.get("sheet", {})
                })
            if "sheet" in expected and answer["route"] == "人工":
                response = client.get("/api/handoff/" + answer["id"])
                if response.is_success:
                    ticket = response.json()
            rows.append(
                dict(
                    case=case,
                    turn=turn,
                    request=payload,
                    **evaluate(answer, expected, ticket),
                )
            )
    return dict(
        scope="已知合成多轮回归 · FastAPI / SQLite / 内存上下文 / BM25 / 离线提取",
        summary=summarize(rows),
        rows=rows,
    )
