# -*- coding: utf-8 -*-
"""Sprint 3 检查：转动惯量/质心/子装配分组 + 工程图自动链式尺寸与孔标注。"""
import math
import os
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="cadforge_s3_")
os.environ["CADFORGE_DATA_DIR"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

import numpy as np  # noqa: E402
from app.assembly import mass_props  # noqa: E402
from app.drawing_adv import build_drawing, drawing_svg  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("  ok  - " if cond else "  FAIL- ") + msg)
    if not cond:
        FAILS.append(msg)


def near(a, b, tol=1e-2):
    return abs(a - b) <= tol


def box_tris(x0, x1, y0, y1, z0, z1):
    """轴对齐长方体 12 个三角形（外法线）。"""
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    T = []
    for a, b, c, d in faces:
        T.append([v[a], v[b], v[c]])
        T.append([v[a], v[c], v[d]])
    return np.array(T, float)


def prism_xz(profile, tris2d, y0, y1):
    """XZ 平面多边形沿 Y 拉伸（profile 为 (x,z)，tris2d 为三角形索引）。"""
    def P(i, y):
        return [profile[i][0], y, profile[i][1]]
    T = []
    for a, b, c in tris2d:
        T.append([P(a, y0), P(c, y0), P(b, y0)])
    for a, b, c in tris2d:
        T.append([P(a, y1), P(b, y1), P(c, y1)])
    n = len(profile)
    for i in range(n):
        j = (i + 1) % n
        T.append([P(i, y0), P(j, y0), P(j, y1)])
        T.append([P(i, y0), P(j, y1), P(i, y1)])
    return np.array(T, float)


def test_mass_props():
    print("[mass_props]")
    cube = box_tris(0, 10, 0, 10, 0, 10)
    mp = mass_props(cube)
    check(near(mp["volume_mm3"], 1000, 1e-3), "cube 10mm volume=1000: %s" % mp["volume_mm3"])
    check(all(near(c, 5, 1e-3) for c in mp["centroid"]), "cube centroid=(5,5,5): %s" % mp["centroid"])
    i_expect = 1000 * (10 ** 2 + 10 ** 2) / 12.0  # 16666.67 mm^5 (unit density)
    check(all(near(p, i_expect, 1.0) for p in mp["principal"]), "cube principal all ~16666.67: %s" % mp["principal"])
    check(all(near(mp["inertia"][i][j], 0, 1e-2) for i in range(3) for j in range(3) if i != j),
          "cube inertia tensor diagonal")
    check(near(mp["inertia"][0][0], i_expect, 1.0) and near(mp["inertia"][1][1], i_expect, 1.0),
          "cube Ixx/Iyy ~16666.67: %s" % mp["inertia"])

    # 平移后的长方体：质心处惯性矩与位置无关
    shifted = box_tris(100, 130, -20, -10, 5, 15)
    sp = mass_props(shifted)
    check(near(sp["volume_mm3"], 3000, 1e-2) and near(sp["centroid"][0], 115, 1e-3) and near(sp["centroid"][2], 10, 1e-3),
          "shifted bar volume/centroid: %s %s" % (sp["volume_mm3"], sp["centroid"]))
    # a=30(x), b=10(y), c=10(z): Ixx = m(b²+c²)/12 = 3000*200/12 = 50000; Iyy=Izz=m(a²+c²)/12=3000*1000/12=250000
    p = sorted(sp["principal"])
    check(near(p[0], 50000, 2) and near(p[1], 250000, 2) and near(p[2], 250000, 2),
          "shifted bar centroidal principal = 50000/250000/250000: %s" % sp["principal"])

    # 空网格安全
    em = mass_props(np.zeros((0, 3, 3)))
    check(em["volume_mm3"] == 0 and em["principal"] == [0.0, 0.0, 0.0], "empty mesh safe")


