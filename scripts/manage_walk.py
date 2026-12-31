"""Use only with a fresh, disposable QA database."""

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

assert os.environ.get("QH_ACCEPTANCE") == "1"
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    p = browser.new_page(viewport={"width": 1376, "height": 940})
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("dialog", lambda d: d.accept())
    p.goto("http://127.0.0.1:18763/")
    p.wait_for_selector("#scope option", state="attached")
    p.click("text=知识管理")
    p.click("#pause")
    p.wait_for_selector("text=恢复同步")
    p.set_input_files("input[type=file]", "examples/政策示例.md")
    p.fill("input[name=faq]", "优惠券可以叠加吗")
    p.click("text=解析并预览")
    p.wait_for_selector("button[data-op=review]")
    out = Path(os.getenv("QH_SCREEN", "docs/screens"))
    out.mkdir(exist_ok=True, parents=True)
    p.screenshot(path=out / "manage.png")
    p.click("button[data-impact=A-WEAR-03-v2]")
    p.wait_for_selector(".impact-row")
    assert "变化 2 笔" in p.inner_text(".impact")
    assert p.locator(".impact-row").count() == 4
    assert p.locator(".period.covered").count() == 2
    assert "A-WEAR-03-v1 → A-WEAR-03-v2" in p.inner_text(".coverage")
    p.screenshot(path=out / "publish-impact.png")
    p.set_viewport_size({"width": 390, "height": 844})
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    p.set_viewport_size({"width": 1376, "height": 940})
    for op in ["review", "publish"]:
        p.click("button[data-op=" + op + "]")
    p.wait_for_selector("button[data-id=A-WEAR-03-v2]")
    p.click("text=客服问答")
    p.select_option("#order", "A101")

    def send(q, expected):
        p.fill("#q", q)
        p.click("#send")
        p.wait_for_selector("#send:enabled")
        x = p.locator(".bubble").last.inner_text()
        print(x, flush=True)
        assert expected in x

    for expected in ["2 张", "缓存"]:
        send("优惠券可以叠加吗", expected)
    p.click("text=知识管理")
    p.click("button[data-impact=A-WEAR-03-v2]")
    p.wait_for_selector(".impact-row .gap")
    assert p.locator(".impact-row .gap").count() == 2
    assert p.locator(".period.gap").count() == 1
    assert "A-WEAR-03-v2 → 无适用条款" in p.inner_text(".period.gap")
    history = p.locator(".impact-history")
    assert "需复核 · 2 条" in history.inner_text()
    history.locator("summary").click()
    assert history.locator("[data-history]").count() == 2
    assert "优惠券可以叠加吗" not in history.inner_text()
    p.locator(".impact").screenshot(path=out / "coverage.png")
    for width in (390, 320):
        p.set_viewport_size({"width": width, "height": 844})
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert p.locator(".impact").evaluate("e=>e.scrollWidth<=e.clientWidth")
        if width == 390:
            p.locator(".coverage").screenshot(path=out / "coverage-mobile.png")
            history.screenshot(path=out / "recent-mobile.png")
    p.set_viewport_size({"width": 1376, "height": 940})
    history.locator("[data-history]").first.click()
    p.wait_for_selector("#records")
    assert p.input_value("#cq") == "优惠券可以叠加吗"
    assert "缓存" in p.inner_text("#results")
    p.click("#coupon-example summary")
    p.wait_for_selector("#coupon-rows")
    assert p.locator(".coupon-check").count() == 7
    assert "A-WEAR-03-v2" in p.inner_text("#coupon-rows")
    for step, count, check in [(0,5,"HTTP 404"),(1,2,"缓存"),(2,7,"旧引用失效"),(3,6,"转人工")]:
        p.click(f'#coupon-body [data-stage="{step}"]')
        assert p.locator(".coupon-check").count() == count
        assert check in p.inner_text("#coupon-rows")
        assert p.locator('#coupon-body [aria-pressed="true"]').count() == 1
    for width in (1376,390,320):
        p.set_viewport_size({"width":width,"height":940})
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert p.locator("#coupon-example").evaluate("e=>e.scrollWidth<=e.clientWidth")
        if width != 320:
            name = "coupon" if width == 1376 else "coupon-mobile"
            p.locator("#coupon-example").screenshot(path=out / f"{name}.png")
    p.set_viewport_size({"width":1376,"height":940})
    p.click("#coupon-example summary")
    assert "缓存" in p.inner_text("#results")
    p.click("text=知识管理")
    p.wait_for_selector("button[data-impact=A-WEAR-03-v2]")
    p.click("button[data-id=A-WEAR-03-v2]")
    p.wait_for_selector("text=已撤回", state="attached")
    p.click("text=客服问答")
    send("优惠券可以叠加吗", "人工")
    p.click("text=知识管理")
    p.click("#pause")
    p.wait_for_selector("text=暂停同步")
    p.click("text=检索与评测")
    p.click("#replay")
    p.wait_for_selector("#results em")
    assert "人工" in p.inner_text("#results")
    with p.expect_download() as download:
        p.click("#export")
    assert download.value.suggested_filename.endswith(".json")
    p.click('[data-route="缓存"]')
    assert p.locator("#records option").count() == 1
    p.click("#again")
    p.wait_for_selector(".replay-summary")
    summary = p.inner_text("#differences")
    assert "缓存 → 人工" in summary and "答复已变化" in summary
    assert "A-WEAR-03-v2" in summary
    assert p.locator(".replay-card").count() == 2
    with p.expect_download() as download:
        p.click("#export")
    pair = json.loads(download.value.path().read_text())
    assert [t["route"] for t in pair] == ["缓存", "人工"]
    p.screenshot(path=out / "replay-change.png")
    p.set_viewport_size({"width": 390, "height": 844})
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
    p.click("#replay")
    assert not p.locator(".replay-summary").count()
    p.set_viewport_size({"width": 390, "height": 844})
    for tab in ["检索与评测", "知识管理"]:
        p.click("text=" + tab)
        p.wait_for_selector("#results" if tab == "检索与评测" else "#find")
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), tab
    p.set_viewport_size({"width": 1376, "height": 940})
    p.select_option("#upload select[name=topic]", "return")
    p.fill("#upload input[name=code]", "01")
    p.fill("#upload input[name=title]", "服饰退货条件调整")
    p.select_option("#upload select[name=basis]", "received")
    p.set_input_files("input[type=file]", "examples/退货政策示例.md")
    p.click("text=解析并预览")
    p.click("button[data-impact=A-WEAR-01-v3]")
    p.wait_for_selector(".return-impact")
    assert p.locator(".return-impact").count() == 4
    assert p.locator(".return-impact .expired").count() == 1
    assert "转为超期 1 笔" in p.inner_text(".impact")
    for width in [1376, 390, 320]:
        p.set_viewport_size({"width": width, "height": 940})
        last_day = p.locator(".impact-row").filter(has_text="A101")
        expired = p.locator(".impact-row").filter(has_text="A103")
        assert "2026-12-20（今天截止）" in last_day.inner_text()
        assert "2026-12-19（超期 1 天）" in expired.inner_text()
        assert "可仅拆外包装 → 须未拆封" in expired.inner_text()
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), width
        if width == 1376:
            p.locator(".impact").screenshot(path=out / "return-impact.png")
    assert not errors, errors
    browser.close()
