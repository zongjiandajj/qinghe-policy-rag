"""Ask both order statuses, choose one, resume the other, then verify policy."""

from scripts.dialogues import A_RETURN, run as replay, step

QUESTIONS = (
    "退款状态和物流状态",
    "查一下退款进展与快递进度",
    "配送进展、退款进度",
    "帮我查一下订单号：Ａ１０１ 的物流状态及退款进展",
    "退款进度跟包裹进度",
    "快递进展和退款进展",
    "退款和配送进展",
    "包裹与退款的状态",
    "订单编号 A101 的退款和快递分别到哪了",
    "物流状态，退款审核通过了吗",
    "退款状态怎么样，还有快递签收了没",
    "退款进度和物流进度",
)
POLICY = "拆封了还能退吗"
CHOICES = ("退款进度", "物流进度")


def scenarios():
    cases = {}
    for index, question in enumerate(QUESTIONS):
        first = index % 2
        pending = CHOICES[1 - first]
        expected = ("审核中", "已签收")
        q = (
            question + "，" + POLICY
            if (index // 2) % 2 == 0
            else POLICY + "，" + question
        )
        cases[question] = [
            step(q, "A101", "追问", "先查询", choices=CHOICES, session="pair"),
            step(
                ("先看退款", "先看物流")[first],
                "",
                "订单",
                expected[first],
                resolved="A101",
                next_q=pending,
                session="pair",
            ),
            step(
                "另一项呢",
                "",
                "订单",
                expected[1 - first],
                resolved="A101",
                next_q=POLICY,
                session="pair",
            ),
            step(
                "另一项呢",
                "",
                "RAG",
                "吊牌完整",
                resolved="A101",
                ref=A_RETURN,
                session="pair",
            ),
        ]
    return cases


def run(client):
    return replay(client, scenarios())
