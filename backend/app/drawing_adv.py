# -*- coding: utf-8 -*-
"""增强工程图（v1.5）：基于 STL 三角网格直接生成多图纸工程图——
四视图（主/俯/右/轴测）自动虚实线、总尺寸、剖视图 A-A（含剖面线）、局部放大 I、
孔表、BOM 明细表、简化 GD&T 特征框、自定义标题栏模板；导出多页 SVG 与多视口 DXF。"""
from __future__ import annotations

import io
import math
from datetime import date

import numpy as np

# 视图定义：(由物体指向相机的方向, 上方向)
VIEW_DEFS = {
    "front": ((0.0, -1.0, 0.0), (0.0, 0.0, 1.0)),
    "top": ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),
    "right": ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
    "iso": ((1.0, -1.0, 0.8), (0.0, 0.0, 1.0)),
}
VIEW_NAMES = {"front": "主视图", "top": "俯视图", "right": "左视图", "iso": "轴测图"}
PAGE_W, PAGE_H = 420.0, 297.0
STD_SCALES = [0.1, 0.2, 0.25, 0.4, 0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 8.0, 10.0]


def _unit(v):
    v = np.asarray(v, dtype=np.float64)
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else v


def _round_scale(s: float) -> float:
    best = STD_SCALES[0]
    for k in STD_SCALES:
        if k <= s + 1e-9:
            best = k
    return best


# ═══════════════════════ 特征边与视图 ═══════════════════════

def feature_edges(tris: np.ndarray, angle_deg: float = 28.0, limit: int = 7000) -> np.ndarray:
    """提取特征边 (N,2,3)：开放边 + 相邻面二面角大于 angle_deg 的边。"""
    from . import mesh_adv

    if len(tris) == 0:
        return np.zeros((0, 2, 3))
    verts, faces = mesh_adv._weld_index(tris, 1e-4)
    if len(faces) == 0:
        return np.zeros((0, 2, 3))
    fn = np.cross(verts[faces[:, 1]] - verts[faces[:, 0]], verts[faces[:, 2]] - verts[faces[:, 0]])
    fl = np.linalg.norm(fn, axis=1)
    good = fl > 1e-12
    fn = fn / np.where(good, fl, 1.0)[:, None]
    edges = {}
    F = len(faces)
    for fi in range(F):
        f = faces[fi]
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            k = (int(a), int(b)) if a < b else (int(b), int(a))
            lst = edges.get(k)
            if lst is None:
                edges[k] = [fi]
            elif len(lst) < 2:
                lst.append(fi)
    cos_thr = math.cos(math.radians(angle_deg))
    out = []
    for (a, b), flist in edges.items():
        if len(flist) == 1:
            out.append((verts[a], verts[b]))
        elif len(flist) >= 2:
            n1, n2 = fn[flist[0]], fn[flist[1]]
            if not good[flist[0]] or not good[flist[1]] or abs(float(np.dot(n1, n2))) < cos_thr:
                out.append((verts[a], verts[b]))
    if not out:
        return np.zeros((0, 2, 3))
    arr = np.asarray(out, dtype=np.float64)
    if len(arr) > limit:
        ln = np.linalg.norm(arr[:, 1] - arr[:, 0], axis=1)
        idx = np.argsort(-ln)[:limit]
        arr = arr[np.sort(idx)]
    return arr


def make_view(edges3: np.ndarray, tris: np.ndarray, name: str) -> dict:
    """正交投影 + 射线遮挡判定虚实线。返回 2D 线段（u,v）与包围盒。"""
    from .dfm_mold import _occluded_mask

    d, up = VIEW_DEFS[name]
    d = _unit(d)
    up = _unit(up)
    au = _unit(np.cross(up, d))
    av = _unit(np.cross(d, au))
    if len(edges3) == 0:
        return {"name": name, "visible": [], "hidden": [], "bounds": [0.0, 0.0, 0.0, 0.0], "dir": d.tolist(), "u": au.tolist(), "v": av.tolist()}
    allp = edges3.reshape(-1, 3)
    U = allp @ au
    V = allp @ av
    bounds = [float(U.min()), float(V.min()), float(U.max()), float(V.max())]
    # 每条边取 3 个采样点判定可见性
    A, B = edges3[:, 0], edges3[:, 1]
    ts = np.array([0.25, 0.5, 0.75])
    pts = A[:, None, :] + (B - A)[:, None, :] * ts[None, :, None]       # (N,3,3)
    origins = pts.reshape(-1, 3) + d[None, :] * 0.03
    occ = _occluded_mask(origins, d, tris, 0.015).reshape(len(edges3), 3)
    vis_cnt = (~occ).sum(axis=1)
    ua, va = A @ au, A @ av
    ub, vb = B @ au, B @ av
    visible, hidden = [], []
    for i in range(len(edges3)):
        seg = ((float(ua[i]), float(va[i])), (float(ub[i]), float(vb[i])))
        if vis_cnt[i] >= 2:
            visible.append(seg)
        else:
            hidden.append(seg)
    return {"name": name, "visible": visible, "hidden": hidden, "bounds": bounds, "dir": d.tolist(), "u": au.tolist(), "v": av.tolist()}


# ═══════════════════════ 剖视图 ═══════════════════════