def test_assembly_router():
    print("[assembly router: inertia / groups]")
    from fastapi.testclient import TestClient  # noqa: E402
    from app.main import app  # noqa: E402
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
        A = {"Authorization": "Bearer " + r.json()["token"]}
        r = c.post("/api/projects", headers=A, json={"name": "s3_part", "category": "general"})
        p2 = r.json()["id"]
        ver = c.get("/api/projects/%s" % p2, headers=A).json()["current"]["version"]
        r = c.post("/api/projects", headers=A, json={"name": "s3_asm", "category": "general"})
        check(r.status_code == 200, "create assembly project")
        pid = r.json()["id"]

        items = [
            {"id": "g1", "name": "底座", "project": p2, "version": ver, "x": 0, "y": 0, "z": 0, "group": "机架", "density": 2.7, "visible": True},
            {"id": "g2", "name": "立板", "project": p2, "version": ver, "x": 100, "y": 0, "z": 0, "group": "机架", "density": 7.85, "visible": True},
            {"id": "g3", "name": "盖板", "project": p2, "version": ver, "x": 0, "y": 100, "z": 0, "density": 1.0, "visible": True},
        ]
        r = c.put("/api/projects/%s/assembly" % pid, headers=A, json={"items": items, "mates": []})
        check(r.status_code == 200, "put assembly: %s" % r.text[:160])
        j = r.json()
        its = {x["id"]: x for x in j["items"]}
        check(all(x.get("group") == "机架" for k, x in its.items() if k in ("g1", "g2")), "group persisted on items")
        check(its["g1"].get("group") and its["g1"].get("principal") and len(its["g1"]["principal"]) == 3,
              "item has principal moments: %s" % its["g1"].get("principal"))
        check(its["g1"].get("inertia") and len(its["g1"]["inertia"]) == 3,
              "item has inertia tensor: %s" % its["g1"].get("inertia"))
        # 密度缩放：g2 惯性矩 ≈ (7.85/2.7) * g1 惯性矩
        ratio = 7.85 / 2.7
        p1 = sorted(its["g1"]["principal"])
        p2p = sorted(its["g2"]["principal"])
        check(all(near(p2p[i], p1[i] * ratio, max(1e-2, 1e-3 * p1[i] * ratio)) for i in range(3)),
              "density scales inertia: %s vs %s*%.3f" % (p2p, p1, ratio))
        tot = j.get("total") or {}
        check(tot.get("principal") and len(tot["principal"]) == 3 and tot["principal"][0] <= tot["principal"][1] <= tot["principal"][2],
              "total principal sorted: %s" % tot.get("principal"))
        check(tot.get("inertia") and len(tot["inertia"]) == 3, "total inertia tensor present")
        check(len(tot.get("centroid") or []) == 3 and all(math.isfinite(float(v)) for v in tot["centroid"]),
              "total centroid finite: %s" % tot.get("centroid"))
        # 总质量守恒 + 质心为质量加权平均
        m_sum = sum(float(x.get("mass_g") or 0) for x in j["items"] if x.get("visible", True) is not False)
        check(near(tot["mass_g"], m_sum, max(0.05, 1e-3 * m_sum)), "total mass = sum items: %s vs %s" % (tot["mass_g"], m_sum))
        groups = {g["name"]: g for g in (j.get("groups") or [])}
        check("机架" in groups and groups["机架"]["count"] == 2, "groups aggregated: %s" % (j.get("groups"),))
        check(groups["机架"]["mass_g"] > 0 and len(groups["机架"].get("ids") or []) == 2, "group mass/ids: %s" % groups.get("机架"))
        # 透视：持久化后 group 仍在
        g = c.get("/api/projects/%s/assembly" % pid, headers=A).json()
        check(next(x for x in g["items"] if x["id"] == "g2").get("group") == "机架", "group persisted after GET")

        # 两件等重对称摆放：质心在两者中点
        r = c.post("/api/projects", headers=A, json={"name": "s3_sym", "category": "general"})
        ps = r.json()["id"]
        base_vol = float(its["g3"].get("volume_cm3") or 0)
        if base_vol > 0:
            sym = [
                {"id": "s1", "name": "A", "project": p2, "version": ver, "x": -50, "y": 0, "z": 0, "density": 1.0, "visible": True},
                {"id": "s2", "name": "B", "project": p2, "version": ver, "x": 50, "y": 0, "z": 0, "density": 1.0, "visible": True},
            ]
            r = c.put("/api/projects/%s/assembly" % ps, headers=A, json={"items": sym, "mates": []})
            sj = r.json()
            c0 = next(x for x in sj["items"] if x["id"] == "s1").get("centroid") or [0, 0, 0]
            # 两件对称（x=-50 / +50）等密度：总质心 x 应在 0（两件中点）
            check(near(sj["total"]["centroid"][0], 0, 0.5) and near(sj["total"]["centroid"][1], c0[1], 0.05),
                  "symmetric pair COG at midpoint: %s (item centroid %s)" % (sj["total"]["centroid"], c0))
            # 平行轴定理：总 Iyy(质心) 应明显大于单件 Iyy 之和（两件相距 100mm）
            pi_i = sorted(next(x for x in sj["items"] if x["id"] == "s1")["principal"])
            check(sj["total"]["principal"][1] > 2 * pi_i[1] * 1.2,
                  "parallel-axis increases total inertia: total=%s item=%s" % (sj["total"]["principal"], pi_i))


