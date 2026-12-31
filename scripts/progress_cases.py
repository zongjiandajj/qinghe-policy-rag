"""Contrast actual order progress with policy deadlines on the same synthetic order."""

# Exact IDs and status phrases are expectations only, never classifier inputs.
CASES = [
    ("退款审核通过了吗", "refund"),
    ("我的钱退回来了没", "refund"),
    ("这笔退款到帐了没", "refund"),
    ("能查下是否已经退款", "refund"),
    ("钱退到银行卡了吗", "refund"),
    ("申请的退款处理完了吗", "refund"),
    ("查一下退款进展", "refund"),
    ("退款成功了没", "refund"),
    ("快递现在到哪里了", "shipping"),
    ("这单有没有发货", "shipping"),
    ("货发出来了吗", "shipping"),
    ("帮我查一下物流状态", "shipping"),
    ("包裹送到了吗", "shipping"),
    ("快递签收了没", "shipping"),
    ("物流到哪儿了", "shipping"),
    ("查下配送进度", "shipping"),
    ("我的退款一般多久到账", "A-WEAR-05-v1"),
    ("这笔退款审核通过后多久退回", "A-WEAR-05-v1"),
    ("我的钱几天才能到账", "A-WEAR-05-v1"),
    ("退款一般多久能退到卡里", "A-WEAR-05-v1"),
    ("退款要几个工作日到账", "A-WEAR-05-v1"),
    ("这单退款通常要几天到账", "A-WEAR-05-v1"),
    ("现货一般多久发货", "A-WEAR-04-v1"),
    ("预售商品什么时候发货", "A-WEAR-04-v1"),
    ("这单付款后几天发货", "A-WEAR-04-v1"),
    ("现货付款后什么时候能发出", "A-WEAR-04-v1"),
    ("发货了没法改地址吗", "A-WEAR-08-v1"),
    ("快递签收前可以修改地址吗", "A-WEAR-08-v1"),
]


def run(client):
    from app.data import ORDERS

    rows = []
    for index, (q, target) in enumerate(CASES):
        result = (
            client.post(
                "/api/ask",
                json={
                    "q": q,
                    "order": "A101",
                    "session": f"progress-{index}",
                    "fresh": True,
                },
            )
            .raise_for_status()
            .json()
        )
        refs = [ref["id"] for ref in result["refs"]]
        route = result["route"]
        if target in ("shipping", "refund"):
            group = target
            ok = (
                route == "订单"
                and not refs
                and result["text"] == ORDERS["A101"][target]
                and not any(result["trace"]["calls"].values())
            )
        else:
            group = "policy"
            ok = (
                route in ("FAQ", "RAG")
                and refs == [target]
                and result["text"] == result["refs"][0]["body"]
            )
        rows.append(
            {
                "question": q,
                "group": group,
                "target": target,
                "route": route,
                "refs": refs,
                "text": result["text"],
                "matched": ok and result["order"] == "A101",
            }
        )
    return {"order": "A101", "summary": summary(rows), "rows": rows}


def summary(rows):
    scores = {"errors": sum(not r["matched"] for r in rows)}
    for group in ("shipping", "refund", "policy"):
        subset = [r for r in rows if r["group"] == group]
        scores[group] = {"n": len(subset), "matched": sum(r["matched"] for r in subset)}
    return scores