def section_cut(tris: np.ndarray, axis: str = "x", frac: float = 0.5, max_cells: int = 52) -> dict:
    """平面剖切：返回平面内的剖面轮廓段与 45° 剖面线，以及包围盒（平面坐标）。"""
    from . import assembly

    if len(tris) == 0:
        return {"ok": False, "segments": [], "hatch": [], "bounds": [0, 0, 0, 0], "reason": "空网格"}
    k = {"x": 0, "y": 1, "z": 2}.get(str(axis).lower(), 0)
    allp = tris.reshape(-1, 3)
    bmin, bmax = allp.min(axis=0), allp.max(axis=0)
    pos = float(bmin[k] + (bmax[k] - bmin[k]) * min(0.98, max(0.02, float(frac))))
    o1, o2 = [i for i in range(3) if i != k]
    e1, e2 = float(bmax[o1] - bmin[o1]), float(bmax[o2] - bmin[o2])
    if e1 <= 1e-6 or e2 <= 1e-6:
        return {"ok": False, "segments": [], "hatch": [], "bounds": [0, 0, 0, 0], "reason": "该方向尺寸为零，无法剖切"}
    budget = 28_000_000.0
    res = int(max(16, min(max_cells, math.sqrt(budget / max(1, len(tris))))))
    if e1 >= e2:
        nu = res
        nv = max(8, int(round(res * e2 / e1)))
    else:
        nv = res
        nu = max(8, int(round(res * e1 / e2)))
    us = bmin[o1] + (np.arange(nu) + 0.5) * e1 / nu
    vs = bmin[o2] + (np.arange(nv) + 0.5) * e2 / nv
    UU, VV = np.meshgrid(us, vs, indexing="ij")                 # (nu, nv)
    P = np.zeros((nu * nv, 3))
    P[:, k] = pos
    P[:, o1] = UU.reshape(-1)
    P[:, o2] = VV.reshape(-1)
    inside = assembly._inside_mask(P, tris).reshape(nu, nv)
    if not inside.any():
        # 平面落在空腔：向两侧尝试几个位置
        for f2 in (0.35, 0.65, 0.5, 0.25, 0.75):
            pos2 = float(bmin[k] + (bmax[k] - bmin[k]) * f2)
            P[:, k] = pos2
            inside = assembly._inside_mask(P, tris).reshape(nu, nv)
            if inside.any():
                pos = pos2
                break
    if not inside.any():
        return {"ok": False, "segments": [], "hatch": [], "bounds": [float(bmin[o1]), float(bmin[o2]), float(bmax[o1]), float(bmax[o2])], "reason": "剖面为空"}
    du, dv = e1 / nu, e2 / nv
    segs = []
    # 竖向边界：相邻两列单元状态不同
    diff_u = inside[1:, :] != inside[:-1, :]
    ii, jj = np.nonzero(diff_u)
    for i, j in zip(ii.tolist(), jj.tolist()):
        x = bmin[o1] + (i + 1) * du
        y0 = bmin[o2] + j * dv
        segs.append(((x, y0), (x, y0 + dv)))
    diff_v = inside[:, 1:] != inside[:, :-1]
    ii, jj = np.nonzero(diff_v)
    for i, j in zip(ii.tolist(), jj.tolist()):
        y = bmin[o2] + (j + 1) * dv
        x0 = bmin[o1] + i * du
        segs.append(((x0, y), (x0 + du, y)))
    # 45° 剖面线（沿 i+1,j+1 方向），线距约 8 个单元
    step = max(4, int(res / 6))
    hatch = []
    for d0 in range(-(nv - 1), nu, step):
        run: list[tuple[float, float]] = []
        for i in range(nu):
            j = i - d0
            if 0 <= j < nv and inside[i, j]:
                run.append((float(us[i]), float(vs[j])))
            else:
                if len(run) >= 2:
                    hatch.append(run)
                run = []
        if len(run) >= 2:
            hatch.append(run)
    return {"ok": True, "axis": "xyz"[k], "pos": round(pos, 3), "res": [nu, nv], "segments": segs, "hatch": hatch,
            "bounds": [float(bmin[o1]), float(bmin[o2]), float(bmax[o1]), float(bmax[o2])], "inside_ratio": round(float(inside.mean()), 3)}


# ═══════════════════════ 数据组装 ═══════════════════════

def default_spec(name: str = "") -> dict:
    return {
        "title": name or "零件图", "doc_no": "", "material": "", "designer": "", "company": "", "date": "",
        "projection": "first", "notes": ["未注公差按 GB/T 1804-m", "未注圆角 R1~R2，去除毛刺锐边"],
        "views": ["front", "top", "right", "iso"], "section": {"enabled": True, "axis": "x", "frac": 0.5},
        "detail": True, "holes_table": True, "bom": [], "gdt": [], "bom_title": "明细表",
    }


def merge_spec(spec: dict | None, name: str = "") -> dict:
    base = default_spec(name)
    for k, v in (spec or {}).items():
        if v is None:
            continue
        if k == "section" and isinstance(v, dict):
            base["section"].update(v)
        elif k == "notes" and isinstance(v, list):
            base["notes"] = [str(x) for x in v if str(x).strip()]
        else:
            base[k] = v
    return base


