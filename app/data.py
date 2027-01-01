"""All dates, shoppers, shops and rules in this module are fictional."""

from datetime import date

TODAY = "2026-12-20"
SHOPS = {"A": "青禾生活", "B": "晚风百货"}
CATS = {"wear": "服饰", "care": "个护"}
USERS = {
    "ops": ("运营 · 林澈", ["A/wear", "A/care", "B/wear", "B/care"]),
    "one": ("客服 · 小青", ["A/wear"]),
    "two": ("客服 · 小禾", ["B/wear", "B/care"]),
}
ORDERS = {}


def order(key, shop, cat, size, received, refund):
    ORDERS[key] = dict(
        id=key,
        shop=shop,
        cat=cat,
        size=size,
        received=received,
        bought=str(date.fromordinal(date.fromisoformat(received).toordinal() - 2)),
        item="云棉衬衫" if cat == "wear" else "净颜洁面乳",
        refund=refund,
        shipping="已签收 · " + received,
    )


order("A101", "A", "wear", "大号", "2026-12-17", "退款审核中，尚未到账")
order("A102", "A", "care", "标准装", "2026-12-18", None)
order("A103", "A", "wear", "小号", "2026-12-16", "已于 12 月 19 日到账")
order("A090", "A", "wear", "大号", "2026-11-28", None)
order("B201", "B", "wear", "大号", "2026-12-17", "尚未发起退款")
order("B202", "B", "care", "标准装", "2026-12-16", None)
order("A104", "A", "wear", "大号", "2026-12-10", None)


# Freeze the policy-relevant fixture fields before any simulated order updates.
BENCHMARK_ORDERS = {
    key: {k: v for k, v in order.items() if k not in ("refund", "shipping")}
    for key, order in ORDERS.items()
}


def seed():
    for shop in SHOPS:
        for cat in CATS:

            def rule(
                code,
                topic,
                title,
                body,
                faq="",
                basis="bought",
                start="2025-01-01",
                end="",
                version=1,
                size="",
                days=0,
                allow=False,
            ):
                key = f"{shop}-{cat.upper()}-{code}"
                return dict(
                    id=f"{key}-v{version}",
                    code=key,
                    shop=shop,
                    cat=cat,
                    topic=topic,
                    size=size,
                    title=title,
                    body=body,
                    faq=faq,
                    basis=basis,
                    start=start,
                    end=end,
                    version=version,
                    source="模拟政策手册.md · §" + code,
                    days=days,
                    allow=allow,
                    status="live",
                )

            if shop == "A" and cat == "wear":
                yield rule(
                    "01",
                    "return",
                    "旧版退货政策",
                    "签收后 30 天内支持无理由退货。仅拆外包装可以退，吊牌须完整，商品须未穿洗。",
                    basis="received",
                    end="2026-12-01",
                    days=30,
                    allow=True,
                )
                yield rule(
                    "01",
                    "return",
                    "服饰退货政策",
                    "签收后 7 天内支持无理由退货。仅拆外包装可以退，吊牌须完整，商品须未穿洗。",
                    basis="received",
                    start="2026-12-01",
                    version=2,
                    days=7,
                    allow=True,
                )
            else:
                yield rule(
                    "01",
                    "return",
                    "未拆封退货规定",
                    "签收后 7 天内仅未拆封商品支持无理由退货。拆封后不支持无理由退货，质量问题请转专员核实。",
                    basis="received",
                    days=7,
                )
            yield rule(
                "02",
                "freight",
                "退货运费承担",
                "无理由退货运费由买家承担。质量问题经核实后由商家承担。"
                if shop == "A"
                else "无理由退货由商家承担首重运费，续重由买家承担。",
                "退货运费谁承担",
            )
            yield rule(
                "03",
                "promo",
                "优惠券叠加规则",
                "店铺优惠券每单限用 1 张，不能与满减叠加。"
                if shop == "A"
                else "店铺优惠券可以与满减叠加，每单限用 1 张。",
                "优惠券可以叠加吗",
            )
            yield rule(
                "04",
                "dispatch",
                "发货时效",
                "现货付款后 48 小时内发货。预售商品以详情页约定日期为准。",
                "多久发货",
            )
            yield rule(
                "05",
                "refund",
                "退款时效说明",
                "审核通过后预计 3 个工作日内原路退回。实际到账请核对订单记录。",
                "退款一般多久到账",
                "applied",
            )
            yield rule(
                "06",
                "replace",
                "换货条件",
                "尺码或规格不合适，未使用且包装完整的商品可申请同款换货。仅限库存充足时。",
                basis="received",
            )
            yield rule(
                "07",
                "invoice",
                "电子发票",
                "确认收货后可在订单详情页申请电子发票。请核对抬头和税号。",
                "怎么开发票",
            )
            yield rule(
                "08",
                "address",
                "改址条件",
                "发货前可以申请修改收货地址，发货后请联系承运商核实。",
            )
            for i, size in enumerate(["大号", "小号"] if cat == "wear" else ["标准装"]):
                detail = {
                    "大号": "大号衬衫胸围 112 厘米，衣长 74 厘米。",
                    "小号": "小号衬衫胸围 96 厘米，衣长 66 厘米。",
                    "标准装": "标准装洁面乳净含量 120 毫升。",
                }[size]
                yield rule(
                    "0" + str(9 + i),
                    "product",
                    "商品规格",
                    detail,
                    size + "尺寸是多少",
                    size=size,
                )
