# -*- coding: utf-8 -*-
"""用本机 Edge（Playwright channel=msedge）做前端端到端与截图检查。
用法：python tests/ui_check.py http://127.0.0.1:8000 [--chat]
"""
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
DO_CHAT = "--chat" in sys.argv
OUT = Path(__file__).resolve().parent / "tmp" / "shots"
OUT.mkdir(parents=True, exist_ok=True)

errors = []
fails = []


def shot(page, name):
    p = OUT / name
    page.screenshot(path=str(p))
    print("shot:", p)


def check(cond, msg):
    print(("  OK  " if cond else "  FAIL ") + msg)
    if not cond:
        fails.append(msg)


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True, args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"])
        ctx = browser.new_context(viewport={"width": 1600, "height": 1000}, device_scale_factor=1)
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append("PAGEERROR: " + str(e)))
        page.set_default_timeout(30000)

        # 1. 登录页
        page.goto(BASE + "/", wait_until="networkidle")
        page.wait_for_selector("text=注册新账号")
        check("/login" in page.url, "未登录访问 / 跳转到登录页")
        shot(page, "01_login.png")

        # 2. 注册
        uname = "demo%d" % (int(time.time()) % 100000)
        page.click("text=注册新账号")
        page.fill('input[placeholder="字母、数字、中文均可"]', uname)
        page.fill('input[placeholder="例如：张工"]', "演示用户")
        page.fill('input[placeholder="至少 6 位"]', "demo1234")
        page.fill('input[placeholder="再次输入密码"]', "demo1234")
        page.click('button[type="submit"]')
        page.wait_for_url(BASE + "/", timeout=15000)
        page.wait_for_selector("text=我的项目")
        page.wait_for_timeout(400)
        check(True, "注册并登录成功，进入工作台")
        shot(page, "02_dashboard_empty.png")

        # 3. 新建项目弹窗（默认塑胶外壳）
        page.click("button:has-text('新建项目')")
        page.wait_for_timeout(300)
        shot(page, "03_new_modal.png")
        page.click(".modal button:has-text('创建项目')")
        page.wait_for_url("**/p/*", timeout=60000)
        page.wait_for_selector(".ws-head", timeout=15000)
        page.wait_for_timeout(3500)
        check(page.locator("canvas").count() > 0, "工作区 Three.js canvas 已挂载")
        shot(page, "04_workspace_plastic.png")
        ws_url = page.url
        print("workspace:", ws_url)

        # 4. 版本 / 规格 tabs
        page.click(".tabs button:has-text('版本')")
        page.wait_for_timeout(400)
        shot(page, "05_versions.png")
        page.click(".tabs button:has-text('规格')")
        page.wait_for_timeout(400)
        shot(page, "06_spec_empty.png")
        page.click(".tabs button:has-text('对话')")
        page.wait_for_timeout(300)

        # 5. 2D 工程图弹窗
        page.click("button:has-text('2D 工程图')")
        page.wait_for_selector(".svg-modal img", timeout=20000)
        page.wait_for_timeout(800)
        shot(page, "07_drawing.png")
        check(page.locator(".svg-modal .modal-head button:has-text('下载 DXF (CAD)')").is_visible(), "工程图弹窗含「下载 DXF (CAD)」按钮")
        page.click(".svg-modal button[title='关闭']")
        page.wait_for_timeout(300)

        # 5b. 顶栏 DXF (CAD) 导出按钮：可见并触发 .dxf 下载
        dbtn = page.locator(".hactions button:has-text('DXF (CAD)')")
        check(dbtn.count() == 1 and dbtn.is_visible(), "顶栏「DXF (CAD)」导出按钮可见")
        with page.expect_download(timeout=30000) as di:
            dbtn.click()
        dl = di.value
        check(dl.suggested_filename.endswith(".dxf"), f"点击 DXF 按钮触发下载 ({dl.suggested_filename})")

        # 5c. 中等宽度（窄窗口/平板）弹窗标题栏换行，下载按钮不被裁切
        page.set_viewport_size({"width": 800, "height": 900})
        page.click("button:has-text('2D 工程图')")
        page.wait_for_selector(".svg-modal img", timeout=20000)
        page.wait_for_timeout(500)
        bb = page.locator(".svg-modal .modal-head button:has-text('下载 DXF (CAD)')").bounding_box()
        check(bb is not None and bb["x"] >= 0 and bb["x"] + bb["width"] <= 800, f"800px 宽时弹窗 DXF 按钮完整可见 ({bb})")
        shot(page, "07b_drawing_800.png")
        page.click(".svg-modal button[title='关闭']")
        page.wait_for_timeout(200)
        page.set_viewport_size({"width": 1600, "height": 1000})
        page.wait_for_timeout(200)

        # 6. 脚本弹窗
        page.click(".hactions button:has-text('脚本')")
        page.wait_for_selector(".code-editor", timeout=10000)
        check("result" in page.input_value(".code-editor"), "脚本弹窗显示当前参数化脚本")
        shot(page, "08_code.png")
        page.click(".modal button:has-text('取消')")
        page.wait_for_timeout(300)

        # 7. 模板库
        page.click(".ws-head button[title='返回项目列表']")
        page.wait_for_url(BASE + "/", timeout=15000)
        page.wait_for_selector(".pcard, .p-grid, .proj, .card", timeout=10000)
        page.wait_for_timeout(500)
        shot(page, "09_dashboard_with_project.png")
        page.click("a:has-text('模板库')")
        page.wait_for_url("**/templates", timeout=10000)
        page.wait_for_selector(".tcard", timeout=15000)
        page.wait_for_timeout(500)
        shot(page, "10_templates.png")

        # 选钣金盒体模板（有展开图）
        page.click(".tcard:has-text('钣金盒体')")
        page.wait_for_selector(".modal", timeout=10000)
        page.wait_for_timeout(300)
        shot(page, "11_template_modal.png")
        page.click(".modal button:has-text('按参数生成')")
        page.wait_for_url("**/p/*", timeout=90000)
        page.wait_for_selector(".ws-head", timeout=15000)
        page.wait_for_timeout(3500)
        shot(page, "12_workspace_sheet.png")
        check(page.locator("button:has-text('展开图')").is_enabled(), "钣金项目 展开图按钮可用")

        # 展开图弹窗
        page.click(".hactions button:has-text('展开图')")
        page.wait_for_selector(".svg-modal img", timeout=20000)
        page.wait_for_timeout(800)
        shot(page, "13_flat.png")
        page.click(".svg-modal button[title='关闭']")
        page.wait_for_timeout(300)

        # 8. 可选：真实 AI 对话（直接建模）
        if DO_CHAT:
            page.click(".ws-head button[title='返回项目列表']")
            page.wait_for_url(BASE + "/", timeout=15000)
            page.click("a:has-text('模板库')")
            page.wait_for_selector(".tcard", timeout=15000)
            page.click(".tcard:has-text('带颈法兰')")
            page.wait_for_selector(".modal", timeout=10000)
            page.click(".modal button:has-text('按参数生成')")
            page.wait_for_url("**/p/*", timeout=60000)
            page.wait_for_selector(".ws-head", timeout=15000)
            page.wait_for_timeout(2500)
            page.fill(".composer textarea", "螺栓孔改成 8 个，中心孔改成 Ø30")
            page.click(".send-btn")
            page.wait_for_timeout(1500)
            shot(page, "14_chat_busy.png")
            page.wait_for_selector(".msg.assistant .ai-tag .vpill", timeout=180000)
            page.wait_for_timeout(2500)
            shot(page, "15_chat_done.png")
            check(True, "AI 对话生成新版本完成")
            page.click(".tabs button:has-text('版本')")
            page.wait_for_timeout(400)
            shot(page, "16_versions_after_chat.png")
            n = page.locator(".vitem").count()
            check(n >= 2, "版本列表包含新版本（共 %d 个）" % n)

        # 9. 移动端宽度截图
        page.set_viewport_size({"width": 820, "height": 1100})
        page.wait_for_timeout(600)
        shot(page, "17_narrow.png")

        browser.close()

    real_errors = [e for e in errors if "favicon" not in e.lower()]
    if real_errors:
        print("CONSOLE ERRORS:")
        for e in real_errors[:20]:
            print("  -", e[:300])
    print("FAILS:", len(fails))
    for f in fails:
        print("  !", f)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