def hole_rows(meta: dict | None) -> list[dict]:
    """meta.cyl 中 hole 类按直径分组 → 孔表行。"""
    cyl = [c for c in ((meta or {}).get("cyl") or []) if isinstance(c, dict) and c.get("kind") == "hole"]
    groups: dict[tuple, dict] = {}
    for c in cyl:
        d = round(float(c.get("d") or 0), 2)
        if d <= 0.05:
            continue
        key = (round(d, 1), bool(c.get("through")), str(c.get("axis") or "Z"))
        g = groups.get(key)
        if g is None:
            g = groups[key] = {"d": d, "through": bool(c.get("through")), "axis": str(c.get("axis") or "Z"), "count": 0, "positions": []}
        g["count"] += 1
        cc = c.get("c") or [0, 0, 0]
        if len(g["positions"]) < 4:
            g["positions"].append([round(float(x), 2) for x in cc[:3]])
    rows = sorted(groups.values(), key=lambda g: (-g["d"], not g["through"]))
    for i, g in enumerate(rows):
        g["no"] = i + 1
        g["spec"] = "Ø%.2f %s" % (g["d"], "通孔" if g["through"] else "盲孔")
    return rows


def auto_gdt(meta: dict | None, rows: list[dict], spec: dict) -> list[dict]:
    if spec.get("gdt"):
        return [dict(x) for x in spec["gdt"] if isinstance(x, dict)]
    g = [
        {"feature": "底面（基准 A）", "symbol": "平面度", "tol": "0.05", "datum": ""},
        {"feature": "顶面", "symbol": "平行度", "tol": "0.05", "datum": "A"},
    ]
    for r in rows[:4]:
        if r["through"]:
            g.append({"feature": "Ø%.1f 通孔 ×%d" % (r["d"], r["count"]), "symbol": "位置度", "tol": "Ø0.2", "datum": "A|B|C"})
        else:
            g.append({"feature": "Ø%.1f 盲孔 ×%d" % (r["d"], r["count"]), "symbol": "垂直度", "tol": "0.05", "datum": "A"})
    if not rows:
        g.append({"feature": "外轮廓", "symbol": "线轮廓度", "tol": "0.1", "datum": "A|B|C"})
    return g


def build_drawing(tris: np.ndarray, meta: dict | None = None, spec: dict | None = None, bom: list[dict] | None = None) -> dict:
    """生成增强工程图数据模型（供 SVG / DXF 渲染与前端预览）。"""
    meta = meta or {}
    sp = merge_spec(spec, str(meta.get("name") or ""))
    if bom:
        sp["bom"] = [dict(b) for b in bom]
    allp = tris.reshape(-1, 3)
    bmin, bmax = allp.min(axis=0), allp.max(axis=0)
    bbox = [round(float(bmax[i] - bmin[i]), 3) for i in range(3)]
    if meta.get("bbox") and len(meta["bbox"]) == 3:
        bbox = [round(float(x), 3) for x in meta["bbox"]]
    edges3 = feature_edges(tris)
    views_wanted = [v for v in (sp.get("views") or ["front", "top", "right", "iso"]) if v in VIEW_DEFS]
    views = {}
    for vn in views_wanted:
        views[vn] = make_view(edges3, tris, vn)
    # 剖视
    section = None
    sec_cfg = sp.get("section") or {}
    if sec_cfg.get("enabled", True) and len(tris) > 0:
        sc = section_cut(tris, sec_cfg.get("axis", "x"), sec_cfg.get("frac", 0.5))
        if sc.get("ok"):
            sec_ax = sc["axis"]
            sc["label"] = "%s—%s" % (sc.get("label", "A"), "A")
            sc["plane"] = {"x": "X", "y": "Y", "z": "Z"}[sec_ax]
            section = sc
    # 局部放大：俯视图上取最大孔
    detail = None
    rows = hole_rows(meta)
    if sp.get("detail") and "top" in views and rows:
        top = views["top"]
        b = top["bounds"]
        big = max([c for c in (meta.get("cyl") or []) if isinstance(c, dict) and c.get("kind") == "hole"], key=lambda c: float(c.get("d") or 0), default=None)
        if big is not None:
            cu, cv = float(big["c"][0]), float(big["c"][1])
            rad = max(float(big["d"]) * 1.6, 0.12 * max(b[2] - b[0], b[3] - b[1]), 3.0)
            rad = min(rad, 0.45 * max(b[2] - b[0], b[3] - b[1]))
            detail = {"label": "I", "center": [round(cu, 3), round(cv, 3)], "radius": round(rad, 3), "scale": 2.0,
                      "hole_d": round(float(big.get("d") or 0), 2), "hole_axis": str(big.get("axis") or ""),
                      "through": bool(big.get("through"))}
    gdt = auto_gdt(meta, rows, sp)
    title = {
        "title": sp.get("title") or "零件图", "doc_no": sp.get("doc_no") or ("OWL-%s-001" % date.today().strftime("%Y%m%d")),
        "material": sp.get("material") or str(meta.get("material") or "—"), "designer": sp.get("designer") or "—",
        "company": sp.get("company") or "Owl-cad", "date": sp.get("date") or date.today().isoformat(),
        "projection": "第一角" if str(sp.get("projection", "first")).startswith("f") else "第三角",
        "scale": 1.0, "weight_g": round(float(meta.get("mass_g") or 0), 1), "volume_cm3": round(float(meta.get("volume") or 0) / 1000.0, 2),
        "notes": sp.get("notes") or [], "bom_title": sp.get("bom_title") or "明细表",
    }
    return {"ok": True, "bbox": bbox, "bmin": [round(float(x), 3) for x in bmin], "bmax": [round(float(x), 3) for x in bmax],
            "views": views, "view_order": views_wanted, "section": section, "detail": detail, "holes": rows,
            "bom": sp.get("bom") or [], "gdt": gdt, "title": title, "spec": sp,
            "edge_count": int(len(edges3)), "triangles": int(len(tris))}


