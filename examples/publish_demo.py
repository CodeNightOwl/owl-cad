# -*- coding: utf-8 -*-
"""把 examples/ 下的整套演示脚本以管理员身份发布到运行中的 Owl-cad 实例：
每个脚本 →「我的模板」一条，并用该模板生成一个演示项目。幂等：同名模板/项目已存在则跳过。"""
import os
import sys
import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get("CF_BASE", "http://127.0.0.1:8000")
USER = os.environ.get("CF_USER", "admin")
PASS = os.environ.get("CF_PASS", "admin123")

KIT = [
    ("remote/00_assembly.py", "plastic_enclosure", "演示：遥控器-整机装配",
     "手持遥控器整套装配（后壳 / 前盖 / 按键 / 电池盖 4 件共用同一装配坐标系），160×48×18mm：2×AAA 电池仓、12 键 + 导航环 + OK + 电源键、LCD 窗、红外窗、挂绳孔"),
    ("remote/01_back_shell.py", "plastic_enclosure", "演示：遥控器-后壳",
     "遥控器后壳 160×48×16mm：壁厚 2mm，四角 M2.5 螺丝柱、4 个 PCB 支撑柱、2 条加强筋、并排 2×AAA 电池仓（围栏 + 中隔板 + 触点座）、底部检修口 + 电池盖沉台、+X 红外窗 Ø5、-X 挂绳孔 Ø4、防滑脚垫"),
    ("remote/02_front_shell.py", "plastic_enclosure", "演示：遥控器-前盖面板",
     "遥控器前盖：12 个按键孔 9.6×8.2、导航环孔 Ø21.6、LCD 窗 34×16 + 凸起边框、电源键孔 Ø6.6、LED 孔 Ø2.6、4×M3 沉孔 Ø5.6、向下止口（与后壳单边 0.25 间隙）"),
    ("remote/03_keypad.py", "plastic_enclosure", "演示：遥控器-硅胶按键",
     "遥控器硅胶按键件：整片连体（底板 + 12 个数字键帽 + 导航环 + 中间 OK 键 + 电源键），键帽高出面板 1.4mm，与前盖按键孔单边 0.3mm 装配间隙"),
    ("remote/04_battery_door.py", "plastic_enclosure", "演示：遥控器-电池盖",
     "遥控器电池盖 48×23×1.0mm：嵌入后壳底部沉台与底面平齐，两端弹性卡舌插入电池仓，底面 3 道防滑推开纹"),
    ("camera/00_assembly.py", "plastic_enclosure", "演示：摄像头-整机装配",
     "室内枪式摄像头整套装配（机身 / 镜头前盖 / 遮阳罩 / 壁装支架 4 件共用同一装配坐标系），机身 150×84×76mm，镜头朝 +X"),
    ("camera/01_front_cover.py", "plastic_enclosure", "演示：摄像头-镜头前盖",
     "摄像头前盖：Ø40 镜头凸台环（凸 3mm）+ Ø32 让位沉孔 + Ø16 通光孔、6×Ø5 红外灯孔（Ø52 分度圆）、状态灯孔 Ø3、麦克风孔 Ø2、4×M3 沉头螺丝孔、向内止口环"),
    ("camera/02_body.py", "plastic_enclosure", "演示：摄像头-机身筒壳",
     "摄像头机身筒壳 150×84×76mm：壁厚 2.5mm，前端开口朝 +X；4 根贯穿螺丝柱、4 个 PCB 支撑柱、底部 2 个 M4 支架螺柱、后端 Ø12 进线孔、底部 Ø4 排水孔、两侧 3 条散热槽"),
    ("camera/03_sunshield.py", "plastic_enclosure", "演示：摄像头-遮阳罩",
     "摄像头户外遮阳防雨罩 183×100mm：3mm 顶板前伸 30mm 挡雨檐，左右裙边 + 后端裙边，4 个 Ø4.5 固定孔，扣在机身顶部 Z=76 上"),
    ("camera/04_bracket.py", "bracket", "演示：摄像头-壁装支架",
     "摄像头壁装 L 形支架：125.5×84 托板 + 5.3mm 厚墙板（向下延伸），2 个 M4 沉头孔与机身底部螺柱对齐，4 个沉头墙孔位于托板下方"),
]


def main():
    only = sys.argv[1:]
    c = httpx.Client(base_url=BASE, verify=False, timeout=180, trust_env=False)
    r = c.post("/api/auth/login", json={"username": USER, "password": PASS})
    r.raise_for_status()
    d = r.json()
    tok = d.get("token") or d.get("access_token")
    H = {"Authorization": "Bearer " + tok}

    uts = {t["name"]: t for t in c.get("/api/user-templates", headers=H).json().get("templates", [])}
    projs = c.get("/api/projects", headers=H).json()
    pnames = {p["name"] for p in (projs.get("items") or projs.get("projects") or [])}

    ok = 0
    for rel, cat, name, desc in KIT:
        if only and not any(o in rel for o in only):
            continue
        code = open(os.path.join(HERE, rel), "r", encoding="utf-8").read()
        ut = uts.get(name)
        if ut is None:
            r = c.post("/api/user-templates", headers=H, json={"name": name, "category": cat, "description": desc, "code": code})
            if r.status_code != 200:
                print("[FAIL template] %-28s %s %s" % (rel, r.status_code, r.text[:200]))
                continue
            ut = r.json()["template"]
            print("[template] %-28s -> %s (%d params)" % (rel, ut["id"], len(ut.get("params") or ut.get("schema") or [])))
        else:
            print("[template] %-28s exists %s" % (rel, ut["id"]))
        if name in pnames:
            print("[project ] %-28s exists, skip" % name)
            ok += 1
            continue
        r = c.post("/api/projects/from-template", headers=H, json={"template_id": ut["id"], "name": name, "params": {}})
        if r.status_code != 200:
            print("[FAIL project ] %-28s %s %s" % (rel, r.status_code, r.text[:300]))
            continue
        p = r.json()
        meta = p.get("meta") or {}
        print("[project ] %-28s -> %s v%s vol=%.1fcm3 bbox=%s solids=%s" % (
            rel, p.get("id"), p.get("current_version"), (meta.get("volume") or 0) / 1000.0,
            [round(x, 1) for x in (meta.get("bbox") or [])], meta.get("solids")))
        ok += 1
    print("DONE", ok)


if __name__ == "__main__":
    main()
