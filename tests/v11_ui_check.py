# -*- coding: utf-8 -*-
"""v1.1 新增前端功能端到端检查（Playwright / 本机 Edge）。
用法：python tests/v11_ui_check.py http://127.0.0.1:8000
覆盖：命令面板、主题切换、操作日志、API Token、新建代码模板、批量生成、
      参数面板重建、分析面板、版本对比、分享（含公开只读页）、更多菜单导出备份、导入备份。
"""
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
OUT = Path(__file__).resolve().parent / "tmp" / "shots_v11"
OUT.mkdir(parents=True, exist_ok=True)
TMP = Path(__file__).resolve().parent / "tmp"
TMP.mkdir(parents=True, exist_ok=True)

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


SAMPLE_CODE = """from build123d import *

L = 100.0  # 长 (mm)
W = 60.0  # 宽 (mm)
H = 20.0  # 高 (mm)

result = Box(L, W, H)
"""


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="msedge", headless=True,
            args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"],
        )
        ctx = browser.new_context(viewport={"width": 1600, "height": 1000}, device_scale_factor=1, accept_downloads=True)
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append("PAGEERROR: " + str(e)))
        page.set_default_timeout(30000)
        page.on("dialog", lambda d: d.accept())

        # 1. 登录
        page.goto(BASE + "/", wait_until="networkidle")
        page.wait_for_selector("text=注册新账号")
        page.click('button[type="submit"]')
        page.wait_for_url(BASE + "/", timeout=20000)
        page.wait_for_selector(".head h1", timeout=20000)
        page.wait_for_timeout(500)
        check(True, "默认账号登录成功")

        # 2. 命令面板 + 主题切换
        page.keyboard.press("Control+k")
        page.wait_for_selector(".cp .cp-input", timeout=5000)
        check(page.locator(".cp-item").count() >= 3, "命令面板可通过 Ctrl+K 打开并列出命令")
        shot(page, "01_palette.png")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        check(page.locator(".cp").count() == 0, "Esc 关闭命令面板")
        page.click(".theme-wrap > .tool-btn")
        page.wait_for_selector(".tmenu .titem", timeout=5000)
        n_themes = page.locator(".tmenu .titem").count()
        page.locator(".tmenu .titem").nth(1).click()
        page.wait_for_timeout(300)
        th = page.evaluate("document.documentElement.getAttribute('data-theme')")
        check(n_themes == 4 and th == "quantum", f"主题菜单有 4 个主题且切换生效 (data-theme={th})")
        shot(page, "02_theme_quantum.png")
        # 切回默认
        page.click(".theme-wrap > .tool-btn")
        page.wait_for_selector(".tmenu .titem", timeout=5000)
        page.locator(".tmenu .titem").nth(0).click()
        page.wait_for_timeout(300)

        # 3. 操作日志
        page.click(".head button:has-text('操作日志')")
        page.wait_for_selector(".act-chips .chip", timeout=10000)
        page.wait_for_timeout(600)
        chips = page.locator(".act-chips .chip").count()
        check(chips >= 5, f"操作日志弹窗打开，筛选 chips 数量 {chips}")
        shot(page, "03_activity.png")
        page.click(".modal-foot button:has-text('关闭')")
        page.wait_for_timeout(200)

        # 4. API Token：创建 → 明文展示 → 吊销
        page.click(".head button:has-text('API Token')")
        page.wait_for_selector(".tok-form input", timeout=10000)
        page.fill(".tok-form input", "UI 测试脚本 %d" % (int(time.time()) % 100000))
        page.click(".tok-form button:has-text('生成 Token')")
        page.wait_for_selector(".tok-plain", timeout=10000)
        tok = page.locator(".tok-plain").inner_text().strip()
        check(len(tok) >= 12, f"生成 Token 并展示明文（长度 {len(tok)}）")
        shot(page, "04_token_new.png")
        check(page.locator(".tok-item").count() >= 1, "Token 出现在列表中")
        page.locator(".tok-item .tok-del").first.click()
        page.wait_for_timeout(800)
        check(page.locator(".tok-item").count() == 0, "吊销 Token 后列表清空")
        page.click(".modal-foot button:has-text('完成')")
        page.wait_for_timeout(200)

        # 5. 模板库：新建代码模板
        page.goto(BASE + "/templates", wait_until="networkidle")
        page.wait_for_selector("text=参数化模板库", timeout=15000)
        page.wait_for_timeout(400)
        check(page.locator(".head .btn:has-text('新建代码模板')").count() == 1, "模板库顶栏有「新建代码模板」按钮")
        page.click("button:has-text('新建代码模板')")
        page.wait_for_selector(".modal .batch-ta", timeout=5000)
        page.fill('.modal input[placeholder="例如：可调铰链座"]', "UI 测试方盒 %d" % (int(time.time()) % 10000))
        page.fill('.modal input[placeholder^="这个模板用来做什么"]', "端到端测试用参数化方盒")
        page.fill(".modal .batch-ta", SAMPLE_CODE)
        shot(page, "05_new_code_tpl.png")
        page.click(".modal-foot button:has-text('保存模板')")
        page.wait_for_selector(".tcard.user", timeout=15000)
        check(page.locator(".tcard.user").count() == 1, "保存后出现在「我的模板」分组")

        # 6. 批量生成
        page.click(".tcard.user")
        page.wait_for_selector(".mode-tabs .m-tab", timeout=5000)
        page.click(".mode-tabs .m-tab:has-text('批量生成')")
        page.wait_for_selector(".modal .batch-ta", timeout=5000)
        page.fill(".modal .batch-ta", "小方盒 | L=80, W=40, H=15\n大方盒 | L=120\n# 注释行忽略\n")
        shot(page, "06_batch_modal.png")
        page.click(".modal-foot button:has-text('批量生成项目')")
        page.wait_for_selector(".br-ok", timeout=180000)
        page.wait_for_timeout(300)
        n_ok = page.locator(".br-ok").count()
        check(n_ok == 2, f"批量生成返回 2 个项目 (实际 {n_ok})")
        shot(page, "07_batch_result.png")
        page.locator(".br-ok").first.click()
        page.wait_for_url("**/p/*", timeout=20000)
        page.wait_for_selector(".ws-head", timeout=15000)
        page.wait_for_timeout(3500)
        check(page.locator(".ws-body canvas").count() > 0, "批量生成的项目可正常打开并渲染 3D")

        # 7. 参数面板：调整 L 并重建 → v2
        page.click(".tabs button:has-text('参数')")
        page.wait_for_selector(".pp .pcard-num", timeout=20000)
        n_params = page.locator(".pp .pcard").count()
        check(n_params >= 3, f"参数面板列出 {n_params} 个参数")
        shot(page, "08_params.png")
        first = page.locator(".pp .pcard-num").first
        first.fill("85")
        page.wait_for_timeout(150)
        check(page.locator(".pp .pcard.dirty").count() == 1, "修改后参数卡片高亮为待应用")
        with page.expect_response(lambda r: "/params" in r.url and r.request.method == "POST", timeout=180000) as ri:
            page.click(".pp-foot button:has-text('应用并重建')")
        resp = ri.value.json()
        check(bool(resp.get("changed")) and resp.get("version", {}).get("version") == 2, "应用参数重建为 v2")
        page.wait_for_timeout(800)
        shot(page, "09_params_applied.png")

        # 8. 分析面板
        page.click(".tabs button:has-text('分析')")
        page.wait_for_selector(".ap .ring-num", timeout=90000)
        page.wait_for_timeout(600)
        score = page.locator(".ap .ring-num").first.inner_text().strip()
        digits = "".join(ch for ch in score if ch.isdigit())
        check(digits != "" and 0 <= int(digits) <= 100, f"分析面板显示评分 {score!r}")
        shot(page, "10_analysis.png")

        # 9. 版本对比
        page.click(".hactions button:has-text('对比')")
        page.wait_for_selector(".cmp-table tbody tr", timeout=30000)
        rows = page.locator(".cmp-table tbody tr").count()
        changed = page.locator(".cmp-table tbody tr.ch").count()
        check(rows > 0 and changed > 0, f"版本对比表格 {rows} 行，其中 {changed} 行有变化")
        shot(page, "11_compare.png")
        page.click(".modal-head button[title='关闭']")
        page.wait_for_timeout(300)

        # 10. 分享链接 + 二维码
        page.click(".hactions button:has-text('分享')")
        page.wait_for_selector(".sm-create", timeout=10000)
        page.click(".sm-create")
        page.wait_for_selector(".scard .sm-link", timeout=20000)
        share_url = page.locator(".scard .sm-link").first.input_value()
        check("/s/" in share_url, f"创建分享链接 {share_url}")
        page.locator(".scard button[title='显示二维码']").first.click()
        page.wait_for_timeout(700)
        check(page.locator(".scard svg, .scard canvas, .scard img").count() >= 1, "二维码已渲染")
        shot(page, "12_share_modal.png")

        # 11. 公开只读分享页（新开无登录上下文）
        pub_ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        pub = pub_ctx.new_page()
        pub.on("console", lambda m: errors.append("SHARE:" + m.text) if m.type == "error" else None)
        pub.on("pageerror", lambda e: errors.append("SHARE PAGEERROR: " + str(e)))
        pub.goto(share_url, wait_until="networkidle")
        pub.wait_for_selector(".share-page .s-title", timeout=30000)
        pub.wait_for_timeout(2500)
        check(pub.locator(".share-page canvas").count() > 0, "公开分享页渲染 3D 模型")
        n_dl = pub.locator(".s-dl").count()
        check(n_dl >= 2, f"公开分享页提供 {n_dl} 个下载文件")
        shot(pub, "13_share_public.png")
        pub.close()
        pub_ctx.close()
        page.click(".modal-head button[title='关闭']")
        page.wait_for_timeout(300)

        # 12. 更多菜单导出备份 + 入口
        page.click(".btn-more")
        page.wait_for_selector(".more-menu .mm-item", timeout=5000)
        n_extra = page.locator(".more-menu .mm-item").count()
        check(n_extra >= 4, f"更多菜单列出 {n_extra} 项（PDF/3MF/BOM/打包/另存模板/导出备份）")
        shot(page, "14_more_menu.png")
        with page.expect_download(timeout=30000) as di:
            page.click(".more-menu .mm-item:has-text('导出项目备份')")
        dl = di.value
        backup_path = TMP / "v11_backup.cadforge.json"
        dl.save_as(str(backup_path))
        size = backup_path.stat().st_size
        check(size > 500, f"导出项目备份成功 ({dl.suggested_filename}, {size} bytes)")

        # 13. 返回仪表盘 → 导入备份
        page.click(".ws-head button[title='返回项目列表']")
        page.wait_for_url(BASE + "/", timeout=15000)
        page.wait_for_selector(".pcard", timeout=10000)
        n_before = page.locator(".pcard").count()
        page.set_input_files("input.hidden-input", str(backup_path))
        page.wait_for_selector(".imp-card", timeout=30000)
        page.wait_for_timeout(400)
        imp_name = page.locator(".imp-name").inner_text().strip()
        check("恢复" in page.locator(".imp-desc, .imp-card").first.inner_text() or len(imp_name) > 0, f"导入备份弹窗显示项目「{imp_name}」")
        shot(page, "15_import_result.png")
        page.click(".modal-foot button:has-text('留在列表')")
        page.wait_for_timeout(600)
        n_after = page.locator(".pcard").count()
        check(n_after == n_before + 1, f"导入后项目数 {n_before} → {n_after}")
        shot(page, "16_dashboard_full.png")

        browser.close()

    errs = [e for e in errors if "favicon" not in e.lower()]
    if errs:
        print("CONSOLE ERRORS (%d):" % len(errs))
        for e in errs[:12]:
            print("  -", e[:240])
    print("FAILS:", len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