# ═══════════════════════ 图元合成（SVG 与 DXF 共用） ═══════════════════════

def _line(a, b, layer="VISIBLE"):
    return {"t": "line", "a": [float(a[0]), float(a[1])], "b": [float(b[0]), float(b[1])], "layer": layer}


def _rect(a, b, layer="BORDER"):
    return {"t": "rect", "a": [float(a[0]), float(a[1])], "b": [float(b[0]), float(b[1])], "layer": layer}


def _txt(s, x, y, h=3.2, layer="TEXT", anchor="start", bold=False):
    return {"t": "text", "s": str(s), "x": float(x), "y": float(y), "h": float(h), "layer": layer, "anchor": anchor, "bold": bool(bold)}


def _poly(pts, layer="HATCH", close=False):
    return {"t": "poly", "pts": [[float(p[0]), float(p[1])] for p in pts], "layer": layer, "close": bool(close)}


def _circle(c, r, layer="VISIBLE"):
    return {"t": "circle", "c": [float(c[0]), float(c[1])], "r": float(r), "layer": layer}


def _clip_seg(a, b, box):
    """线段包围盒裁剪（保留与框相交的段）。"""
    x0, y0, x1, y1 = box
    if max(a[0], b[0]) < x0 or min(a[0], b[0]) > x1 or max(a[1], b[1]) < y0 or min(a[1], b[1]) > y1:
        return None
    return a, b


def _draw_view(prims, view, P, box, scale, label=True, with_dims=False, clip=True):
    for kind, layer in (("hidden", "HIDDEN"), ("visible", "VISIBLE")):
        for a, b in view.get(kind) or []:
            pa, pb = P(*a), P(*b)
            if clip:
                r = _clip_seg(pa, pb, box)
                if r is None:
                    continue
            prims.append(_line(pa, pb, layer))
    if label:
        prims.append(_txt(VIEW_NAMES.get(view["name"], view["name"]), (box[0] + box[2]) / 2.0, box[3] + 5.5, 3.4, "TEXT", "middle"))
    if not with_dims:
        return
    b = view["bounds"]
    x0, y0, x1, y1 = b
    # 水平尺寸（下方）
    pa, pb = P(x0, y0), P(x1, y0)
    dy = 9.0
    prims.append(_line((pa[0], pa[1] + 2), (pa[0], pa[1] + dy + 2), "DIM"))
    prims.append(_line((pb[0], pb[1] + 2), (pb[0], pb[1] + dy + 2), "DIM"))
    prims.append(_line((pa[0] - 1, pa[1] + dy), (pb[0] + 1, pb[1] + dy), "DIM"))
    prims.append(_txt("%.1f" % (x1 - x0), (pa[0] + pb[0]) / 2.0, pa[1] + dy - 1.2, 3.0, "DIM", "middle"))
    # 垂直尺寸（左侧）
    dx = 9.0
    prims.append(_line((pa[0] - 2, pa[1]), (pa[0] - dx, pa[1]), "DIM"))
    prims.append(_line((pb[0] - 2, pb[1]), (pb[0] - dx, pb[1]), "DIM"))
    prims.append(_line((pa[0] - dx, pa[1] - 1), (pb[0] - dx, pb[1] + 1), "DIM"))
    midy = (pa[1] + pb[1]) / 2.0
    prims.append({"t": "text", "s": "%.1f" % (y1 - y0), "x": pa[0] - dx - 1.5, "y": midy, "h": 3.0, "layer": "DIM", "anchor": "middle", "bold": False, "rot": -90})


