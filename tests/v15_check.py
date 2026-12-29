# -*- coding: utf-8 -*-
"""v1.4/v1.5 工艺增强接口测试：注塑 DFM / 3D 打印摆向与切片 / 套料排版与 CAM 刀路 /
标准件库 / 公差分析 / 有限元 / 拓扑优化与晶格 / ECAD 板壳配合 / 2D 导入与图片转模型 /
AI 识图 / 高级工程图 / 运动仿真 / 实时协同 / 钣金成形与展开 / 自主设计 Agent /
GLB/GLTF/USDZ/OBJ 导出与分享页 AR。"""
import base64
import io
import json
import os
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="owl_v15_")
os.environ["CADFORGE_DATA_DIR"] = TMP
os.environ.pop("CADFORGE_AI_URL", None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

FAILS = []


def check(cond, msg):
    if cond:
        print("  ok  -", msg)
    else:
        print("  FAIL-", msg)
        FAILS.append(msg)


def auth(tok):
    return {"Authorization": "Bearer " + tok}


BOX_CODE = (
    "from build123d import *\n\n"
    "result = Box(80, 50, 8)\n"
    "result = fillet(result.edges(), radius=3)\n"
    "result = result - Cylinder(4, 20)\n"
)


def mkproj(c, A, name, code=None, category="mechanical"):
    r = c.post("/api/projects", headers=A, json={"name": name, "category": category})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    if code:
        r = c.post("/api/projects/%s/code/apply" % pid, headers=A, json={"code": code, "note": "初始脚本"})
        assert r.status_code == 200, r.text[:400]
    return pid


def make_dxf_text():
    import ezdxf

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (80, 0), (80, 50), (0, 50)], close=True)
    msp.add_lwpolyline([(100, 0), (140, 0), (140, 30), (100, 30)], close=True)
    msp.add_circle((170, 25), 10)
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue()