def test_drawing():
    print("[drawing: auto dims / hole callouts]")
    # XZ 阶梯轮廓，沿 Y 拉伸：台阶在正视图清晰可见
    prof = [(0, 0), (60, 0), (60, 10), (20, 10), (20, 20), (0, 20)]
    tri2d = [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5)]
    tris = prism_xz(prof, tri2d, 0, 10)
    mp = mass_props(tris)
    check(near(mp["volume_mm3"], 8000, 0.5), "prism volume = 8000: %s" % mp["volume_mm3"])
    meta = {
        "name": "阶梯块",
        "material": "6061-T6",
        "mass_g": mp["volume_mm3"] / 1000.0 * 2.7,
        "cyl": [{"kind": "hole", "d": 10, "through": True, "axis": "Z", "c": [40, 5, 10]}],
    }
    dw = build_drawing(tris, meta)
    check(dw.get("ok") and "front" in dw["views"] and "top" in dw["views"], "drawing built with views: %s" % dw.get("view_order"))
    ad = dw.get("auto_dims") or {}
    fx = (ad.get("front") or {}).get("x") or []
    fy = (ad.get("front") or {}).get("y") or []
    check(any(near(v, 20, 0.1) for v in fx) and any(near(v, 0, 0.1) for v in fx) and any(near(v, 60, 0.1) for v in fx),
          "front x stations include 0/20/60: %s" % fx)
    check(any(near(v, 10, 0.1) for v in fy) and any(near(v, 20, 0.1) for v in fy), "front y stations include 0/10/20: %s" % fy)
    ry = (ad.get("right") or {}).get("y") or []
    check(any(near(v, 10, 0.1) for v in ry), "right view y stations include z=10 step: %s" % ry)
    gaps = (ad.get("front") or {}).get("x_gaps") or []
    check(len(gaps) == max(0, len(fx) - 1) and all(g > 0 for g in gaps), "front x gaps positive: %s" % gaps)

    hc = dw.get("hole_callouts") or []
    check(len(hc) == 1 and hc[0]["text"] == "1×Ø10 通孔", "hole callout text: %s" % hc)
    check(hc and near(hc[0]["u"], 40, 0.1) and near(hc[0]["v"], 5, 0.1), "hole callout position: %s" % hc)

    svg = drawing_svg(dw)
    check(isinstance(svg, str) and len(svg) > 5000, "svg rendered: %d chars" % len(svg or ""))
    check("Ø10" in svg and "通孔" in svg, "svg contains hole callout text")
    check("20" in svg and "链式" in svg or "自动尺寸" in svg, "svg contains chain dims / auto dim note")

    # 无孔无台阶的简单立方体不应报错
    dw2 = build_drawing(box_tris(0, 20, 0, 10, 0, 10), {"name": "平板"})
    check(dw2.get("ok") and (dw2.get("hole_callouts") or []) == [], "plain box drawing ok without callouts")


def main():
    test_mass_props()
    test_assembly_router()
    test_drawing()
    print("\n=== %s ===" % ("ALL PASSED" if not FAILS else "%d FAILED" % len(FAILS)))
    for f in FAILS:
        print("  -", f)
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