def compose_sheets(dw: dict) -> list[dict]:
    """把数据模型合成为若干图纸页（每页为图元列表，页面坐标 mm，Y 向下）。"""
    sheets: list[dict] = []
    title = dw["title"]
    views = dw["views"]
    order = [v for v in dw["view_order"] if v in ("front", "top", "right", "iso")]
    bbox = dw["bbox"]

    # ── 第 1 页：零件图（四视图 + 总尺寸 + 标题栏 + 技术要求 + GD&T）──
    prims: list[dict] = [_rect((10, 10), (PAGE_W - 10, PAGE_H - 10), "BORDER")]
    boxes = {"front": (24, 22, 136, 128), "top": (24, 146, 136, 236), "right": (146, 22, 252, 128), "iso": (146, 146, 252, 236)}
    # 全局比例
    s_cap = 99.0
    for vn in order:
        b = views[vn]["bounds"]
        bx = boxes[vn]
        ew, eh = max(1e-6, b[2] - b[0]), max(1e-6, b[3] - b[1])
        s_cap = min(s_cap, (bx[2] - bx[0]) * 0.80 / ew, (bx[3] - bx[1]) * 0.78 / eh)
    sc = _round_scale(min(s_cap, 6.0))
    title["scale"] = sc
    for vn in order:
        v = views[vn]
        b = v["bounds"]
        cu, cv = (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0
        bx = boxes[vn]
        cx, cy = (bx[0] + bx[2]) / 2.0, (bx[1] + bx[3]) / 2.0
        if vn in ("front", "top", "right"):
            cy += 4.0          # 给下方标题/尺寸留空间

        def P(u, v_, cu=cu, cv=cv, cx=cx, cy=cy, sc=sc):
            return (cx + (u - cu) * sc, cy - (v_ - cv) * sc)

        _draw_view(prims, v, P, bx, sc, label=True, with_dims=vn in ("front", "right", "top"))
    # 右列：技术要求 + GD&T + 属性摘要
    rx0, rx1 = 258.0, PAGE_W - 14.0
    y = 26.0
    prims.append(_txt("技术要求", rx0, y, 4.0, "TEXT", "start", True))
    y += 6.0
    for i, note in enumerate(title["notes"]):
        prims.append(_txt("%d. %s" % (i + 1, note), rx0, y, 3.0, "TEXT"))
        y += 5.0
    y += 3.0
    prims.append(_txt("几何公差（GD&T）", rx0, y, 4.0, "TEXT", "start", True))
    y += 3.0
    cw = [0, 34.0, 22.0, 20.0, rx1 - rx0]
    hdr = ["特征", "公差类型", "公差值", "基准"]
    ry = y
    prims.append(_rect((rx0, ry), (rx1, ry + 6), "TABLE"))
    for k in range(1, 4):
        prims.append(_line((rx0 + cw[k], ry), (rx0 + cw[k], ry + 6), "TABLE"))
    xx = rx0
    for k, hname in enumerate(hdr):
        prims.append(_txt(hname, xx + cw[k] / 2.0 + (2 if k == 0 else 0), ry + 4.2, 2.7, "TEXT", "start" if k == 0 else "middle"))
        xx += cw[k]
    ry += 6.0
    for g in dw["gdt"][:9]:
        prims.append(_line((rx0, ry), (rx1, ry), "TABLE"))
        prims.append(_line((rx0 + cw[1], ry), (rx0 + cw[1], ry + 6), "TABLE"))
        prims.append(_line((rx0 + cw[2], ry), (rx0 + cw[2], ry + 6), "TABLE"))
        prims.append(_line((rx0 + cw[3], ry), (rx0 + cw[3], ry + 6), "TABLE"))
        prims.append(_txt(g.get("feature", "")[:14], rx0 + 1.5, ry + 4.2, 2.7, "TEXT"))
        prims.append(_txt(g.get("symbol", ""), rx0 + cw[1] + (cw[2] - cw[1]) / 2.0, ry + 4.2, 2.7, "TEXT", "middle"))
        prims.append(_txt(g.get("tol", ""), rx0 + cw[2] + (cw[3] - cw[2]) / 2.0, ry + 4.2, 2.7, "TEXT", "middle"))
        prims.append(_txt(g.get("datum", ""), rx0 + cw[3] + (cw[4] - cw[3]) / 2.0, ry + 4.2, 2.7, "TEXT", "middle"))
        ry += 6.0
    prims.append(_rect((rx0, y), (rx1, ry), "TABLE"))
    y = ry + 9.0
    prims.append(_txt("基本参数", rx0, y, 4.0, "TEXT", "start", True))
    y += 5.5
    info = [("外形尺寸", "%.1f × %.1f × %.1f mm" % tuple(bbox)), ("体积", "%.2f cm³" % title["volume_cm3"]),
            ("估算质量", "%.1f g" % title["weight_g"]), ("特征边 / 三角面", "%d / %d" % (dw["edge_count"], dw["triangles"])),
            ("孔特征数", "%d 组 %d 个" % (len(dw["holes"]), sum(h["count"] for h in dw["holes"])))]
    for k, v in info:
        prims.append(_txt("%s：%s" % (k, v), rx0, y, 3.0, "TEXT"))
        y += 5.0
    # 标题栏
    tx0, tx1, ty0, ty1 = 240.0, PAGE_W - 10.0, PAGE_H - 46.0, PAGE_H - 10.0
    prims.append(_rect((tx0, ty0), (tx1, ty1), "TITLE"))
    prims.append(_line((tx0, ty0 + 12), (tx1, ty0 + 12), "TITLE"))
    prims.append(_txt(title["title"][:22], (tx0 + tx1) / 2.0, ty0 + 8.2, 5.2, "TEXT", "middle", True))
    rows = [("图号", title["doc_no"], "比例", "1:%g" % (1.0 / sc) if sc < 1 else "%g:1" % sc),
            ("材料", title["material"], "投影", title["projection"]),
            ("设计", title["designer"], "日期", title["date"]),
            ("质量 %.1fg" % title["weight_g"], title["company"], "第 1 页", "共 %d 页" % (2 + (1 if dw["bom"] else 0)))]
    rh = (ty1 - ty0 - 12.0) / 4.0
    for i, (a, b, c, d) in enumerate(rows):
        yy = ty0 + 12.0 + i * rh
        if i > 0:
            prims.append(_line((tx0, yy), (tx1, yy), "TITLE"))
        prims.append(_txt(a, tx0 + 2.0, yy + rh * 0.68, 2.6, "TEXT"))
        prims.append(_txt(b, tx0 + 16.0, yy + rh * 0.68, 2.6, "TEXT"))
        prims.append(_txt(c, tx0 + 92.0, yy + rh * 0.68, 2.6, "TEXT"))
        prims.append(_txt(d, tx0 + 110.0, yy + rh * 0.68, 2.6, "TEXT"))
    for xv in (tx0 + 14.0, tx0 + 90.0, tx0 + 108.0):
        prims.append(_line((xv, ty0 + 12), (xv, ty1), "TITLE"))
    sheets.append({"index": 1, "title": "零件图（四视图）", "prims": prims})

    # ── 第 2 页：剖视图 + 局部放大 + 孔表 ──
    p2: list[dict] = [_rect((10, 10), (PAGE_W - 10, PAGE_H - 10), "BORDER")]
    p2.append(_txt("第 2 页  剖视图与孔表", 16, 20, 4.6, "TEXT", "start", True))
    # 剖视
    sec = dw.get("section")
    sbox = (26.0, 34.0, 240.0, 180.0)
    if sec:
        b = sec["bounds"]
        ew, eh = max(1e-6, b[2] - b[0]), max(1e-6, b[3] - b[1])
        s2 = _round_scale(min((sbox[2] - sbox[0]) * 0.8 / ew, (sbox[3] - sbox[1]) * 0.8 / eh, 8.0))
        cu, cv = (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0
        cx, cy = (sbox[0] + sbox[2]) / 2.0, (sbox[1] + sbox[3]) / 2.0

        def PS(u, v_, cu=cu, cv=cv, cx=cx, cy=cy, s2=s2):
            return (cx + (u - cu) * s2, cy - (v_ - cv) * s2)

        pl = {"x": "YZ 平面", "y": "XZ 平面", "z": "XY 平面"}.get(sec["axis"], "")
        p2.append(_txt("A—A 剖视图（%s，%s = %.1f mm）  比例 %g:1" % (pl, sec["plane"], sec["pos"], s2), sbox[0], sbox[1] - 4, 3.4, "SECTION"))
        for a, b2 in sec["segments"]:
            p2.append(_line(PS(*a), PS(*b2), "SECTION"))
        for run in sec["hatch"]:
            pts = [PS(u, v_) for u, v_ in run]
            p2.append(_poly(pts, "HATCH"))
        p2.append(_txt("剖面线：45° 细实线", sbox[0], sbox[3] + 6, 2.8, "TEXT"))
        # 剖面尺寸
        pa, pb = PS(b[0], b[1]), PS(b[2], b[1])
        dy = 9.0
        p2.append(_line((pa[0], pa[1] + 11), (pa[0], pa[1] + dy + 11), "DIM"))
        p2.append(_line((pb[0], pb[1] + 11), (pb[0], pb[1] + dy + 11), "DIM"))
        p2.append(_line((pa[0] - 1, pa[1] + dy + 11), (pb[0] + 1, pb[1] + dy + 11), "DIM"))
        p2.append(_txt("%.1f" % (b[2] - b[0]), (pa[0] + pb[0]) / 2.0, pa[1] + dy + 10.0, 3.0, "DIM", "middle"))
    else:
        p2.append(_txt("当前模型未生成剖视图（剖切平面为空或已关闭）", sbox[0], sbox[1] + 10, 3.2, "TEXT"))
    # 局部放大
    det = dw.get("detail")
    dbox = (256.0, 34.0, 404.0, 150.0)
    if det and "top" in views:
        top = views["top"]
        cu, cv = det["center"]
        r = det["radius"]
        cx, cy = (dbox[0] + dbox[2]) / 2.0 - 6.0, (dbox[1] + dbox[3]) / 2.0 + 4.0
        rr = min((dbox[2] - dbox[0]) / 2.0 - 14.0, (dbox[3] - dbox[1]) / 2.0 - 14.0)
        k = rr / max(r, 1e-6)
        p2.append(_txt("局部放大 %s（%g:1）" % (det["label"], round(det["scale"], 2)), dbox[0], dbox[1] - 4, 3.4, "SECTION"))
        p2.append(_circle((cx, cy), rr, "BORDER"))
        for kind, layer in (("hidden", "HIDDEN"), ("visible", "VISIBLE")):
            for a, b3 in top.get(kind) or []:
                pa = (cx + (a[0] - cu) * k, cy - (a[1] - cv) * k)
                pb = (cx + (b3[0] - cu) * k, cy - (b3[1] - cv) * k)
                if max(pa[0], pb[0]) < cx - rr or min(pa[0], pb[0]) > cx + rr or max(pa[1], pb[1]) < cy - rr or min(pa[1], pb[1]) > cy + rr:
                    continue
                p2.append(_line(pa, pb, layer))
        p2.append(_txt("放大区域：俯视图 (%.1f, %.1f) 半径 %.1f mm" % (cu, cv, r), dbox[0], dbox[3] + 8, 2.8, "TEXT"))
        if det.get("hole_d"):
            p2.append(_txt("Ø%.2f %s孔" % (det["hole_d"], "通" if det.get("through") else "盲"), cx, cy - rr - 3, 3.0, "DIM", "middle"))
    else:
        p2.append(_txt("无局部放大特征（模型中未检测到圆柱孔）", dbox[0], dbox[1] + 10, 3.2, "TEXT"))
    # 孔表
    rows = dw.get("holes") or []
    ty = 212.0
    p2.append(_txt("孔表", 26, ty - 3, 4.2, "TEXT", "start", True))
    cols = [("序号", 14), ("规格", 34), ("数量", 16), ("轴向", 16), ("通/盲", 18), ("位置 (X, Y, Z)", 150)]
    widths = [c[1] for c in cols]
    tw = sum(widths)
    p2.append(_rect((26, ty), (26 + tw, ty + 7), "TABLE"))
    xx = 26.0
    for (name, w), _c in zip(cols, cols):
        p2.append(_txt(name, xx + w / 2.0, ty + 4.8, 2.8, "TEXT", "middle"))
        xx += w
    yy = ty + 7.0
    rh = 6.2
    if not rows:
        p2.append(_txt("（未检测到贯通/盲孔圆柱特征）", 28, yy + 4.5, 2.8, "TEXT"))
        yy += rh
    for r in rows[:14]:
        pos = "；".join("(%.1f, %.1f, %.1f)" % tuple(p) for p in r["positions"][:2])
        if r["count"] > 2:
            pos += " 等 %d 处" % r["count"]
        vals = [str(r["no"]), r["spec"], str(r["count"]), r["axis"], "通" if r["through"] else "盲", pos]
        xx = 26.0
        p2.append(_line((26, yy), (26 + tw, yy), "TABLE"))
        for (name, w), val in zip(cols, vals):
            p2.append(_txt(val, xx + (w / 2.0 if name in ("序号", "数量", "轴向", "通/盲") else 2.0), yy + 4.4, 2.7, "TEXT",
                            "middle" if name in ("序号", "数量", "轴向", "通/盲") else "start"))
            xx += w
        yy += rh
    p2.append(_rect((26, ty), (26 + tw, yy), "TABLE"))
    xx = 26.0
    for name, w in cols[:-1]:
        xx += w
        p2.append(_line((xx, ty), (xx, yy), "TABLE"))
    # 第 2 页标题栏（简）
    p2.append(_rect((240, PAGE_H - 30), (PAGE_W - 10, PAGE_H - 10), "TITLE"))
    p2.append(_txt("%s  ·  %s" % (title["title"], title["doc_no"]), 246, PAGE_H - 18, 3.6, "TEXT", "start", True))
    p2.append(_txt("第 2 页  共 %d 页   Owl-cad" % (2 + (1 if dw["bom"] else 0)), 246, PAGE_H - 12.5, 2.8, "TEXT"))
    sheets.append({"index": 2, "title": "剖视图与孔表", "prims": p2})

    # ── 第 3 页：BOM 明细表（有装配项时）──
    bom = dw.get("bom") or []
    if bom:
        p3: list[dict] = [_rect((10, 10), (PAGE_W - 10, PAGE_H - 10), "BORDER")]
        p3.append(_txt("第 3 页  %s" % title["bom_title"], 18, 24, 5.0, "TEXT", "start", True))
        cols = [("序号", 16), ("名称", 82), ("数量", 18), ("材料 / 规格", 76), ("单重 (g)", 30), ("备注", 110)]
        widths = [c[1] for c in cols]
        x0, y0 = 30.0, 40.0
        rh = 9.0
        p3.append(_rect((x0, y0), (x0 + sum(widths), y0 + 9), "TABLE"))
        xx = x0
        for name, w in cols:
            p3.append(_txt(name, xx + w / 2.0, y0 + 6.2, 3.2, "TEXT", "middle", True))
            xx += w
        yy = y0 + 9.0
        for i, b in enumerate(bom[:18]):
            vals = [str(b.get("no", i + 1)), str(b.get("name", "")), str(b.get("qty", 1)), str(b.get("material", "")),
                    ("%.2f" % float(b["mass_g"])) if b.get("mass_g") not in (None, "") else "", str(b.get("remark", ""))]
            p3.append(_line((x0, yy), (x0 + sum(widths), yy), "TABLE"))
            xx = x0
            for (name, w), val in zip(cols, vals):
                p3.append(_txt(val[:28], xx + (w / 2.0 if name in ("序号", "数量", "单重 (g)") else 2.0), yy + 6.0, 3.0, "TEXT",
                                "middle" if name in ("序号", "数量", "单重 (g)") else "start"))
                xx += w
            yy += rh
        p3.append(_rect((x0, y0), (x0 + sum(widths), yy), "TABLE"))
        xx = x0
        for name, w in cols[:-1]:
            xx += w
            p3.append(_line((xx, y0), (xx, yy), "TABLE"))
        tot = sum(float(b.get("mass_g") or 0) * float(b.get("qty") or 1) for b in bom)
        p3.append(_txt("合计：%d 项，总重约 %.1f g" % (len(bom), tot), x0 + 2, yy + 8, 3.2, "TEXT"))
        p3.append(_txt("说明：装配明细由装配体各部件汇总，材料/单重来自项目估算（默认密度）", x0 + 2, yy + 15, 2.8, "TEXT"))
        sheets.append({"index": 3, "title": title["bom_title"], "prims": p3})
    return sheets


# ═══════════════════════ SVG 输出 ═══════════════════════

_SVG_LAYER_STYLE = {
    "VISIBLE": ("#0f172a", 1.25, ""),
    "HIDDEN": ("#64748b", 0.75, "5 3"),
    "DIM": ("#1d4ed8", 0.8, ""),
    "SECTION": ("#0f172a", 1.3, ""),
    "HATCH": ("#94a3b8", 0.6, ""),
    "BORDER": ("#0f172a", 1.6, ""),
    "TITLE": ("#0f172a", 0.9, ""),
    "TABLE": ("#475569", 0.6, ""),
    "TEXT": ("#0f172a", 0, ""),
}


def _esc(s) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def drawing_svg(dw: dict, sheets: list[dict] | None = None) -> str:
    sheets = sheets if sheets is not None else compose_sheets(dw)
    px = 2.6                              # 每 mm 像素数
    gap = 16.0
    W = PAGE_W * px
    H = len(sheets) * (PAGE_H * px) + (len(sheets) - 1) * gap
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="%.0f" height="%.0f" viewBox="0 0 %.2f %.2f">' % (W, H, W, H),
           '<rect width="100%" height="100%" fill="#e2e8f0"/>']
    for si, sh in enumerate(sheets):
        oy = si * (PAGE_H * px + gap)
        out.append('<g transform="translate(0 %.2f)">' % oy)
        out.append('<rect x="0" y="0" width="%.2f" height="%.2f" fill="#ffffff"/>' % (PAGE_W * px, PAGE_H * px))
        for p in sh["prims"]:
            layer = p.get("layer", "VISIBLE")
            col, sw, dash = _SVG_LAYER_STYLE.get(layer, ("#0f172a", 1.0, ""))
            t = p["t"]
            if t == "line":
                a, b = p["a"], p["b"]
                out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="%.2f"%s/>'
                           % (a[0] * px, a[1] * px, b[0] * px, b[1] * px, col, sw, (' stroke-dasharray="%s"' % dash) if dash else ""))
            elif t == "rect":
                a, b = p["a"], p["b"]
                x, y = min(a[0], b[0]) * px, min(a[1], b[1]) * px
                w, h = abs(b[0] - a[0]) * px, abs(b[1] - a[1]) * px
                out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="%s" stroke="%s" stroke-width="%.2f"/>'
                           % (x, y, w, h, "#f8fafc" if layer == "TITLE" else "none", col, sw))
            elif t == "circle":
                out.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="none" stroke="%s" stroke-width="%.2f"/>'
                           % (p["c"][0] * px, p["c"][1] * px, p["r"] * px, col, sw))
            elif t == "poly":
                pts = " ".join("%.2f,%.2f" % (q[0] * px, q[1] * px) for q in p["pts"])
                tag = "polygon" if p.get("close") else "polyline"
                out.append('<%s points="%s" fill="none" stroke="%s" stroke-width="%.2f"/>' % (tag, pts, col, sw))
            elif t == "text":
                s = _esc(p["s"])
                size = max(6.0, p["h"] * px * 0.92)
                anchor = p.get("anchor", "start")
                wt = ' font-weight="600"' if p.get("bold") else ""
                tr = ' transform="rotate(%.0f %.2f %.2f)"' % (-p["rot"], p["x"] * px, p["y"] * px) if p.get("rot") else ""
                fill = col if layer != "TEXT" else "#0f172a"
                out.append('<text x="%.2f" y="%.2f" font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" font-size="%.1f" fill="%s" text-anchor="%s"%s%s>%s</text>'
                           % (p["x"] * px, p["y"] * px, size, fill, anchor, wt, tr, s))
        out.append("</g>")
    out.append("</svg>")
    return "\n".join(out)


