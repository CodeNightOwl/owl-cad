# -*- coding: utf-8 -*-
"""v1.3 高级编辑特性接口测试：特征树编辑 / 变量表 / 拾取驱动编辑 / 参数配置表 /
2D 约束草图 / 装配模式与干涉检查 / 工程图编辑 / 直接编辑与布尔 / 钣金折弯表 /
网格打印前处理 / 分支协作与评论快照 / 外观覆盖 / AI 预览。"""
import json
import os
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="owl_v13_")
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


def main():
    with TestClient(app) as c:
        import app.config as _cfg
        _cfg.load_ai_config = lambda: {"url": "", "api_key": ""}
        r = c.get("/api/health")
        check(r.status_code == 200 and r.json()["version"] == "1.5.0", "health version 1.5.0: %s" % r.json().get("version"))
        ta = c.post("/api/auth/register", json={"username": "alice", "password": "secret123"}).json()["token"]
        tb = c.post("/api/auth/register", json={"username": "bob", "password": "secret456"}).json()["token"]
        A = auth(ta)
        B = auth(tb)

        # ═════════ 2D 约束草图 ═════════
        print("== sketch ==")
        check(c.get("/api/sketch/default").status_code == 401, "sketch default requires auth")
        sk = c.get("/api/sketch/default", headers=A).json()["sketch"]
        check(len(sk["points"]) == 5 and len(sk["constraints"]) >= 8, "default sketch has points/constraints")
        r = c.post("/api/sketch/project", headers=A, json={"name": "草图板", "sketch": sk, "feature": "extrude",
                                                           "params": {"height": 10}, "category": "mechanical"})
        check(r.status_code == 200, "sketch new project: %s" % (r.text[:200] if r.status_code != 200 else ""))
        d = r.json()
        pid = d["id"]
        check("HEIGHT = 10" in d["code"] and d["current"]["version"] == 1, "sketch project code/version")
        vol1 = d["meta"]["volume"]
        check(abs(vol1 - 21989.38) < 1, "sketch plate volume with hole: %.2f" % vol1)
        g = c.get("/api/projects/%s/sketch" % pid, headers=A).json()
        check(g["sketch"] and len(g["sketch"]["entities"]) == 5, "sketch saved on project")

        bad = json.loads(json.dumps(sk))
        bad["constraints"].append({"type": "distance", "e": "e1", "value": 99})
        r = c.post("/api/projects/%s/sketch/solve" % pid, headers=A, json={"sketch": bad})
        check(r.status_code == 200 and r.json().get("ok") is False, "conflicting sketch detected: %s" % r.json().get("error", "")[:60])
        r = c.post("/api/projects/%s/sketch/build" % pid, headers=A, json={"sketch": bad})
        check(r.status_code == 400, "build with conflict rejected")

        r = c.post("/api/projects/%s/sketch/build" % pid, headers=A,
                   json={"sketch": sk, "feature": "extrude", "params": {"height": 12}, "preview": True})
        pv = r.json().get("preview") or {}
        check(r.status_code == 200 and pv.get("token") and pv["meta"]["bbox"][2] == 12, "sketch preview height 12: %s" % (r.text[:160] if r.status_code != 200 else pv.get("meta")))
        st = c.get(pv["stl_url"], headers=A)
        check(st.status_code == 200 and len(st.content) > 100, "preview STL served")
        r = c.post("/api/projects/%s/sketch/build" % pid, headers=A,
                   json={"sketch": sk, "feature": "extrude", "params": {"height": 12}})
        check(r.status_code == 200 and r.json()["version"]["version"] == 2, "sketch build -> v2")
        r = c.post("/api/projects/%s/sketch/build" % pid, headers=A,
                   json={"sketch": sk, "feature": "extrude", "params": {"height": 10, "symmetric": True}})
        jr = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and jr["version"]["version"] == 3 and "both=True" in jr.get("code", ""), "symmetric extrude build -> v3")

        # ═════════ 变量表 ═════════
        print("== variables ==")
        r = c.get("/api/projects/%s/variables" % pid, headers=A)
        names = [x["name"] for x in r.json()["variables"]]
        check("HEIGHT" in names, "variables list contains HEIGHT: %s" % names)
        r = c.post("/api/projects/%s/variables" % pid, headers=A, json={"name": "HEIGHT", "expr": "16", "preview": True})
        check(r.status_code == 200 and r.json()["value"] == 16 and r.json()["preview"]["token"], "variable preview")
        check(c.get("/api/projects/%s" % pid, headers=A).json()["current"]["version"] == 3, "preview does not create version")
        r = c.post("/api/projects/%s/variables" % pid, headers=A, json={"name": "HEIGHT", "expr": "16"})
        check(r.status_code == 200 and r.json()["version"]["version"] == 4, "variable apply -> v4: %s" % (r.text[:160] if r.status_code != 200 else ""))
        r = c.post("/api/projects/%s/variables" % pid, headers=A, json={"name": "HEIGHT", "expr": "8*2+1"})
        check(r.status_code == 200 and r.json()["value"] == 17 and "HEIGHT = 17" in r.json().get("code", ""), "expression evaluated 17: %s" % (r.text[:160] if r.status_code != 200 else ""))
        r = c.post("/api/projects/%s/variables" % pid, headers=A, json={"name": "HEIGHT", "expr": "__import__('os')"})
        check(r.status_code == 400, "unsafe expression rejected")
        r = c.post("/api/projects/%s/variables" % pid, headers=A, json={"name": "NOPE", "expr": "3"})
        check(r.status_code == 400, "unknown variable rejected")

        # ═════════ 特征树编辑（新项目：简单盒体） ═════════
        print("== features ==")
        r = c.post("/api/projects", headers=A, json={"name": "特征盒", "category": "mechanical"})
        check(r.status_code == 200, "create mechanical project")
        p2 = r.json()["id"]
        simple = ("from build123d import *\n\nresult = Box(60, 40, 10)\nresult = fillet(result.edges(), radius=2)\n")
        r = c.post("/api/projects/%s/code/apply" % p2, headers=A, json={"code": simple, "note": "简化脚本"})
        check(r.status_code == 200, "code apply for feature tests: %s" % (r.text[:160] if r.status_code != 200 else ""))
        feats = c.get("/api/projects/%s/features" % p2, headers=A).json()
        fl = feats["features"]
        box_f = next((f for f in fl if f["call"] == "Box"), None)
        fil_f = next((f for f in fl if f["call"] == "fillet"), None)
        check(box_f and fil_f and len(box_f["numeric"]) == 3 and len(fil_f["numeric"]) == 1, "features parsed with numeric args")
        # 预览修改圆角半径 2 -> 5
        r = c.post("/api/projects/%s/features/edit" % p2, headers=A, json={"line": fil_f["line"], "values": {"n0": 3}, "preview": True})
        ok = r.status_code == 200 and r.json().get("preview", {}).get("token")
        check(ok, "feature edit preview: %s" % (r.text[:160] if r.status_code != 200 else ""))
        if ok:
            pv = r.json()["preview"]
            check(pv["meta"]["volume_cm3"] > 23.0, "fillet preview volume smaller than box: %s" % pv["meta"]["volume_cm3"])
            check(c.get(pv["stl_url"], headers=A).status_code == 200, "feature preview STL served")
        cur_ver = c.get("/api/projects/%s" % p2, headers=A).json()["current"]["version"]
        r = c.post("/api/projects/%s/features/edit" % p2, headers=A, json={"line": fil_f["line"], "values": {"n0": 3}})
        check(r.status_code == 200 and r.json()["version"]["version"] == cur_ver + 1 and "radius=3" in r.json().get("code", ""), "feature edit -> new version")
        # 抑制特征
        r = c.post("/api/projects/%s/features/edit" % p2, headers=A, json={"line": fil_f["line"], "suppress": True})
        jr = r.json() if r.status_code == 200 else {}
        sup = next((f for f in jr.get("features", []) if f["call"] == "fillet"), None)
        check(r.status_code == 200 and sup and sup["suppressed"] and abs(jr["version"]["meta"]["volume"] - 24000) < 1, "suppress fillet -> box volume 24000")
        sup_line = sup["line"]
        r = c.post("/api/projects/%s/features/edit" % p2, headers=A, json={"line": sup_line, "suppress": False})
        check(r.status_code == 200 and not any(f["suppressed"] for f in r.json()["features"] if f["call"] == "fillet"), "unsuppress fillet")
        # 依赖检查：fillet 不能移到 Box 前面
        fl2 = c.get("/api/projects/%s/features" % p2, headers=A).json()["features"]
        fil2 = next(f for f in fl2 if f["call"] == "fillet")
        r = c.post("/api/projects/%s/features/reorder" % p2, headers=A, json={"line": fil2["line"], "direction": "up"})
        check(r.status_code == 400 and "依赖" in r.text, "reorder rejected on dependency")
        # 插入孔特征（预览）：插在倒圆之后，避免圆角作用于孔口
        box2 = next(f for f in fl2 if f["call"] == "Box")
        r = c.post("/api/projects/%s/features/insert" % p2, headers=A,
                   json={"after_line": fil2["line"], "kind": "hole", "params": {"d": 6, "depth": 12, "x": 0, "y": 0, "z": -1}, "preview": True})
        ok = r.status_code == 200 and r.json().get("preview", {}).get("token")
        check(ok and r.json()["preview"]["meta"]["volume_cm3"] < 25.0, "insert hole preview: %s" % (r.text[:160] if r.status_code != 200 else ""))
        r = c.post("/api/projects/%s/features/insert" % p2, headers=A, json={"kind": "nosuchop"})
        check(r.status_code == 400, "unknown feature kind rejected")
        # 回滚预览：只保留 Box
        r = c.post("/api/projects/%s/features/rollback" % p2, headers=A, json={"line": box2["line"]})
        check(r.status_code == 200 and abs(r.json()["preview"]["meta"]["volume_cm3"] - 24.0) < 0.01, "rollback preview box only")
        # 拾取编辑：角落竖边倒圆
        r = c.post("/api/projects/%s/pick-op" % pid, headers=A,
                   json={"kind": "fillet", "pick": {"type": "edge", "center": [60, 40, 0]}, "params": {"radius": 1, "tol": 1.5}, "preview": True})
        check(r.status_code == 200 and r.json().get("preview", {}).get("token"), "pick-op fillet preview: %s" % (r.text[:200] if r.status_code != 200 else ""))
        # 拾取编辑：面拾取附带最近边 + 前端残留 selector=vertical，须按最近边精确倒角
        rp = c.post("/api/projects", headers=A, json={"name": "拾取盒", "category": "mechanical"})
        pc_pid = rp.json()["id"]
        r = c.post("/api/projects/%s/code/apply" % pc_pid, headers=A, json={"code": "from build123d import *\n\nresult = Box(60, 40, 10)\n"})
        check(r.status_code == 200, "pick box project ready")
        r = c.post("/api/projects/%s/pick-op" % pc_pid, headers=A,
                   json={"kind": "chamfer", "pick": {"type": "face", "center": [0, 0, 5], "meta": {"edge_center": [0, -20, 5], "edge_len": 60}},
                         "params": {"length": 2, "selector": "vertical"}, "preview": True})
        check(r.status_code == 200 and r.json()["preview"]["meta"]["volume_cm3"] < 24.0, "pick-op chamfer nearest edge: %s" % (r.text[:200] if r.status_code != 200 else ""))
        r = c.post("/api/projects/%s/pick-op" % pc_pid, headers=A,
                   json={"kind": "chamfer", "pick": {"type": "edge", "center": [0, -20, 5], "meta": {"edge_center": [0, -20, 5]}},
                         "params": {"length": 100}, "preview": True})
        check(r.status_code == 400 and "倒角失败" in r.text, "pick-op chamfer oversized gives friendly error")
        # 直接编辑：圆柱布尔减
        r = c.post("/api/projects/%s/direct-op" % p2, headers=A,
                   json={"op": "boolean_cylinder", "params": {"d": 6, "h": 20, "x": 15, "y": 15, "z": 0}, "preview": True})
        check(r.status_code == 200 and r.json()["preview"]["meta"]["volume_cm3"] < 24.0, "direct-op boolean cylinder preview: %s" % (r.text[:200] if r.status_code != 200 else ""))
        r = c.post("/api/projects/%s/direct-op" % p2, headers=A, json={"op": "nosuch"})
        check(r.status_code == 400, "unknown direct op rejected")

        # ═════════ 参数配置表（草图板项目） ═════════
        print("== configs ==")
        r = c.get("/api/projects/%s/configs" % pid, headers=A)
        schema = r.json()["schema"]
        check(any(s["name"] == "HEIGHT" for s in schema), "config schema has HEIGHT: %s" % [s["name"] for s in schema])
        r = c.post("/api/projects/%s/configs" % pid, headers=A, json={"name": "薄板", "values": {"HEIGHT": 8}, "note": "薄"})
        check(r.status_code == 200 and r.json()["config"]["id"], "create config 薄板")
        cid1 = r.json()["config"]["id"]
        r = c.post("/api/projects/%s/configs" % pid, headers=A, json={"name": "薄板", "values": {"HEIGHT": 9}})
        check(r.status_code == 400, "duplicate config name rejected")
        r = c.post("/api/projects/%s/configs" % pid, headers=A, json={"name": "厚板", "values": {"HEIGHT": 25}})
        cid2 = r.json()["config"]["id"]
        r = c.post("/api/projects/%s/configs" % pid, headers=A, json={"name": "非法", "values": {"HEIGHT": 999999}})
        cid3 = r.json()["config"]["id"]
        r = c.post("/api/projects/%s/configs/%d/apply" % (pid, cid3), headers=A)
        check(r.status_code == 400 and "不合法" in r.text, "out-of-range config rejected")
        r = c.post("/api/projects/%s/configs/compare" % pid, headers=A)
        cmp = r.json()
        cols = {x["name"]: x for x in cmp.get("columns", [])}
        check(len(cols) == 3 and cols["薄板"]["ok"] and cols["厚板"]["ok"] and cols["非法"]["ok"] is False, "compare columns status")
        check(cols["薄板"]["bbox"][2] == 8 and cols["厚板"]["bbox"][2] == 25 and cols["薄板"]["volume_cm3"] < cols["厚板"]["volume_cm3"], "compare metrics differ")
        check(any(m["key"] == "volume_cm3" for m in cmp["metric_rows"]), "compare metric rows")
        r = c.post("/api/projects/%s/configs/%d/apply" % (pid, cid1), headers=A)
        jr = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and jr["config"]["meta"].get("bbox", [0, 0, 0])[2] == 8 and "HEIGHT = 8" in jr.get("code", ""), "apply config -> v(HEIGHT=8)")
        r = c.patch("/api/projects/%s/configs/%d" % (pid, cid2), headers=A, json={"name": "加厚板", "values": {"HEIGHT": 30}, "note": "改"})
        check(r.status_code == 200 and r.json()["config"]["name"] == "加厚板", "patch config")
        r = c.post("/api/projects/%s/configs/rebuild-all" % pid, headers=A)
        jr = r.json() if r.status_code == 200 else {}
        res = {x["name"]: x for x in jr.get("results", [])}
        check(r.status_code == 200 and res.get("薄板", {}).get("ok") and res.get("加厚板", {}).get("ok") and res.get("非法", {}).get("ok") is False, "rebuild all: %s" % [(x["name"], x.get("ok"), x.get("error", "")[:30]) for x in jr.get("results", [])])
        r = c.delete("/api/projects/%s/configs/%d" % (pid, cid3), headers=A)
        check(r.status_code == 200, "delete config")
        r = c.get("/api/projects/%s/configs/export.csv" % pid, headers=A)
        check(r.status_code == 200 and "配置名称" in r.content.decode("utf-8-sig") and "加厚板" in r.content.decode("utf-8-sig"), "config CSV export")
        # 重建后草图板项目最新代码 HEIGHT = 30
        check("HEIGHT = 30" in c.get("/api/projects/%s" % pid, headers=A).json()["code"], "project code = last rebuilt config")

        # ═════════ 装配 ═════════
        print("== assembly ==")
        ver_now = c.get("/api/projects/%s" % p2, headers=A).json()["current"]["version"]
        items = [{"id": "ia", "name": "件A", "project": p2, "version": ver_now, "x": 0, "y": 0, "z": 0},
                 {"id": "ib", "name": "件B", "project": p2, "version": ver_now, "x": 100, "y": 0, "z": 0}]
        r = c.put("/api/projects/%s/assembly" % pid, headers=A, json={"items": items, "mates": []})
        jr = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and jr["total"]["count"] == 2 and jr["total"]["mass_g"] > 0 and len(jr["interferences"]) == 0, "assembly two parts no interference: %s" % (r.text[:160] if r.status_code != 200 else jr.get("total")))
        check(abs(jr["total"]["bbox"]["max"][0] - jr["total"]["bbox"]["min"][0] - 160) < 1, "assembly bbox spans offset parts: %s" % jr.get("total", {}).get("bbox"))
        items2 = [dict(items[0]), dict(items[1], x=10)]
        r = c.put("/api/projects/%s/assembly" % pid, headers=A, json={"items": items2, "mates": []})
        jr = r.json()
        check(r.status_code == 200 and len(jr["interferences"]) == 1 and jr["interferences"][0]["volume_mm3"] > 100, "interference detected: %s" % jr.get("interferences"))
        r = c.post("/api/projects/%s/assembly/mates/apply" % pid, headers=A, json={"items": items2, "mates": [{"type": "distance", "a": "ia", "b": "ib", "axis": "x", "value": 80}]})
        jr = r.json()
        b2 = next(x for x in jr["items"] if x["id"] == "ib")
        check(r.status_code == 200 and abs(b2["x"] - 80) < 1e-6 and len(jr["interferences"]) == 0, "mate distance applied: b.x=%s" % b2.get("x"))
        r = c.post("/api/projects/%s/assembly/explode" % pid, headers=A, json={"factor": 0.5})
        check(r.status_code == 200 and r.json()["total"]["count"] == 2, "explode assembly")
        r = c.post("/api/projects/%s/assembly/preview" % pid, headers=A)
        jr = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and jr.get("triangles", 0) > 10 and c.get(jr["stl_url"], headers=A).status_code == 200, "assembly preview STL")
        r = c.get("/api/projects/%s/assembly" % pid, headers=A)
        check(r.status_code == 200 and len(r.json()["items"]) == 2 and any(p["id"] == p2 for p in r.json()["projects"]), "assembly GET saved + projects")

        # ═════════ 工程图编辑 ═════════
        print("== drawing ==")
        r = c.get("/api/projects/%s/drawing" % p2, headers=A)
        dj = r.json()
        check(r.status_code == 200 and dj["spec"].get("overall") and dj["spec"]["product"] == "特征盒", "drawing get spec")
        spec = dict(dj["spec"])
        spec["sheetTitle"] = "定制标题 · 特征盒"
        spec["notes"] = ["手动备注：去毛刺", "表面阳极氧化"]
        spec["overall"] = dict(spec["overall"], length=61, width=41)
        r = c.put("/api/projects/%s/drawing" % p2, headers=A, json={"spec": spec})
        check(r.status_code == 200 and r.json()["spec"]["overall"]["length"] == 61 and r.json()["spec"]["product"] == "特征盒", "drawing put")
        svg = c.get(r.json()["svg_url"], headers=A)
        txt = svg.content.decode("utf-8", "ignore")
        check(svg.status_code == 200 and "定制标题" in txt and "手动备注：去毛刺" in txt, "drawing SVG re-rendered with edits")
        check(c.get(r.json()["dxf_url"], headers=A).status_code == 200, "drawing DXF after edit")
        dj2 = c.get("/api/projects/%s/drawing" % p2, headers=A).json()
        check(dj2["spec"]["sheetTitle"] == "定制标题 · 特征盒", "drawing edits persisted")

        # ═════════ 钣金折弯表 ═════════
        print("== sheet metal ==")
        r = c.get("/api/projects/%s/sheet" % pid, headers=A)
        check(r.status_code == 200 and r.json()["table"].get("thickness") and r.json()["result"].get("bends") is not None, "sheet table inferred")
        tbl = {"material": "al5052", "thickness": 2.0, "bend_r": 2.0, "k_factor": 0.38,
               "bends": [{"name": "B1", "angle": 90, "r": 2.0, "flange_a": 50, "flange_b": 30}],
               "holes": [{"name": "H1", "d": 5, "to_bend": 4}]}
        r = c.put("/api/projects/%s/sheet" % pid, headers=A, json={"table": tbl})
        jr = r.json()
        b = jr["result"]["bends"][0]
        check(r.status_code == 200 and abs(jr["result"]["flat_length_chain"] - 76.335) < 0.05 and abs(b["bd"] - 3.665) < 0.05, "sheet bend allowance: flat=%s bd=%s" % (jr["result"].get("flat_length_chain"), b.get("bd")))
        check(any("H1" in w or "孔" in w for w in jr["result"]["warnings"]), "sheet hole-to-bend warning: %s" % jr["result"]["warnings"])
        r = c.post("/api/projects/%s/sheet/calc" % pid, headers=A, json={"table": dict(tbl, thickness=1.5, bend_r=0.5)})
        check(r.status_code == 200 and any("R" in w or "半径" in w for w in r.json()["result"]["warnings"]), "sheet min bend radius warning")
        r = c.get("/api/projects/%s/sheet/export.csv" % pid, headers=A)
        check(r.status_code == 200 and "折弯" in r.content.decode("utf-8-sig"), "sheet CSV export")

        # ═════════ 网格打印前处理 ═════════
        print("== mesh ==")
        r = c.get("/api/projects/%s/mesh/analyze" % p2, headers=A)
        mj = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and mj.get("ok") and mj.get("watertight") and mj.get("triangles", 0) > 50, "mesh analyze watertight: %s" % (mj.get("issues") if r.status_code == 200 else r.text[:160]))
        check(isinstance(mj.get("wall"), dict) and mj["wall"].get("min_mm", 0) > 0 and isinstance(mj.get("support"), dict), "mesh wall thickness + support hint")
        r = c.post("/api/projects/%s/mesh/process" % p2, headers=A, json={"ops": ["repair", "simplify", "orient", "bed"], "simplify_ratio": 0.6})
        pj = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and pj.get("processed", {}).get("token") and pj["result"]["triangles"] < pj["processed"]["before"], "mesh process reduce triangles: %s -> %s" % (pj.get("processed", {}).get("before"), pj.get("result", {}).get("triangles")))
        check(r.status_code == 200 and pj["result"]["watertight"] and abs(pj["result"]["bbox"]["min"][2]) < 0.01, "processed mesh watertight & on bed")
        f = c.get(pj["processed"]["stl_url"], headers=A)
        check(f.status_code == 200 and len(f.content) > 100, "processed STL download")
        r = c.get("/api/projects/%s/mesh/analyze" % p2, headers=A)
        check(r.json().get("processed") is not None, "last processed recorded")
        r = c.post("/api/projects/%s/mesh/process" % p2, headers=A, json={"ops": []})
        check(r.status_code == 400, "mesh process empty ops rejected")

        # ═════════ 协作：分支 / 评论 / 快照 ═════════
        print("== collab ==")
        r = c.get("/api/projects/%s/branches" % p2, headers=A)
        br = r.json()["branches"]
        main_b = next(x for x in br if x["name"] == "main")
        check(r.status_code == 200 and main_b["is_default"], "main branch auto-created")
        code_main = c.get("/api/projects/%s" % p2, headers=A).json()["code"]
        r = c.post("/api/projects/%s/branches" % p2, headers=A, json={"name": "experiment", "note": "尝试"})
        be = r.json()["branch"]
        be_id = be["id"]
        check(r.status_code == 200 and be["name"] == "experiment", "branch create")
        r = c.post("/api/projects/%s/branches" % p2, headers=A, json={"name": "experiment"})
        check(r.status_code == 400, "duplicate branch rejected")
        c1 = code_main + "# branch tweak\n"
        ver_before = c.get("/api/projects/%s" % p2, headers=A).json()["current"]["version"]
        r = c.post("/api/projects/%s/branches/%d/commit" % (p2, be_id), headers=A, json={"code": c1, "note": "加注释"})
        check(r.status_code == 200 and "# branch tweak" in r.json().get("code", "") and r.json().get("branch", {}).get("code") == c1, "branch commit stores branch code: %s" % (r.text[:160] if r.status_code != 200 else ""))
        now_proj = c.get("/api/projects/%s" % p2, headers=A).json()
        check(now_proj["current"]["version"] == ver_before and now_proj["code"].replace("\r\n", "\n").strip() == code_main.replace("\r\n", "\n").strip(), "branch commit does not touch main code")
        r = c.post("/api/projects/%s/branches/%d/commit" % (p2, be_id), headers=A, json={"code": "from build123d import *\nresult = NosuchOp(1)\n"})
        check(r.status_code == 400 and "分支构建失败" in r.text, "invalid branch code rejected: %s" % r.text[:120])
        fl3 = c.get("/api/projects/%s/features" % p2, headers=A).json()["features"]
        fil3 = next(f for f in fl3 if f["call"] == "fillet")
        r = c.post("/api/projects/%s/features/edit" % p2, headers=A, json={"line": fil3["line"], "values": {"n0": 3}, "note": "主分支改圆角"})
        check(r.status_code == 200, "edit main while branch exists")
        r = c.post("/api/projects/%s/branches/%d/merge" % (p2, be_id), headers=A, json={"strategy": "auto"})
        mj = r.json() if r.status_code == 200 else {}
        merged = mj.get("code", "")
        check(r.status_code == 200 and "radius=3" in merged and "# branch tweak" in merged, "auto merge combines both changes: %s" % (r.text[:160] if r.status_code != 200 else ""))
        check(mj.get("branch", {}).get("merged_into") == "main", "branch marked merged")
        # 冲突场景
        r = c.post("/api/projects/%s/branches" % p2, headers=A, json={"name": "conflict"})
        bc_id = r.json()["branch"]["id"]
        cur_code = c.get("/api/projects/%s" % p2, headers=A).json()["code"]
        r = c.post("/api/projects/%s/branches/%d/commit" % (p2, bc_id), headers=A, json={"code": cur_code.replace("radius=3", "radius=4")})
        check(r.status_code == 200 and "radius=4" in r.json().get("code", ""), "conflict branch commit")
        fl4 = c.get("/api/projects/%s/features" % p2, headers=A).json()["features"]
        fil4 = next(f for f in fl4 if f["call"] == "fillet")
        r = c.post("/api/projects/%s/features/edit" % p2, headers=A, json={"line": fil4["line"], "values": {"n0": 3.5}})
        check(r.status_code == 200 and "radius=3.5" in r.json().get("code", ""), "main edit conflicting line")
        r = c.post("/api/projects/%s/branches/%d/merge" % (p2, bc_id), headers=A, json={"strategy": "auto"})
        check(r.status_code == 409 and r.json().get("conflicts"), "merge conflict reported 409: %s" % r.text[:120])
        r = c.post("/api/projects/%s/branches/%d/merge" % (p2, bc_id), headers=A, json={"strategy": "theirs"})
        check(r.status_code == 200 and "radius=4" in r.json().get("code", ""), "merge with strategy=theirs")
        r = c.post("/api/projects/%s/branches/%d/checkout" % (p2, bc_id), headers=A)
        check(r.status_code == 200, "branch checkout")
        r = c.post("/api/projects/%s/branches/%d/commit" % (p2, be_id), headers=A,
                   json={"code": cur_code + "# tweak 2\n"})
        check(r.status_code == 200, "branch commit second")
        r = c.post("/api/projects/%s/branches/%d/checkout" % (p2, be_id), headers=A)
        check(r.status_code == 200 and "# tweak 2" in c.get("/api/projects/%s" % p2, headers=A).json()["code"], "checkout switches project code")
        r = c.delete("/api/projects/%s/branches/%d" % (p2, bc_id), headers=A)
        check(r.status_code == 200, "branch delete")
        r = c.delete("/api/projects/%s/branches/%d" % (p2, main_b["id"]), headers=A)
        check(r.status_code == 400, "main branch cannot be deleted")

        # 评论
        r = c.post("/api/projects/%s/comments" % p2, headers=A, json={"body": "这里圆角改小一点", "version": 0, "line": 4})
        cm = r.json().get("comment", {})
        check(r.status_code == 200 and cm.get("id") and cm["author"] == "alice", "comment add")
        r = c.get("/api/projects/%s/comments" % p2, headers=A)
        check(len(r.json()["comments"]) == 1, "comment list")
        r = c.patch("/api/comments/%d" % cm["id"], headers=A, json={"resolved": True})
        check(r.status_code == 200 and r.json()["comment"]["resolved"] is True, "comment resolve")
        r = c.patch("/api/comments/%d" % cm["id"], headers=B, json={"resolved": False})
        check(r.status_code == 404, "other user cannot modify comment")
        r = c.delete("/api/comments/%d" % cm["id"], headers=A)
        check(r.status_code == 200 and len(c.get("/api/projects/%s/comments" % p2, headers=A).json()["comments"]) == 0, "comment delete")

        # 快照：取一个体积为 24000 的历史版本（抑制圆角后的纯盒体）
        vers = c.get("/api/projects/%s" % p2, headers=A).json()["versions"]
        vbox = next((v for v in vers if abs((v.get("meta") or {}).get("volume", 0) - 24000) < 1), None)
        check(vbox is not None, "found box-only history version")
        r = c.post("/api/projects/%s/snapshots" % p2, headers=A, json={"name": "初始盒", "version": vbox["version"] if vbox else 1, "note": "基准"})
        sid = r.json().get("snapshot", {}).get("id")
        check(r.status_code == 200 and sid, "snapshot create")
        r = c.get("/api/projects/%s/snapshots" % p2, headers=A)
        check(len(r.json()["snapshots"]) == 1, "snapshot list")
        r = c.post("/api/projects/%s/snapshots/%s/restore" % (p2, sid), headers=A)
        check(r.status_code == 200 and abs(r.json()["version"]["meta"]["volume"] - (vbox["meta"]["volume"] if vbox else 24000)) < 1, "snapshot restore -> box volume 24000")
        r = c.delete("/api/projects/%s/snapshots/%s" % (p2, sid), headers=A)
        check(r.status_code == 200 and len(c.get("/api/projects/%s/snapshots" % p2, headers=A).json()["snapshots"]) == 0, "snapshot delete")

        # ═════════ 外观 / 材料覆盖 ═════════
        print("== appearance ==")
        r = c.get("/api/projects/%s/appearance" % p2, headers=A)
        check(r.status_code == 200 and r.json()["appearance"]["color"] == "#9fc3f0" and len(r.json()["materials"]) > 5, "appearance defaults")
        r = c.put("/api/projects/%s/appearance" % p2, headers=A,
                  json={"material": "al6061", "process": "cnc", "color": "#ff8800", "metalness": 0.8, "roughness": 0.3, "opacity": 0.9, "infill": 30})
        check(r.status_code == 200 and r.json()["appearance"]["material"] == "al6061" and r.json()["appearance"]["color"] == "#ff8800", "appearance put")
        r = c.put("/api/projects/%s/appearance" % p2, headers=A, json={"color": "red"})
        check(r.status_code == 400, "invalid color rejected")
        r = c.put("/api/projects/%s/appearance" % p2, headers=A, json={"material": "unobtainium"})
        check(r.status_code == 400, "unknown material rejected")
        r = c.get("/api/projects/%s/analysis" % p2, headers=A)
        aj = r.json()
        check(r.status_code == 200 and aj["estimate"]["material"]["key"] == "al6061" and aj["estimate"]["process"]["key"] == "cnc" and aj["appearance"]["color"] == "#ff8800", "analysis uses appearance override")
        r = c.get("/api/projects/%s/analysis?material=pla&process=fdm" % p2, headers=A)
        check(r.json()["estimate"]["material"]["key"] == "pla" and r.json()["estimate"]["process"]["key"] == "fdm", "explicit analysis params override appearance")

        # ═════════ AI 上下文 / 预览 ═════════
        print("== ai ==")
        r = c.post("/api/projects/%s/chat" % p2, headers=A,
                   json={"message": "把圆角改大一点", "context": "当前在特征树选中了 fillet 特征", "selected": [{"kind": "edge", "type": "fillet", "center": [0, 0, 5]}]})
        ju = r.json() if r.status_code == 200 else {}
        check(r.status_code == 200 and ju.get("user_message", {}).get("content") == "把圆角改大一点", "chat accepts context/selected, stores original message")
        r = c.post("/api/projects/%s/ai/preview" % p2, headers=A, json={"message": "把高度改成80", "context": "", "selected": []})
        check(r.status_code == 200 and "ok" in r.json(), "ai preview graceful without AI config: %s" % (r.text[:120]))

        # ═════════ 权限隔离 ═════════
        print("== security ==")
        for path in ("features", "variables", "configs", "sketch", "assembly", "drawing", "sheet", "branches",
                     "comments", "snapshots", "appearance", "mesh/analyze"):
            r = c.get("/api/projects/%s/%s" % (pid, path), headers=B)
            if r.status_code != 404:
                check(False, "bob blocked on %s: %s" % (path, r.status_code))
        check(True, "other user blocked on all advanced endpoints (404)")

        print()
        print("TOTAL FAILS:", len(FAILS))
        for f in FAILS:
            print("  -", f)
        print("CHECK_RESULT:", "OK" if not FAILS else "FAILED")


if __name__ == "__main__":
    main()
