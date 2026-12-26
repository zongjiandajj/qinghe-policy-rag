"""Use only with a fresh, disposable QA database."""

import os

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
    p.screenshot(path="docs/screens/manage.png")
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
    p.click("#again")
    p.set_viewport_size({"width": 390, "height": 844})
    for tab in ["检索与评测", "知识管理"]:
        p.click("text=" + tab)
        p.wait_for_selector("#results" if tab == "检索与评测" else "#find")
        assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), tab
    assert not errors, errors
    browser.close()