def make_png():
    from PIL import Image, ImageDraw

    im = Image.new("L", (48, 48), 0)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 47, 47), fill=40)
    d.rectangle((10, 10, 37, 16), fill=240)
    d.rectangle((20, 10, 27, 37), fill=240)
    b = io.BytesIO()
    im.save(b, format="PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode("ascii")


def main():
    with TestClient(app) as c:
        import app.config as _cfg
        import app.llm as _llm

        _cfg.load_ai_config = lambda: {"url": "", "api_key": ""}
        r = c.get("/api/health")
        check(r.status_code == 200 and r.json()["version"] == "1.5.0", "health version 1.5.0: %s" % r.json().get("version"))
        ta = c.post("/api/auth/register", json={"username": "alice", "password": "secret123"}).json()["token"]
        tb = c.post("/api/auth/register", json={"username": "bob", "password": "secret456"}).json()["token"]
        A, B = auth(ta), auth(tb)

        # 准备：带孔板盒项目
        pid = mkproj(c, A, "工艺板", BOX_CODE)
        info = c.get("/api/projects/%s" % pid, headers=A).json()
        ver_box = info["current"]["version"]
        check(ver_box >= 2 and info["meta"].get("volume", 0) > 20000, "box project created v%d vol=%.1f" % (ver_box, info["meta"].get("volume", 0)))
        check(c.post("/api/projects/%s/dfm/mold" % pid, headers=B, json={}).status_code == 404, "other user cannot access project")

        # ═════════ ① 注塑 DFM ═════════
        print("== dfm mold ==")
        r = c.post("/api/projects/%s/dfm/mold" % pid, headers=A, json={"draft_min": 1.0, "max_wall": 4.0, "min_wall": 0.8})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and isinstance(j.get("candidates"), list) and (j.get("best") or {}).get("direction") and j.get("boss_checks") is not None and "tips" in j,
              "dfm/mold analyze: %s" % (r.text[:160] if r.status_code != 200 else "score=%s best=%s" % (j.get("score"), (j.get("best") or {}).get("score"))))
        check(j.get("version") == ver_box, "dfm/mold carries version")
        r0 = c.post("/api/projects/%s/dfm/mold" % pid, headers=A, json={"version": 9999})
        check(r0.status_code in (400, 404), "dfm/mold missing version rejected (%d)" % r0.status_code)

        # ═════════ ② 3D 打印 ═════════
        print("== print3d ==")
        r = c.get("/api/projects/%s/print3d/slicers" % pid, headers=A)
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and isinstance(j.get("slicers"), list), "print3d slicers list")
        r = c.post("/api/projects/%s/print3d/analyze" % pid, headers=A, json={"limit": 8})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and len(j.get("candidates") or []) >= 1 and "best_tris" not in j,
              "print3d orient analysis: %s" % (r.text[:160] if r.status_code != 200 else "cands=%d best=%s" % (len(j.get("candidates") or []), (j.get("best") or {}).get("index"))))
        check(isinstance(j.get("slicers"), list) and j.get("version") == ver_box, "print3d analyze extras")
        r = c.post("/api/projects/%s/print3d/slice" % pid, headers=A, json={})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and "ok" in j and j.get("version") == ver_box, "print3d slice response (%s)" % ("ok" if j.get("ok") else j.get("reason", "")[:40]))

        # ═════════ ③ 套料排版 & CAM ═════════
        print("== nest & cam ==")
        dxf_text = make_dxf_text()
        r = c.post("/api/projects/%s/nest" % pid, headers=A, json={"dxf_text": dxf_text, "sheet_w": 300, "sheet_h": 200})
        j = r.json() if r.status_code == 200 else {}
        sheets = (j.get("result") or {}).get("sheets") or []
        check(r.status_code == 200 and j.get("ok") and len(sheets) >= 1 and sheets[0].get("placed") == 3 and len(sheets[0].get("placements") or []) == 3,
              "nest 3 parts on sheet: %s" % (r.text[:200] if r.status_code != 200 else "sheets=%d placed=%d" % (len(sheets), len((sheets[0] if sheets else {}).get("placements") or []))))
        check(j.get("svg_url") and j.get("dxf_url"), "nest svg/dxf urls")
        rs = c.get(j.get("svg_url", "/x"), headers=A)
        check(rs.status_code == 200 and "<svg" in rs.text, "nest svg served")
        rd = c.get(j.get("dxf_url", "/x"), headers=A)
        check(rd.status_code == 200 and "SECTION" in rd.text, "nest dxf served")
        r = c.post("/api/projects/%s/nest" % pid, headers=A, json={"sheet_w": 300, "sheet_h": 200})
        check(r.status_code == 404, "nest without source dxf -> 404 (%d)" % r.status_code)
        r = c.post("/api/projects/%s/cam" % pid, headers=A, json={"source": "nest", "tool_d": 3.175, "depth": 3.0, "stepdown": 1.0})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and "G" in j.get("gcode", "") and (j.get("info") or {}).get("passes", 0) >= 1,
              "cam from nest: %s" % (r.text[:200] if r.status_code != 200 else "passes=%s loops=%s" % ((j.get("info") or {}).get("passes"), (j.get("info") or {}).get("loops"))))
        check("<svg" in j.get("svg", ""), "cam toolpath svg")
        check(c.get(j.get("nc_url", "/x"), headers=A).status_code == 200, "cam nc download")
        r = c.post("/api/projects/%s/cam" % pid, headers=A, json={"source": "dxf", "dxf_text": dxf_text, "post": "linuxcnc"})
        j2 = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j2.get("ok") and j2["params"]["post"] == "linuxcnc", "cam from dxf linuxcnc")
        r = c.post("/api/projects/%s/cam" % pid, headers=A, json={"source": "version"})
        check(r.status_code == 404, "cam version without flat.dxf -> 404 (%d)" % r.status_code)
        r = c.post("/api/projects/%s/cam" % pid, headers=A, json={"source": "nest"}, data=None)
        check(r.status_code == 200 or r.status_code == 400, "cam nest still valid without body extras")

        # ═════════ ④ 标准件库 ═════════
        print("== stdparts ==")
        r = c.get("/api/projects/%s/stdparts" % pid, headers=A)
        j = r.json() if r.status_code == 200 else {}
        groups = j.get("groups") or []
        keys = [g.get("key") for g in groups]
        check(r.status_code == 200 and j.get("ok") and len(groups) >= 8 and "hex_bolt" in keys and "bearing" in keys,
              "stdparts catalog groups=%d" % len(groups))
        check(all(g.get("fields") for g in groups), "stdparts groups have fields")
        r = c.post("/api/projects/%s/stdparts" % pid, headers=A, json={"group": "hex_bolt", "size": "M6", "length": 20})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and "Box" not in j.get("code", "")[:0] and j.get("preview", {}).get("stl_url"),
              "stdparts build hex_bolt preview: %s" % (r.text[:200] if r.status_code != 200 else j.get("spec", "")[:50]))
        r = c.post("/api/projects/%s/stdparts" % pid, headers=A, json={"group": "nope"})
        check(r.status_code == 400, "stdparts unknown group 400")
        p_std = mkproj(c, A, "标准件装配")
        r = c.post("/api/projects/%s/stdparts" % p_std, headers=A, json={"group": "bearing", "size": "608", "apply": True})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and j.get("stdpart", {}).get("group") == "bearing" and (j.get("version") or {}).get("version", 0) >= 2,
              "stdparts apply bearing -> new version: %s" % (r.text[:200] if r.status_code != 200 else "v%s" % (j.get("version") or {}).get("version")))
        r = c.post("/api/projects/%s/stdparts" % pid, headers=A, json={"group": "gear", "params": {"module": 1.5, "teeth": 20, "width": 12, "bore": 6}})
        check(r.status_code == 200 and r.json().get("ok"), "stdparts gear params: %s" % (r.text[:160] if r.status_code != 200 else "ok"))

        # ═════════ ⑤ 公差分析 ═════════
        print("== tolerance ==")
        stack = {"dims": [
            {"name": "孔1", "nominal": 20.0, "plus": 0.1, "minus": 0.1, "dist": "normal"},
            {"name": "孔2", "nominal": 15.0, "plus": 0.05, "minus": 0.05, "dist": "uniform"},
            {"name": "间隙", "nominal": 5.0, "plus": 0.2, "minus": 0.1, "dist": "triangular", "sens": -1},
        ], "target": {"nominal": 0.0, "plus": 0.3, "minus": 0.3}}
        r = c.post("/api/projects/%s/tolerance" % pid, headers=A, json={"stack": stack, "samples": 8000})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and j.get("summary") and "wc" in j and "rss" in j and "mc" in j,
              "tolerance analyze: %s" % (r.text[:200] if r.status_code != 200 else str(j.get("summary"))[:60]))
        r = c.post("/api/projects/%s/tolerance" % pid, headers=A, json={"stack": [{"name": "a", "nominal": 10, "plus": 0.1, "minus": 0.1}]})
        check(r.status_code == 200 and r.json().get("ok"), "tolerance list stack")
        r = c.post("/api/projects/%s/tolerance" % pid, headers=A, json={"stack": []})
        check(r.status_code == 400, "tolerance empty stack 400")

        # ═════════ ⑥ 有限元 ═════════
        print("== fea ==")
        r = c.get("/api/projects/%s/fea/materials" % pid, headers=A)
        j = r.json() if r.status_code == 200 else {}
        mats = [m.get("key") for m in (j.get("materials") or [])]
        check(r.status_code == 200 and j.get("ok") and "pla" in mats and "steel" in mats and j.get("faces"),
              "fea materials=%s" % mats)
        r = c.post("/api/projects/%s/fea" % pid, headers=A, json={"material": "pla", "max_elems": 500, "force": [0, 0, -20]})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and j.get("max_disp", 0) > 0 and j.get("max_vm_mpa", 0) > 0 and "verdict" in j,
              "fea analyze: %s" % (r.text[:200] if r.status_code != 200 else "disp=%.5f vm=%.2f sf=%.2f %s" % (j.get("max_disp", 0), j.get("max_vm_mpa", 0), j.get("safety_factor", 0), j.get("verdict"))))
        r = c.post("/api/projects/%s/fea" % pid, headers=A, json={"material": "nope"})
        check(r.status_code == 400, "fea unknown material 400")

        # ═════════ ⑦ 拓扑优化 & 晶格 ═════════
        print("== topopt & lattice ==")
        r = c.post("/api/projects/%s/topopt" % pid, headers=A, json={"vol_frac": 0.55, "max_elems": 320, "iterations": 5, "fixed": "x-", "force": [0, 0, -10]})
        j = r.json() if r.status_code == 200 else {}
        pv = j.get("preview") or {}
        check(r.status_code == 200 and j.get("ok") and "tris" not in (j.get("result") or {}) and pv.get("stl_url"),
              "topopt: %s" % (r.text[:200] if r.status_code != 200 else "solid=%s vol=%s" % ((j.get("result") or {}).get("solid_elements"), (j.get("result") or {}).get("volume_mm3"))))
        check(c.get(pv.get("stl_url", "/x"), headers=A).status_code == 200, "topopt preview STL")
        r = c.post("/api/projects/%s/lattice" % pid, headers=A, json={"kind": "gyroid", "cell": 20, "thickness": 4.0, "max_dim": 24})
        j = r.json() if r.status_code == 200 else {}
        pv = j.get("preview") or {}
        check(r.status_code == 200 and j.get("ok") and pv.get("stl_url") and "tris" not in (j.get("result") or {}),
              "lattice: %s" % (r.text[:200] if r.status_code != 200 else "tris=%s" % (j.get("result") or {}).get("tri_count")))
        check(c.get(pv.get("stl_url", "/x"), headers=A).status_code == 200, "lattice preview STL")

        # ═════════ ⑧ ECAD ═════════
        print("== ecad ==")
        r = c.get("/api/projects/%s/ecad" % pid, headers=A)
        check(r.status_code == 200 and r.json().get("ok") and r.json().get("pcb") is None, "ecad initial empty")
        r = c.post("/api/projects/%s/ecad/analyze" % pid, headers=A, json={})
        check(r.status_code == 400, "ecad analyze before import 400")
        r = c.post("/api/projects/%s/ecad/demo" % pid, headers=A)
        j = r.json() if r.status_code == 200 else {}
        pcb = j.get("pcb") or {}
        check(r.status_code == 200 and j.get("ok") and pcb.get("board", {}).get("w", 0) > 0 and len(pcb.get("footprints") or []) >= 4 and len(pcb.get("holes") or []) >= 2,
              "ecad demo pcb: %s" % (r.text[:200] if r.status_code != 200 else "board=%sx%s footprints=%d holes=%d" % (pcb.get("board", {}).get("w"), pcb.get("board", {}).get("h"), len(pcb.get("footprints") or []), len(pcb.get("holes") or []))))
        r = c.post("/api/projects/%s/ecad/analyze" % pid, headers=A, json={"enclosure": {"w": 80, "h": 60, "d": 25}, "clearance": 0.5, "standoff": 3.0, "wall": 2.0})
        j = r.json() if r.status_code == 200 else {}
        an = j.get("result") or {}
        check(r.status_code == 200 and j.get("ok") and isinstance(an.get("checks"), list) and len(an.get("checks")) >= 3,
              "ecad analyze: %s" % (r.text[:200] if r.status_code != 200 else "checks=%d warn=%d" % (len(an.get("checks") or []), len(an.get("warnings") or []))))
        r = c.get("/api/projects/%s/ecad/board.dxf" % pid, headers=A)
        check(r.status_code == 200 and "SECTION" in r.text, "ecad board.dxf")
        r = c.get("/api/projects/%s/ecad/board.svg" % pid, headers=A)
        check(r.status_code == 200 and "<svg" in r.text, "ecad board.svg")
        g = c.get("/api/projects/%s/ecad" % pid, headers=A).json()
        check(g.get("saved") is True and g.get("enclosure", {}).get("w") == 80, "ecad settings persisted")
        r = c.post("/api/projects/%s/ecad/parse" % pid, headers=A, json={"text": "not a kicad file"})
        check(r.status_code == 400, "ecad parse invalid 400")
        r = c.post("/api/projects/%s/ecad/parse" % pid, headers=A, json={"text": ""})
        check(r.status_code == 400, "ecad parse empty 400")

        # ═════════ ⑨ 2D 导入 & 图片转模型 & AI 识图 ═════════
        print("== import 2d / image ==")
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="40mm" viewBox="0 0 60 40">'
               '<rect x="0" y="0" width="60" height="40"/>'
               '<circle cx="20" cy="20" r="6"/>'
               '<path d="M 40 15 L 52 15 L 46 29 Z"/></svg>')
        r = c.post("/api/projects/%s/import/2d" % pid, headers=A, json={"kind": "svg", "text": svg, "thickness": 4})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and j.get("loops") == 3 and j.get("info", {}).get("parts") == 1 and (j.get("info", {}).get("part_list") or [{}])[0].get("holes") == 2 and j.get("preview", {}).get("stl_url"),
              "import 2d svg: %s" % (r.text[:200] if r.status_code != 200 else "loops=%s info=%s" % (j.get("loops"), j.get("info"))))
        r = c.post("/api/projects/%s/import/2d" % pid, headers=A, json={"kind": "dxf", "dxf_b64": base64.b64encode(dxf_text.encode("utf-8")).decode("ascii"), "thickness": 3, "apply": True})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and j.get("loops", 0) == 3 and (j.get("version") or {}).get("version", 0) > ver_box,
              "import 2d dxf apply: %s" % (r.text[:200] if r.status_code != 200 else "loops=%s v=%s" % (j.get("loops"), (j.get("version") or {}).get("version"))))
        r = c.post("/api/projects/%s/import/2d" % pid, headers=A, json={"kind": "svg", "text": "<svg xmlns='http://www.w3.org/2000/svg'><line x1='0' y1='0' x2='10' y2='10'/></svg>"})
        check(r.status_code == 400, "import 2d no closed loop 400")
        png = make_png()
        r = c.post("/api/projects/%s/image-to-model" % pid, headers=A, json={"image": png, "mode": "relief", "width_mm": 40, "max_height": 3, "max_px": 40})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and j.get("info", {}).get("triangles", 0) > 100 and j.get("preview", {}).get("stl_url"),
              "image-to-model relief: %s" % (r.text[:200] if r.status_code != 200 else "tris=%s" % (j.get("info") or {}).get("triangles")))
        r = c.post("/api/projects/%s/image-to-model" % pid, headers=A, json={"image": png, "mode": "plate", "width_mm": 40, "max_height": 2, "base": 1.5, "max_px": 40})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and j.get("info", {}).get("mode") == "plate", "image-to-model plate")
        r = c.post("/api/projects/%s/image-to-model" % pid, headers=A, json={"image": "data:image/png;base64,AAAA"})
        check(r.status_code == 400, "image-to-model bad image 400")
        # AI 识图：未配置 → 400；模拟配置 + 视觉模型 → 200
        r = c.post("/api/projects/%s/ai/image-to-model" % pid, headers=A, json={"image": png, "message": "做成铭牌"})
        check(r.status_code == 400 and "未配置" in r.text, "ai image unconfigured 400")
        orig_cfg, orig_vis = _cfg.load_ai_config, _llm.llm_vision
        try:
            _cfg.load_ai_config = lambda: {"url": "http://127.0.0.1:9", "api_key": "test-key", "model": "vision"}
            _llm.llm_vision = lambda prompt, image, **kw: {"reply": "识别为 T 形铭牌，建议平面凸起", "mode": "plate", "width_mm": 45,
                                                           "max_height": 2.5, "base": 1.2, "invert": False, "threshold": 128}
            r = c.post("/api/projects/%s/ai/image-to-model" % pid, headers=A, json={"image": png, "message": "做成铭牌"})
            j = r.json() if r.status_code == 200 else {}
            check(r.status_code == 200 and j.get("ok") and j.get("params", {}).get("mode") == "plate" and j.get("preview", {}).get("stl_url") and "铭牌" in j.get("reply", ""),
                  "ai image-to-model mocked: %s" % (r.text[:200] if r.status_code != 200 else "params=%s" % j.get("params")))
            def _bad_vis(*a, **k):
                raise RuntimeError("upstream timeout")
            _llm.llm_vision = _bad_vis
            r = c.post("/api/projects/%s/ai/image-to-model" % pid, headers=A, json={"image": png})
            check(r.status_code == 502, "ai image upstream error -> 502 (%d)" % r.status_code)
        finally:
            _cfg.load_ai_config, _llm.llm_vision = orig_cfg, orig_vis

        # ═════════ ⑩ 高级工程图 ═════════
        print("== drawing adv ==")
        r = c.get("/api/projects/%s/drawing-adv" % pid, headers=A)
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and j.get("spec") and len(j.get("views") or []) >= 4 and j.get("scales"),
              "drawing-adv GET: views=%s" % [v.get("key") for v in (j.get("views") or [])])
        spec = j.get("spec") or {}
        spec2 = dict(spec)
        spec2["title"] = "工艺板（测试）"
        r = c.post("/api/projects/%s/drawing-adv" % pid, headers=A, json={"spec": spec2, "version": ver_box})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and "<svg" in j.get("svg", "") and len(j.get("pages") or []) >= 2 and len(j.get("holes") or []) >= 1,
              "drawing-adv POST: %s" % (r.text[:200] if r.status_code != 200 else "pages=%d holes=%d gdt=%d" % (len(j.get("pages") or []), len(j.get("holes") or []), len(j.get("gdt") or []))))
        check(c.get(j.get("svg_url", "/x"), headers=A).status_code == 200, "drawing-adv preview svg")
        check(c.get(j.get("dxf_url", "/x"), headers=A).status_code == 200, "drawing-adv preview dxf")
        r = c.get("/api/projects/%s/drawing-adv.svg" % pid, headers=A, params={"version": ver_box})
        check(r.status_code == 200 and "<svg" in r.text, "drawing-adv.svg live")
        r = c.get("/api/projects/%s/drawing-adv.dxf" % pid, headers=A, params={"version": ver_box})
        check(r.status_code == 200 and "SECTION" in r.text, "drawing-adv.dxf live")
        g = c.get("/api/projects/%s/drawing-adv" % pid, headers=A)
        check(g.status_code == 200 and g.json()["spec"].get("title") == "工艺板（测试）", "drawing-adv spec saved")

        # ═════════ ⑪ 运动仿真 ═════════
        print("== motion ==")
        r = c.put("/api/projects/%s/assembly" % pid, headers=A, json={"items": [
            {"id": "ia", "name": "底板", "project": pid, "version": ver_box, "x": 0, "y": 0, "z": 0},
            {"id": "ib", "name": "滑块", "project": pid, "version": ver_box, "x": 120, "y": 0, "z": 0},
        ], "mates": []})
        check(r.status_code == 200, "assembly put for motion: %s" % (r.text[:160] if r.status_code != 200 else "ok"))
        r = c.get("/api/projects/%s/assembly/motion" % pid, headers=A)
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and j.get("count") == 2 and len(j.get("drivers_rotate") or []) >= 1 and len(j.get("drivers_explode") or []) >= 1,
              "motion GET: items=%d drivers_rotate=%d drivers_explode=%d" % (len(j.get("items") or []), len(j.get("drivers_rotate") or []), len(j.get("drivers_explode") or [])))
        r = c.post("/api/projects/%s/assembly/motion" % pid, headers=A, json={"kind": "rotate", "frames": 6, "size": 260, "duration": 100})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and j.get("gif_url") and (j.get("frames") or 0) == 6 and j.get("has_collision") is False,
              "motion rotate sim: %s" % (r.text[:200] if r.status_code != 200 else "frames=%s coll=%s kb=%s" % (j.get("frames"), j.get("has_collision"), j.get("gif_kb"))))
        rg = c.get(j.get("gif_url", "/x"), headers=A)
        check(rg.status_code == 200 and rg.content[:4] == b"GIF8", "motion gif served (%d bytes)" % len(rg.content))
        r = c.post("/api/projects/%s/assembly/motion" % pid, headers=A, json={"kind": "explode", "frames": 5, "size": 240})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and j.get("frames") == 5 and "timeline" in j, "motion explode sim")
        r = c.post("/api/projects/%s/assembly/motion" % pid, headers=A, json={"drivers": [{"item": "nope", "kind": "rotate", "axis": "z", "from": 0, "to": 90}], "frames": 4})
        check(r.status_code in (200, 400), "motion unknown driver handled (%d)" % r.status_code)
        g = c.get("/api/projects/%s/assembly/motion" % pid, headers=A).json()
        check(g.get("last") and g["last"].get("gif_url"), "motion last saved")
        p_noasm = mkproj(c, A, "空装配")
        r = c.post("/api/projects/%s/assembly/motion" % p_noasm, headers=A, json={"frames": 4})
        check(r.status_code == 400, "motion empty assembly 400")

        # ═════════ ⑫ 实时协同 ═════════
        print("== collab ==")
        r = c.get("/api/projects/%s/collab/members" % pid, headers=A)
        check(r.status_code == 200 and r.json().get("ok") and r.json().get("members") == [], "collab members empty")
        check(c.get("/api/projects/%s/collab/members" % pid, headers=B).status_code == 404, "collab members other user 404")
        url_a = "/api/projects/%s/collab?token=%s&tab=mesh" % (pid, ta)
        url_b = "/api/projects/%s/collab?token=%s&tab=sketch" % (pid, ta)  # 同一用户第二个标签页
        with c.websocket_connect(url_a) as wa:
            init = wa.receive_json()
            check(init.get("type") == "init" and init.get("you") and len(init.get("members") or []) == 1 and init.get("lock") is None,
                  "ws init: %s" % init.get("type"))
            wa.send_json({"type": "ping"})
            check(wa.receive_json().get("type") == "pong", "ws ping/pong")
            with c.websocket_connect(url_b) as wb:
                ib = wb.receive_json()
                check(ib.get("type") == "init" and len(ib.get("members") or []) == 2, "ws second member init sees 2")
                pa = wa.receive_json()
                check(pa.get("type") == "presence" and len(pa.get("members") or []) == 2 and (pa.get("joined") or {}).get("name") == "alice",
                      "ws presence join broadcast")
                wa.send_json({"type": "chat", "text": "你好，协同测试"})
                ca = wa.receive_json()
                cb = wb.receive_json()
                check(ca.get("type") == "chat" and ca.get("text") == "你好，协同测试" and cb.get("type") == "chat" and cb.get("name") == "alice",
                      "ws chat broadcast to both")
                wa.send_json({"type": "lock", "target": "feature:3"})
                la = wa.receive_json()
                lb = wb.receive_json()
                check(la.get("type") == "lock" and la.get("target") == "feature:3" and lb.get("type") == "lock", "ws lock broadcast")
                wb.send_json({"type": "lock", "target": "feature:3"})
                dn = wb.receive_json()
                check(dn.get("type") == "lock_denied" and dn.get("holder") == "alice", "ws lock denied to second member")
                wa.send_json({"type": "unlock"})
                ua = wa.receive_json()
                ub = wb.receive_json()
                check(ua.get("type") == "unlock" and ub.get("type") == "unlock", "ws unlock broadcast")
                wb.send_json({"type": "tab", "tab": "drawing"})
                ta_msg = wa.receive_json()
                check(ta_msg.get("type") == "tab" and ta_msg.get("tab") == "drawing", "ws tab broadcast")
                wb.send_json({"type": "cursor", "cursor": {"x": 1, "y": 2}})
                cur = wa.receive_json()
                check(cur.get("type") == "cursor" and cur.get("cursor") == {"x": 1, "y": 2}, "ws cursor broadcast")
                wb.send_json({"type": "sync", "data": {"op": "pan", "x": 5}})
                sy = wa.receive_json()
                check(sy.get("type") == "sync" and (sy.get("data") or {}).get("x") == 5, "ws sync broadcast")
                # 轮到 b 读它自己 tab/cursor/sync 不会收到（exclude）、也不会收到 lock 回显外的消息；直接检查成员列表
                m = c.get("/api/projects/%s/collab/members" % pid, headers=A).json().get("members") or []
                check(len(m) == 2, "collab members polling shows 2")
            left = wa.receive_json()
            check(left.get("type") == "presence" and len(left.get("members") or []) == 1 and (left.get("left") or {}).get("name") == "alice",
                  "ws presence leave broadcast")
        hist = None
        with c.websocket_connect(url_b) as wb:
            ib = wb.receive_json()
            hist = ib.get("history") or []
            check(len(hist) >= 1 and hist[-1].get("text") == "你好，协同测试", "ws chat history persisted (%d)" % len(hist))
        try:
            with c.websocket_connect("/api/projects/%s/collab?token=bad" % pid) as wbad:
                wbad.receive_json()
            check(False, "ws bad token should be rejected")
        except Exception:
            check(True, "ws bad token rejected")

        # ═════════ ⑬ 钣金成形校核 & 展开图 ═════════
        print("== sheet forming / unfold ==")
        payload = {"thickness": 1.5, "material": "spcc", "louvers": [{"length": 20, "width": 5, "count": 3}],
                   "bridges": [{"length": 12, "width": 4, "count": 2}],
                   "pem": [{"thread": "M3", "type": "nut", "sheet_t": 1.5}, {"thread": "M4", "type": "stud", "sheet_t": 0.8}],
                   "countersinks": [{"screw": "M4", "kind": "csink"}, {"screw": "M4", "kind": "cbore"}],
                   "reliefs": [{"t": 1.5, "r": 1.5, "kind": "round"}],
                   "hems": [{"length": 20, "t": 1.5}]}
        r = c.post("/api/projects/%s/sheet/forming-calc" % pid, headers=A, json=payload)
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and len(j.get("louvers") or []) == 1 and len(j.get("pem") or []) == 2 and len(j.get("countersinks") or []) == 2,
              "forming-calc: %s" % (r.text[:200] if r.status_code != 200 else "keys=%s warns=%d" % (sorted(k for k in j.keys() if isinstance(j[k], list)), len(j.get("warnings") or []))))
        check(any(not row.get("ok") for row in (j.get("pem") or [])), "forming-calc flags thin pem sheet")
        import app.sheet_adv as _sa
        table = _sa.default_table(1.5, "spcc")
        table["bends"] = [
            {"name": "边1", "angle": 90, "direction": "up", "flange_a": 60, "flange_b": 40, "pos": 40},
            {"name": "边2", "angle": 90, "direction": "down", "flange_a": 30, "flange_b": 20, "pos": 90},
        ]
        table["blank_w"] = 120
        r = c.post("/api/projects/%s/sheet/unfold" % pid, headers=A, json={"table": table})
        j = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and j.get("ok") and len((j.get("unfold") or {}).get("lines") or []) == 2 and "<svg" in j.get("svg", ""),
              "sheet unfold: %s" % (r.text[:200] if r.status_code != 200 else "blank=%sx%s" % ((j.get("unfold") or {}).get("blank_w"), (j.get("unfold") or {}).get("blank_h"))))
        r = c.get("/api/projects/%s/sheet/unfold.dxf" % pid, headers=A)
        check(r.status_code == 200 and "SECTION" in r.text and "FOLD-TEXT" in r.text, "sheet unfold.dxf")
        r = c.get("/api/projects/%s/sheet/unfold.svg" % pid, headers=A)
        check(r.status_code == 200 and "<svg" in r.text, "sheet unfold.svg")
        r = c.post("/api/projects/%s/sheet/forming-calc" % pid, headers=A, json={"payload": {"thickness": 2.0}})
        check(r.status_code == 200 and r.json().get("thickness") == 2.0, "forming-calc unwraps nested payload")

        # ═════════ ⑭ 自主设计 Agent ═════════
        print("== agent ==")
        p_ag = mkproj(c, A, "Agent 项目", BOX_CODE)
        calls = {"n": 0}
        EDIT_CODE = "from build123d import *\n\nresult = Box(50, 30, 12)\nresult = fillet(result.edges(), radius=2)\n"

        def fake_llm(messages, max_tokens=4000, json_mode=True, model=None):
            calls["n"] += 1
            if calls["n"] % 2 == 1:
                return {"action": "edit", "reply": "加厚底板到 12mm", "code": EDIT_CODE}
            return {"action": "finish", "reply": "尺寸已满足目标"}

        orig_call = _llm.llm_call
        try:
            _llm.llm_call = fake_llm
            r = c.post("/api/projects/%s/agent" % p_ag, headers=A, json={"goal": "把盒子加厚到 12mm", "max_rounds": 3})
            j = r.json() if r.status_code == 200 else {}
            check(r.status_code == 200 and j.get("ok") and (j.get("code") or "").strip() == EDIT_CODE.strip() and j.get("preview", {}).get("stl_url") and "Box(50, 30, 12)" in j.get("diff", ""),
                  "agent edit+finish: %s" % (r.text[:200] if r.status_code != 200 else "rounds=%d stopped=%s diff_lines=%d" % (len(j.get("rounds") or []), j.get("stopped"), len((j.get("diff") or "").splitlines()))))
            check(c.get((j.get("preview") or {}).get("stl_url", "/x"), headers=A).status_code == 200, "agent preview STL")
            check(abs((j.get("meta") or {}).get("volume_cm3", 0) - 18.0) < 0.5, "agent meta volume ~18cm3: %.2f" % (j.get("meta") or {}).get("volume_cm3", 0))
            calls["n"] = 0
            r = c.post("/api/projects/%s/agent" % p_ag, headers=A, json={"goal": "加厚并应用", "max_rounds": 2, "apply": True})
            j = r.json() if r.status_code == 200 else {}
            check(r.status_code == 200 and j.get("ok") and (j.get("version") or {}).get("version", 0) >= 2 and j.get("agent", {}).get("goal") == "加厚并应用",
                  "agent apply commits version: %s" % (r.text[:200] if r.status_code != 200 else "v%s" % (j.get("version") or {}).get("version")))

            def fail_llm(messages, max_tokens=4000, json_mode=True, model=None):
                return {"action": "edit", "reply": "坏代码", "code": "from build123d import *\nraise RuntimeError('boom')\n"}

            _llm.llm_call = fail_llm
            r = c.post("/api/projects/%s/agent" % p_ag, headers=A, json={"goal": "失败路径", "max_rounds": 1})
            j = r.json() if r.status_code == 200 else {}
            check(r.status_code == 200 and j.get("ok") is False and j.get("error") and j.get("code") == "", "agent failure returns ok=False")
            r = c.post("/api/projects/%s/agent" % p_ag, headers=A, json={"goal": ""})
            check(r.status_code == 400, "agent empty goal 400")
        finally:
            _llm.llm_call = orig_call

        # ═════════ ⑮ 导出 GLB / GLTF / USDZ / OBJ / 彩色 3MF 与分享 AR ═════════
        print("== exports ==")
        base = "/api/projects/%s/versions/%d" % (pid, ver_box)
        r = c.get(base + "/model.glb", headers=A, params={"color": "#ff8800"})
        check(r.status_code == 200 and r.content[:4] == b"glTF" and "model/gltf-binary" in r.headers.get("content-type", ""),
              "export glb: %s (%d bytes)" % (r.status_code, len(r.content)))
        check("filename*=UTF-8''" in r.headers.get("content-disposition", ""), "export glb content-disposition utf-8")
        r = c.get(base + "/model.gltf", headers=A)
        check(r.status_code == 200 and r.json().get("asset", {}).get("version") == "2.0", "export gltf json")
        r = c.get(base + "/model.usdz", headers=A)
        check(r.status_code == 200 and r.content[:2] == b"PK" and len(r.content) > 500, "export usdz: %s (%d bytes)" % (r.status_code, len(r.content)))
        r = c.get(base + "/model.obj", headers=A)
        check(r.status_code == 200 and "\nv " in r.text and "f " in r.text, "export obj")
        r = c.get(base + "/model.mtl", headers=A)
        check(r.status_code == 200 and "newmtl" in r.text, "export mtl")
        r = c.get(base + "/model.3mf", headers=A, params={"colored": "true", "color": "#2266cc"})
        check(r.status_code == 200 and r.content[:2] == b"PK" and len(r.content) > 500, "export colored 3mf: %s (%d bytes)" % (r.status_code, len(r.content)))
        check(c.get("/api/projects/%s/versions/%d/model.glb" % (pid, ver_box), headers=B).status_code == 404, "export other user 404")
        # 分享页 AR
        r = c.post("/api/projects/%s/shares" % pid, headers=A, json={"title": "AR 分享", "expires_days": 7})
        sh = (r.json() if r.status_code == 200 else {}).get("share") or {}
        tok = sh.get("token") or ""
        check(r.status_code == 200 and tok, "create share")
        r = c.get("/api/public/share/%s" % tok)
        j = r.json() if r.status_code == 200 else {}
        dl = [d.get("key") for d in (j.get("downloads") or [])]
        check(r.status_code == 200 and j.get("glb_url") and j.get("usdz_url") and "glb" in dl and "usdz" in dl, "public share has AR downloads: %s" % dl)
        r = c.get("/api/public/share/%s/model.glb" % tok)
        check(r.status_code == 200 and r.content[:4] == b"glTF", "public share glb download")
        r = c.get("/api/public/share/%s/model.usdz" % tok)
        check(r.status_code == 200 and r.content[:2] == b"PK", "public share usdz download")

        # ═════════ 通用安全：未登录 401 ═════════
        print("== auth guards ==")
        for m, path in (("get", "/api/projects/%s/fea/materials" % pid), ("post", "/api/projects/%s/nest" % pid),
                        ("get", "/api/projects/%s/drawing-adv" % pid), ("post", "/api/projects/%s/agent" % pid)):
            r = c.post(path, json={}) if m == "post" else c.get(path)
            check(r.status_code == 401, "%s %s requires auth (%d)" % (m.upper(), path.split("/")[-1], r.status_code))

    print()
    if FAILS:
        print("FAILED %d:" % len(FAILS))
        for f in FAILS:
            print("  -", f)
        sys.exit(1)
    print("ALL v15 CHECKS PASSED")


if __name__ == "__main__":
    main()
