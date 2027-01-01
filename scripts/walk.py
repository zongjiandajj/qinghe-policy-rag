import json
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

out = Path(os.getenv("QH_SCREEN", "docs/screens"))
out.mkdir(exist_ok=True, parents=True)
with sync_playwright() as pw:
    b = pw.chromium.launch(channel="chrome", headless=True)
    page = b.new_page(viewport={"width": 1400, "height": 940})
    page.set_default_timeout(35000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("http://127.0.0.1:18762")
    page.wait_for_selector("#scope option", state="attached")

    def send(q, expected):
        page.fill("#q", q)
        page.click("#send")
        page.wait_for_selector("#send:enabled")
        actual = page.locator(".bubble").last.inner_text()
        print(actual, flush=True)
        assert expected in actual, actual

    send("这单拆封了还能退吗？", "订单号")
    send("A101", "吊牌")
    window = page.locator(".bubble").last.locator(".window")
    assert "距截止 4 天" in window.inner_text()
    assert window.locator("time").all_text_contents() == [
        "2026-12-17",
        "2026-12-20",
        "2026-12-24",
    ]
    page.locator(".ref").last.click()
    page.wait_for_selector("#source mark")
    page.screenshot(path=out / "desk.png", full_page=True)
    expect(page.locator("#source")).to_contain_text("A101 · 签收日 2026-12-17")
    page.select_option("#order", "A090")
    for width in (1400, 390, 320):
        page.set_viewport_size({"width": width, "height": 860})
        page.locator(".ref").last.click()
        expect(page.locator("#source strong")).to_contain_text("请勿套用")
        expect(page.locator("#source")).to_contain_text("A101 · 签收日")
        assert page.input_value("#order") == "A090"
        assert page.locator("#source").evaluate(
            "(el) => el.scrollWidth <= el.clientWidth"
        )
        if width == 390:
            page.locator("#source").screenshot(path=out / "citation-mobile.png")
    pattern = "**/api/answers/*/source/*"
    # Delay the first successful response until a newer read has failed.
    held = []
    page.route(pattern, lambda route: held.append(route), times=1)
    with page.expect_request(pattern):
        page.locator(".ref").last.click()
    expect(page.locator("#source")).to_contain_text("正在按原回答核对")
    assert len(held) == 1
    prior = held[0].fetch()
    assert prior.ok
    page.route(
        pattern,
        lambda r: r.fulfill(status=409, json={"detail": "条款变更，请重新提问"}),
    )
    page.locator(".ref").last.click()
    expect(page.locator("#source")).to_have_text("条款变更，请重新提问")
    assert not page.locator("#source mark").count()
    with page.expect_event(
        "requestfinished", predicate=lambda req: req == held[0].request
    ):
        held[0].fulfill(response=prior)
    page.evaluate(
        "() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
    )
    expect(page.locator("#source")).to_have_text("条款变更，请重新提问")
    page.unroute(pattern)
    page.select_option("#order", "A101")
    page.set_viewport_size({"width": 1400, "height": 940})
    page.click("#policy-pair")
    page.select_option("#pair-left", "A090")
    page.select_option("#pair-right", "A104")
    expect(page.locator("#pair-result .window b")).to_have_text(
        ["距截止 8 天", "已超期 3 天"]
    )
    expect(page.locator("#pair-result mark")).to_have_text(["30", "7"])
    expect(page.locator("#pair-result mark").first).to_have_css("display", "inline")
    gap = page.locator(".deadline-gap")
    expect(gap.locator("b")).to_have_text(["早 12 天", "长 23 天", "晚 11 天"])
    for width in (1400, 390, 320):
        page.set_viewport_size({"width": width, "height": 940})
        assert page.locator("#policy-dialog").evaluate("el=>el.scrollWidth<=el.clientWidth")
        if width == 1400:
            page.screenshot(path=out / "order-policies.png")
        elif width == 390:
            page.locator("#policy-dialog").screenshot(path=out / "deadline-mobile.png")
    page.set_viewport_size({"width": 1400, "height": 940})
    page.select_option("#pair-left", "A104")
    expect(page.locator("#pair-result")).to_contain_text("不同的订单")
    assert not page.locator("#pair-result .pair-grid").count()
    expect(gap).to_have_count(0)
    page.select_option("#pair-right", "A090")
    expect(gap.locator("b")).to_have_text(["晚 12 天", "短 23 天", "早 11 天"])
    page.select_option("#pair-left", "A101")
    page.select_option("#pair-right", "B201")
    page.select_option("#pair-topic", "freight")
    expect(page.locator("#pair-result")).to_contain_text("首重运费")
    expect(gap).to_have_count(0)
    page.keyboard.press("Escape")
    assert page.input_value("#order") == "A101"
    vector = "BGE-M3" in page.inner_text("#mode")
    page.click("text=检索与评测")
    if not vector:
        page.select_option("#co", "B201")
        page.fill("#cq", "多久交给快递，街道填错了还有救吗")
    page.click("#compare")
    page.wait_for_selector(".contrast summary")
    assert page.locator(".dual article").count() == 2
    if not vector:
        expect(page.locator(".contrast")).to_contain_text("补充检索词　发货、地址")
        assert page.locator(".contrast summary").count() >= 1
        panel = page.locator(".budget-pair > div").nth(1)
        expect(panel).to_contain_text("命中 1 / 2")
        expect(panel).to_contain_text("尚缺 B-WEAR-04-v1")
        expect(page.locator(".budget-pair > div").first).to_contain_text("无正分片段")
        expect(panel).to_contain_text("需取到第 2 条")
        page.select_option("#candidate-limit", "2")
        expect(panel).to_contain_text("入选第 2 条")
        expect(panel).to_contain_text("命中 2 / 2")
        expect(panel).to_contain_text("已找齐")
        expect(page.locator(".budget-pair > div").first).to_contain_text("命中 0 / 2")
    page.locator(".contrast summary").first.click()
    expect(page.locator(".rank-pair").first).to_be_visible()
    page.locator(".contrast").screenshot(
        path=out / ("compare-vector.png" if vector else "compare-lexical.png")
    )
    page.set_viewport_size({"width": 390, "height": 844})
    if not vector:
        page.locator(".contrast").screenshot(path=out / "compare-lexical-mobile.png")
    page.set_viewport_size({"width": 320, "height": 760})
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.set_viewport_size({"width": 1400, "height": 940})
    with page.expect_download() as x:
        page.click("#export")
    pair = json.loads(x.value.path().read_text())
    assert len(pair) == 2 and pair[0]["snapshot"] == pair[1]["snapshot"]
    if vector:
        assert all(item["candidates"] for item in pair)
    else:
        assert pair[1]["candidates"] and "B-WEAR-08-v1" in pair[1]["parents"][:5]
        assert len(pair[1]["benchmark"]["target"]) == 2
        assert [t["parent_rank"] for t in pair[1]["target_paths"]] == [2, 1]
        page.fill("#cq", "换一个未标注的问题")
        page.click("#compare")
        expect(page.locator("#candidate-limit")).to_have_count(0)
    page.click("text=客服问答")
    assert page.input_value("#order") == "A101"
    page.select_option("#scope", "B/wear")
    page.select_option("#order", "B201")
    send("这单拆封了还能退吗？", "不支持")
    send("还没拆开", "未拆封且满足")
    send("已经开封了。", "不支持")
    send("A101衬衫洗过了，B201还能退吗", "一次核对一笔")
    page.click('[data-choice="B201"]')
    expect(page.locator(".choices button")).to_have_text(["未拆封", "已拆封"])
    page.click('[data-choice="已拆封"]')
    expect(page.locator(".bubble").last).to_contain_text("不支持")
    assert page.input_value("#order") == "B201"
    send("这件能退吗", "请确认")
    send("吊牌没拆", "请确认是否已拆封")
    expect(page.locator(".choices button")).to_have_text(["未拆封", "已拆封"])
    page.click('[data-choice="已拆封"]')
    expect(page.locator(".bubble").last).to_contain_text("不支持")
    send("A101 和 A103 的退款进度", "一次核对一笔")
    assert page.input_value("#order") == ""
    send("这单呢", "订单号")
    send("A101", "审核中")
    assert page.input_value("#order") == "A101"
    send("A101 和 A103 的退款进度和物流进度", "一次核对一笔")
    page.click('[data-choice="A101"]')
    expect(page.locator(".choices button")).to_have_text(["退款进度", "物流进度"])
    page.screenshot(path=out / "clarify.png", full_page=True)
    page.fill("#q", "保留这份草稿")
    page.click('[data-choice="退款进度"]')
    expect(page.locator(".bubble").last).to_contain_text("审核中")
    expect(page.locator("#q")).to_have_value("保留这份草稿")
    expect(page.locator(".choices")).to_have_count(0)
    page.click('.tracking-next [data-choice="物流进度"]')
    expect(page.locator(".bubble").last).to_contain_text("已签收")
    expect(page.locator(".tracking-next")).to_have_count(0)
    expect(page.locator("#q")).to_have_value("保留这份草稿")
    for width in (1400, 390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        send("我的退款和物流进度，拆封了还能退吗", "先查询")
        page.click('[data-choice="退款进度"]')
        expect(page.locator(".bubble").last).to_contain_text("审核中")
        page.click('.tracking-next [data-choice="物流进度"]')
        expect(page.locator(".bubble").last).to_contain_text("已签收")
        expect(page.locator(".tracking-next")).to_contain_text(
            "继续问 · 拆封了还能退吗"
        )
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.click(".tracking-next button")
        expect(page.locator(".bubble").last).to_contain_text("吊牌")
        expect(page.locator(".tracking-next")).to_have_count(0)
    for width in (1400, 390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        page.select_option("#order", "A101")
        send("快递到哪了，洗过了，拆封还能退吗", "已签收")
        expect(page.locator(".tracking-next")).to_contain_text("洗过了")
        send("A103", "已签收")
        assert page.input_value("#order") == "A103"
        assert not page.locator(".tracking-next").count()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for width in (1400, 390, 320):
        page.set_viewport_size({"width": width, "height": 844})
        page.select_option("#order", "A101")
        send("Ａ１０３的退款进度", "19 日到账")
        assert page.input_value("#order") == "A103"
        send("A101X物流进度", "订单号格式")
        assert page.input_value("#order") == ""
        assert not page.locator(".tracking-next,.choices").count()
        assert "已签收" not in page.locator(".bubble").last.inner_text()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.select_option("#role", "one")
    page.wait_for_function("document.querySelectorAll('#scope option').length===1")
    assert page.locator("nav button:visible").count() == 1
    page.set_viewport_size({"width": 390, "height": 844})
    page.select_option("#order", "A101")
    send("快递到哪了，拆封了还能退吗？", "已签收")
    expect(page.locator(".tracking-next")).to_contain_text("继续问 · 拆封了还能退吗")
    assert not page.locator(".bubble").last.locator(".ref").count()
    page.screenshot(path=out / "progress-policy.png", full_page=True)
    page.fill("#q", "保留草稿")
    page.click(".tracking-next button")
    expect(page.locator(".bubble").last).to_contain_text("吊牌")
    expect(page.locator(".bubble").last.locator(".window")).to_contain_text(
        "距截止 4 天"
    )
    expect(page.locator("#q")).to_have_value("保留草稿")
    expect(page.locator(".tracking-next")).to_have_count(0)
    page.set_viewport_size({"width": 320, "height": 760})
    send("快递到哪了，" + "A" * 72 + "拆封还能退吗", "继续问")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.set_viewport_size({"width": 390, "height": 844})
    send("我的退款和物流进度", "先查询")
    expect(page.locator(".choices button")).to_have_count(2)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.screenshot(path=out / "clarify-mobile.png", full_page=True)
    page.click('[data-choice="物流进度"]')
    expect(page.locator(".bubble").last).to_contain_text("已签收")
    expect(page.locator(".tracking-next")).to_contain_text("继续查退款进度")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.screenshot(path=out / "remaining-mobile.png", full_page=True)
    page.select_option("#order", "A103")
    expect(page.locator(".tracking-next")).to_have_count(0)
    page.select_option("#order", "A101")
    send("我的退款到账了吗，快递到哪了", "先查询")
    page.select_option("#order", "A103")
    expect(page.locator(".choices")).to_have_count(0)
    page.select_option("#order", "A101")
    send("退货运费谁承担", "买家")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.screenshot(path=out / "mobile.png", full_page=True)
    page.select_option("#order", "A104")
    send("拆封了能退吗", "已超期 3 天")
    assert page.locator(".bubble").last.locator(".window.late").count() == 1
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.screenshot(path=out / "window-mobile.png", full_page=True)
    page.click("#policy-pair")
    assert "B201" not in page.inner_text("#pair-left")
    page.select_option("#pair-right", "A103")
    page.select_option("#pair-topic", "product")
    expect(page.locator("#pair-result")).to_contain_text("96 厘米")
    assert page.locator("#policy-dialog").evaluate("el=>el.scrollWidth<=el.clientWidth")
    page.screenshot(path=out / "order-policies-mobile.png")
    page.click("#pair-close")
    expect(page.locator("#pair-result")).to_be_empty()
    page.select_option("#order", "A101")
    send("物流进度，显示已签收，但我没收到货，电话13800000000", "投递凭证")
    expect(page.locator(".bubble.mine").last).to_contain_text("电话※")
    expect(page.locator("#feed")).not_to_contain_text("13800000000")
    page.locator("[data-handoff]").last.click()
    ticket = page.locator(".ticket")
    expect(ticket.locator("pre")).to_contain_text("签收凭证、投递位置")
    expect(ticket.locator("pre")).not_to_contain_text("13800000000")
    for width in (1400,390,320):
        page.set_viewport_size({"width":width,"height":900})
        assert ticket.evaluate("el=>el.scrollWidth<=el.clientWidth")
        assert page.locator("body").evaluate("el=>el.scrollWidth<=innerWidth")
        if width!=320:
            ticket.screenshot(path=out / f"dispute-{width}.png")
    page.click(".ticket [data-close]")
    expect(ticket).to_have_count(0)
    send("买的是大号，实际收到小号，退货运费谁出？", "出库明细")
    page.locator("[data-handoff]").last.click()
    expect(ticket.locator("pre")).to_contain_text("云棉衬衫 · 大号")
    expect(ticket.locator("pre")).to_contain_text("买家描述（未核实）　收到小号")
    for width in (1400, 390, 320):
        page.set_viewport_size({"width": width, "height": 900})
        assert ticket.evaluate("el=>el.scrollWidth<=el.clientWidth")
        assert page.locator("body").evaluate("el=>el.scrollWidth<=innerWidth")
        if width != 320:
            ticket.screenshot(path=out / f"goods-{width}.png")
    page.click(".ticket [data-close]")
    expect(ticket).to_have_count(0)
    send("袖口开线了，扣子也掉了，退货运费谁出？", "专员核查质量")
    page.locator("[data-handoff]").last.click()
    expect(ticket.locator("pre")).to_contain_text("待核实部位　缝线和面料、纽扣和拉链")
    for width in (1400, 390, 320):
        page.set_viewport_size({"width": width, "height": 900})
        assert ticket.evaluate("el=>el.scrollWidth<=el.clientWidth")
        assert page.locator("body").evaluate("el=>el.scrollWidth<=innerWidth")
        if width != 320:
            ticket.screenshot(path=out / f"defect-{width}.png")
    page.click(".ticket [data-close]")
    expect(ticket).to_have_count(0)
    send("没洗过，但穿了一天，拆封的能退吗", "商品状态待核实")
    assert not page.locator(".bubble").last.locator(".window").count()
    # Never modify the machine clipboard during browser verification.
    page.evaluate("""Object.defineProperty(navigator, 'clipboard', { configurable: true,
        value: {writeText: async text => {window.copiedSheet = text;}}})""")
    page.locator("[data-handoff]").last.click()
    expect(page.locator(".ticket pre")).to_contain_text("A-WEAR-01-v2")
    expect(page.locator(".ticket pre")).to_contain_text("吊牌")
    expect(page.locator(".ticket pre")).to_contain_text("优先核实　穿洗情况")
    for width in [390, 320, 1400]:
        page.set_viewport_size({"width": width, "height": 860})
        assert page.locator(".ticket").evaluate("el=>el.scrollWidth<=el.clientWidth")
        if width == 390:
            page.screenshot(path=out / "handoff.png")
    page.click(".ticket [data-copy]")
    expect(page.locator(".ticket small")).to_contain_text("已复制交接单")
    assert (
        page.evaluate("window.copiedSheet") == page.locator(".ticket pre").inner_text()
    )
    page.evaluate(
        "() => {navigator.clipboard.writeText = async () => {throw Error('denied')}}"
    )
    page.click(".ticket [data-copy]")
    expect(page.locator(".ticket small")).to_contain_text("手动复制")
    assert "商品状态待核实" in page.evaluate("window.getSelection().toString()")
    page.route(
        "**/api/handoff/*",
        lambda r: r.fulfill(status=409, json={"detail": "政策已变，请重新提问"}),
    )
    page.click(".ticket [data-copy]")
    expect(page.locator(".ticket small")).to_contain_text("政策已变")
    expect(page.locator(".ticket pre")).to_be_empty()
    expect(page.locator(".ticket [data-copy]")).to_be_hidden()
    page.click(".ticket [data-close]")
    expect(page.locator(".ticket")).to_have_count(0)
    for width in [1400, 390, 320]:
        page.set_viewport_size({"width": width, "height": 860})
        send("大号能换成小号吗", "库存")
        send("已经穿过了", "商品状态待核实")
        assert page.locator(".bubble").last.locator("[data-handoff]").count() == 1
        assert page.locator("body").evaluate("el=>el.scrollWidth<=innerWidth")
    page.unroute("**/api/handoff/*")
    page.select_option("#order", "A090")
    send("我的退款到账了吗", "模拟订单系统未查到进度")
    page.locator("[data-handoff]").last.click()
    expect(page.locator(".ticket pre")).to_contain_text("待查进度　退款进度")
    expect(page.locator(".ticket pre")).not_to_contain_text("已签收")
    for width in [1400, 390, 320]:
        page.set_viewport_size({"width": width, "height": 860})
        assert page.locator(".ticket").evaluate("el=>el.scrollWidth<=el.clientWidth")
    page.route(
        "**/api/handoff/*",
        lambda route: route.fulfill(
            status=409, json={"detail": "退款进度已有记录，请重新查询"}
        ),
    )
    page.click(".ticket [data-copy]")
    expect(page.locator(".ticket small")).to_contain_text("重新查询")
    expect(page.locator(".ticket pre")).to_be_empty()
    expect(page.locator(".ticket [data-copy]")).to_be_hidden()
    page.click(".ticket [data-close]")
    page.unroute("**/api/handoff/*")
    page.select_option("#order", "A101")
    expect(page.locator("#notice")).to_be_hidden()
    expect(page.locator("#notice")).to_be_empty()
    send("退款审核通过了吗", "审核中")
    link = page.locator(".related-lookup button")
    expect(link).to_have_count(1)
    expect(link).to_contain_text("查看一般退款时效")
    page.fill("#q", "核对后再发的草稿")
    link.click()
    expect(link).to_contain_text("核对本单退款进度")
    expect(page.locator("#q")).to_have_value("核对后再发的草稿")
    expect(page.locator(".bubble").last).to_contain_text("3 个工作日")
    page.locator(".bubble").last.locator(".ref").click()
    expect(page.locator("#source")).to_contain_text("A101")
    for width in (1400, 390, 320):
        page.set_viewport_size({"width": width, "height": 890})
        link.scroll_into_view_if_needed()
        assert page.locator("body").evaluate("el=>el.scrollWidth<=innerWidth")
        assert link.evaluate("el=>el.scrollWidth<=el.clientWidth")
        if width != 320:
            page.screenshot(
                path=out / ("timing.png" if width == 1400 else "timing-mobile.png")
            )
    link.click()
    expect(page.locator(".bubble").last).to_contain_text("审核中")
    expect(page.locator("#q")).to_have_value("核对后再发的草稿")
    page.select_option("#order", "")
    expect(link).to_have_count(0)
    send("这单呢", "人工")
    assert not page.input_value("#order")
    send("快递到哪里了", "订单号")
    page.select_option("#order", "A103")
    send("这笔呢", "已签收")
    expect(link).to_contain_text("查看一般发货时效")
    link.click()
    expect(link).to_contain_text("核对本单物流进度")
    expect(page.locator(".bubble").last).to_contain_text("48 小时")
    page.select_option("#order", "A101")
    expect(link).to_have_count(0)
    send("退款和物流进度", "先查询")
    page.click('.choices [data-choice="物流进度"]')
    expect(page.locator(".tracking-next")).to_have_count(1)
    expect(link).to_have_count(0)
    page.select_option("#order", "")
    send("另一项呢", "人工")
    assert not page.input_value("#order")
    for width, code, expected in [
        (1400, "A101", "审核中"),
        (390, "A103", "已签收"),
        (320, "A101", "审核中"),
    ]:
        page.set_viewport_size({"width": width, "height": 890})
        send("A101退款进度，A103物流状态", "每笔订单查询的项目不同")
        expect(page.locator(".choices button")).to_have_text(
            ["A101 · 退款进度", "A103 · 物流进度"]
        )
        assert not page.input_value("#order")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.fill("#q", "这份草稿不发送")
        page.locator(".choices").scroll_into_view_if_needed()
        if width == 390:
            page.screenshot(path=out / "per-order.png", full_page=True)
        page.click(f'.choices [data-choice="{code}"]')
        expect(page.locator(".bubble").last).to_contain_text(expected)
        expect(page.locator("#q")).to_have_value("这份草稿不发送")
        assert page.input_value("#order") == code
        assert not page.locator(".choices,.tracking-next").count()
    assert not errors, errors
    b.close()
