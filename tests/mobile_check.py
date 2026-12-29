# -*- coding: utf-8 -*-
"""移动端 + PWA 端到端检查（Playwright，手机视口 390x844，触摸）。
用法：python tests/mobile_check.py http://127.0.0.1:8000
检查：移动布局无横向溢出、全屏弹窗、工作区面板切换、Service Worker 注册/预缓存、离线外壳、/api 不入缓存。
"""
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
OUT = Path(__file__).resolve().parent / "tmp" / "shots_mobile"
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


def no_hscroll(page, label):
    sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    check(sw <= iw + 1, f"{label} 无横向溢出 (scrollWidth={sw}, innerWidth={iw})")


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="msedge", headless=True,
            args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"],
        )
        ctx = browser.new_context(
            viewport={"width": 390, "height": 844}, device_scale_factor=2,
            is_mobile=True, has_touch=True, locale="zh-CN",
        )
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append("PAGEERROR: " + str(e)))
        page.set_default_timeout(30000)

        # 1. 登录页
        page.goto(BASE + "/", wait_until="networkidle")
        page.wait_for_selector("text=注册新账号")
        check("/login" in page.url, "未登录访问 / 跳转到登录页")
        check(page.locator(".login-left").is_hidden(), "手机端隐藏左侧品牌区")
        check(page.locator(".m-brand").is_visible(), "手机端显示顶部品牌标识")
        check(page.input_value('input[autocomplete="username"]') == "admin", "默认账号已预填")
        no_hscroll(page, "登录页")
        shot(page, "01_mobile_login.png")

        # 2. 登录 → 仪表盘
        page.click('button[type="submit"]')
        page.wait_for_url(BASE + "/", timeout=15000)
        page.wait_for_selector(".head h1", timeout=15000)
        page.wait_for_timeout(500)
        check(True, "默认账号登录成功，进入项目列表")
        no_hscroll(page, "仪表盘")
        shot(page, "02_mobile_dashboard_empty.png")

        # 用户菜单
        page.click(".topbar .user")
        page.wait_for_timeout(200)
        shot(page, "03_mobile_menu.png")
        box = page.locator(".menu").bounding_box()
        check(box is not None and box["x"] >= 0 and box["x"] + box["width"] <= 391, "用户菜单完整显示在屏幕内")
        page.click(".topbar .mask")
        page.wait_for_timeout(150)

        # 3. 新建项目（全屏弹窗）
        page.click("button:has-text('新建项目')")
        page.wait_for_selector(".modal .cat-grid", timeout=10000)
        page.wait_for_timeout(250)
        mb = page.locator(".modal").bounding_box()
        check(mb is not None and mb["width"] >= 389 and mb["height"] >= 840, f"新建项目弹窗全屏显示 ({mb})")
        no_hscroll(page, "新建项目弹窗")
        shot(page, "04_mobile_new_modal.png")
        page.click(".modal button:has-text('创建项目')")
        page.wait_for_url("**/p/*", timeout=60000)
        page.wait_for_selector(".ws-head", timeout=15000)
        page.wait_for_timeout(3500)

        # 4. 工作区：模型面板
        check(page.locator(".stage").is_visible(), "工作区默认显示 3D 模型面板")
        check(page.locator(".side").is_hidden(), "手机端对话面板默认隐藏")
        check(page.locator(".m-switch").is_visible(), "面板切换栏可见")
        check(page.locator(".ws-body canvas").count() > 0, "Three.js canvas 已挂载")
        no_hscroll(page, "工作区(模型)")
        hb = page.locator(".ws-head").bounding_box()
        check(hb is not None and hb["height"] <= 150, f"工作区顶栏紧凑不换行溢出 (height={hb['height'] if hb else None})")
        vb = page.locator(".viewer-card").bounding_box()
        check(vb is not None and vb["height"] >= 300, f"3D 视图区有足够高度 (height={vb['height'] if vb else None})")
        shot(page, "05_mobile_ws_model.png")

        # 全屏按钮（真实全屏或伪全屏兜底）
        page.click(".v-toolbar .vbtn[title='全屏查看']")
        page.wait_for_timeout(600)
        check(page.locator(".v-toolbar .vbtn[title='退出全屏']").count() > 0, "点击全屏进入全屏/伪全屏")
        shot(page, "06_mobile_ws_fullscreen.png")
        page.click(".v-toolbar .vbtn[title='退出全屏']")
        page.wait_for_timeout(500)
        if page.evaluate("!!document.fullscreenElement"):
            page.evaluate("document.exitFullscreen && document.exitFullscreen()")
            page.wait_for_timeout(400)
        check(page.locator(".v-toolbar .vbtn[title='全屏查看']").count() > 0, "再次点击退出全屏")

        # 5. 切到 AI 对话面板
        page.click(".m-switch button:has-text('AI 对话')")
        page.wait_for_timeout(300)
        check(page.locator(".side").is_visible(), "切换到 AI 对话面板")
        check(page.locator(".stage").is_hidden(), "AI 对话时隐藏 3D 面板")
        tb = page.locator(".composer .ta").bounding_box()
        sb = page.locator(".send-btn").bounding_box()
        check(tb is not None and tb["y"] + tb["height"] <= 845, f"输入框在视口内 ({tb})")
        check(sb is not None and sb["y"] + sb["height"] <= 845 and sb["x"] + sb["width"] <= 391, f"发送按钮在视口内 ({sb})")
        check(page.locator(".side .tabs").is_hidden(), "手机端隐藏侧栏旧 tabs")
        no_hscroll(page, "工作区(对话)")
        shot(page, "07_mobile_ws_chat.png")

        # 对话区输入文字（不发送）
        page.fill(".composer .ta", "把壁厚改成 2.5mm")
        page.wait_for_timeout(150)
        shot(page, "08_mobile_ws_chat_typed.png")

        # 版本 / 规格
        page.click(".m-switch button:has-text('版本')")
        page.wait_for_timeout(400)
        check(page.locator(".side .scrollpane").is_visible(), "版本面板可见")
        shot(page, "09_mobile_ws_versions.png")
        page.click(".m-switch button:has-text('规格')")
        page.wait_for_timeout(400)
        check(page.locator(".side .scrollpane").is_visible(), "规格面板可见")
        no_hscroll(page, "工作区(规格)")
        shot(page, "10_mobile_ws_spec.png")

        # 6. 2D 工程图全屏弹窗
        page.click(".m-switch button:has-text('3D 模型')")
        page.wait_for_timeout(300)
        page.click(".hactions button:has-text('2D 工程图')")
        page.wait_for_selector(".svg-modal img", timeout=20000)
        page.wait_for_timeout(600)
        sm = page.locator(".svg-modal").bounding_box()
        check(sm is not None and sm["width"] >= 389 and sm["height"] >= 840, f"2D 工程图弹窗全屏显示 ({sm})")
        no_hscroll(page, "2D 工程图弹窗")
        mb = page.locator(".svg-modal .modal-head button:has-text('下载 DXF (CAD)')").bounding_box()
        check(mb is not None and mb["x"] >= 0 and mb["x"] + mb["width"] <= 390, f"移动端弹窗 DXF 按钮完整可见 ({mb})")
        shot(page, "11_mobile_drawing.png")
        page.click(".svg-modal button[title='关闭']")
        page.wait_for_timeout(300)

        # 7. 脚本弹窗
        page.click(".hactions button:has-text('脚本')")
        page.wait_for_selector(".code-editor", timeout=10000)
        page.wait_for_timeout(300)
        ed = page.locator(".code-editor").bounding_box()
        check(ed is not None and ed["height"] >= 250, f"脚本编辑器高度足够 ({ed['height'] if ed else None})")
        check("result" in page.input_value(".code-editor"), "脚本弹窗显示当前参数化脚本")
        shot(page, "12_mobile_code.png")
        page.click(".modal button:has-text('取消')")
        page.wait_for_timeout(300)

        # 8. 返回仪表盘（有项目卡片）→ 模板库
        page.click(".ws-head button[title='返回项目列表']")
        page.wait_for_url(BASE + "/", timeout=15000)
        page.wait_for_selector(".pcard", timeout=10000)
        page.wait_for_timeout(400)
        no_hscroll(page, "仪表盘(有项目)")
        pb = page.locator(".pcard").first.bounding_box()
        check(pb is not None and pb["width"] <= 390, f"项目卡片单列铺满 ({pb['width'] if pb else None})")
        shot(page, "13_mobile_dashboard_list.png")

        page.click(".nav a:has-text('模板库')")
        page.wait_for_url("**/templates", timeout=10000)
        page.wait_for_selector(".tcard", timeout=15000)
        page.wait_for_timeout(400)
        no_hscroll(page, "模板库")
        shot(page, "14_mobile_templates.png")

        page.click(".tcard >> nth=0")
        page.wait_for_selector(".modal .form-grid", timeout=10000)
        page.wait_for_timeout(300)
        tm = page.locator(".modal").bounding_box()
        check(tm is not None and tm["width"] >= 389 and tm["height"] >= 840, f"模板参数弹窗全屏显示 ({tm})")
        no_hscroll(page, "模板参数弹窗")
        shot(page, "15_mobile_template_modal.png")
        page.click(".modal button:has-text('取消')")
        page.wait_for_timeout(300)

        # 9. PWA：manifest / 图标 / MIME
        info = page.evaluate("""async () => {
            const m = await fetch('/manifest.webmanifest');
            const j = await m.json();
            const icon = await fetch('/icons/icon-192.png');
            const swr = await fetch('/sw.js');
            return {
                ct: m.headers.get('content-type'), name: j.name, display: j.display,
                icons: (j.icons || []).length, iconOk: icon.ok, iconType: icon.headers.get('content-type'),
                swOk: swr.ok, swType: swr.headers.get('content-type'),
                manifestLink: !!document.querySelector('link[rel="manifest"]'),
                theme: document.querySelector('meta[name="theme-color"]')?.content,
            };
        }""")
        print("  manifest:", info)
        check(info["manifestLink"] and info["display"] == "standalone" and info["icons"] >= 4, "manifest 已链接且为 standalone 应用 + 4 个图标")
        check("manifest+json" in (info["ct"] or ""), f"manifest Content-Type 正确 ({info['ct']})")
        check(info["iconOk"] and "image/png" in (info["iconType"] or ""), "PWA 图标可访问且为 PNG")
        check(info["swOk"] and "javascript" in (info["swType"] or ""), f"sw.js 可访问且 MIME 正确 ({info['swType']})")

        # 10. Service Worker 注册并接管页面
        page.evaluate("navigator.serviceWorker.ready.then(() => true)")
        page.wait_for_function("!!navigator.serviceWorker.controller", timeout=20000)
        sw_state = page.evaluate("""async () => {
            const reg = await navigator.serviceWorker.getRegistration();
            const keys = await caches.keys();
            const out = { scope: reg && reg.scope, keys, cached: [], apiCached: [] };
            for (const k of keys) {
                const c = await caches.open(k);
                for (const r of await c.keys()) {
                    const p = new URL(r.url).pathname;
                    if (k !== 'cadforge-meta') out.cached.push(p);
                    if (p.startsWith('/api/')) out.apiCached.push(p);
                }
            }
            return out;
        }""")
        print("  sw:", sw_state["scope"], sw_state["keys"])
        check(any(k.startswith("cadforge-") and k != "cadforge-meta" for k in sw_state["keys"]), f"SW 已创建应用外壳缓存 ({sw_state['keys']})")
        check("/index.html" in sw_state["cached"], "缓存包含 index.html")
        check(any(p.startswith("/assets/index-") and p.endswith(".js") for p in sw_state["cached"]), "缓存包含入口 JS 包")
        check(any("WorkspaceView" in p for p in sw_state["cached"]), "缓存包含懒加载路由分包（WorkspaceView）")
        check(len(sw_state["apiCached"]) == 0, f"缓存中不含任何 /api/ 数据 ({sw_state['apiCached'][:5]})")
        check(any(p.startswith("/icons/icon-512") for p in sw_state["cached"]), "缓存包含 PWA 图标")
        print("  cached:", sorted(sw_state["cached"]))

        # 11. 离线：仍能加载应用外壳；/api 请求失败而不是命中缓存
        ctx.set_offline(True)
        page.goto(BASE + "/templates", wait_until="domcontentloaded")
        page.wait_for_selector("#app > *", timeout=10000)
        page.wait_for_timeout(800)
        txt = page.inner_text("body")
        check("CADForge" in txt or "登录" in txt or "模板" in txt, "离线刷新后仍渲染应用外壳")
        api_offline = page.evaluate("fetch('/api/health').then(r => 'HTTP ' + r.status).catch(() => 'network-error')")
        check(api_offline in ("network-error", "HTTP 503", "HTTP 504"), f"离线时 /api 不命中缓存 ({api_offline})")
        shot(page, "16_mobile_offline.png")

        ctx.set_offline(False)
        page.goto(BASE + "/", wait_until="networkidle")
        page.wait_for_timeout(600)
        check(page.locator(".topbar").count() > 0, "恢复网络后应用正常")

        browser.close()

    real_errors = [e for e in errors if "favicon" not in e.lower()]
    # 离线阶段 /api 失败导致的 console error 属于预期
    real_errors = [e for e in real_errors if "ERR_INTERNET_DISCONNECTED" not in e and "Failed to load resource" not in e]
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
