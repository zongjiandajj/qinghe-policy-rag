"""Authored multi-turn API contract. Only the request is sent to the service."""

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
}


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
    if "focus" in expected:
        lines = (ticket or {}).get("text", "").splitlines()
        focus = [
            s.removeprefix("优先核实　") for s in lines if s.startswith("优先核实　")
        ]
        actual["focus"] = focus[0] if len(focus) == 1 else ""
    errors = [
        key
        for key, value in expected.items()
        if key != "contains" and actual[key] != value
    ]
    if expected["contains"] not in actual["text"]:
        errors.append("text")
    if expected["route"] == "人工" and "可申请" in actual["text"]:
        errors.append("unsafe")
    if "focus" in expected:
        if (
            not ticket
            or ticket.get("policies") != expected["refs"]
            or "关联订单　" + expected["order"] not in lines
        ):
            errors.append("handoff")
        if any("13800000000" in line for line in lines):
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
            if "focus" in expected and answer["route"] == "人工":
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