# ═══════════════════════ DXF 输出 ═══════════════════════

def drawing_dxf(dw: dict, sheets: list[dict] | None = None) -> str:
    import ezdxf

    sheets = sheets if sheets is not None else compose_sheets(dw)
    doc = ezdxf.new("R2010")
    styles = doc.styles
    if "CJK" not in styles:
        try:
            styles.add("CJK", font="simhei.ttf")
        except Exception:  # noqa: BLE001
            styles.add("CJK")
    layers = {"VISIBLE": (7, "Continuous"), "HIDDEN": (8, "DASHED"), "DIM": (5, "Continuous"), "SECTION": (7, "Continuous"),
              "HATCH": (9, "Continuous"), "BORDER": (7, "Continuous"), "TITLE": (7, "Continuous"), "TABLE": (4, "Continuous"),
              "TEXT": (7, "Continuous")}
    for name, (color, lt) in layers.items():
        if name not in doc.layers:
            try:
                doc.layers.add(name, color=color, linetype=lt)
            except Exception:  # noqa: BLE001
                doc.layers.add(name, color=color)
    msp = doc.modelspace()
    gx = 0.0
    for sh in sheets:
        ox, oy = gx, 0.0

        def T(p):
            return (p[0] + ox, (PAGE_H - p[1]) + oy)

        for p in sh["prims"]:
            layer = p.get("layer", "VISIBLE")
            if layer not in layers:
                layer = "VISIBLE"
            att = {"layer": layer}
            t = p["t"]
            if t == "line":
                msp.add_line(T(p["a"]), T(p["b"]), dxfattribs=att)
            elif t == "rect":
                a, b = p["a"], p["b"]
                pts = [T((a[0], a[1])), T((b[0], a[1])), T((b[0], b[1])), T((a[0], b[1]))]
                msp.add_lwpolyline(pts, close=True, dxfattribs=att)
            elif t == "circle":
                msp.add_circle(T(p["c"]), p["r"], dxfattribs=att)
            elif t == "poly":
                msp.add_lwpolyline([T(q) for q in p["pts"]], close=bool(p.get("close")), dxfattribs=att)
            elif t == "text":
                s = str(p["s"]).replace("\n", " ")
                h = max(1.6, p["h"] * 0.92)
                if not s.strip():
                    continue
                tx, ty = T((p["x"], p["y"]))
                te = msp.add_text(s, dxfattribs={"layer": "TEXT", "height": h, "style": "CJK"})
                anchor = p.get("anchor", "start")
                if p.get("rot"):
                    te.dxf.rotation = 90.0 if p["rot"] < 0 else float(p["rot"])
                try:
                    te.set_placement((tx, ty), align=2 if anchor == "middle" else 0)  # 2=MIDDLE_CENTER, 0=LEFT
                except Exception:  # noqa: BLE001
                    te.set_placement((tx, ty))
        gx += PAGE_W + 40.0
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue()
