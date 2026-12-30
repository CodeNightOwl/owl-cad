# -*- coding: utf-8 -*-
"""增强工程图（v1.5）：基于 STL 三角网格直接生成多图纸工程图——
四视图（主/俯/右/轴测）自动虚实线、总尺寸、剖视图 A-A（含剖面线）、局部放大 I、
孔表、BOM 明细表、简化 GD&T 特征框、自定义标题栏模板；导出多页 SVG 与多视口 DXF。"""
from __future__ import annotations

import io
import math
import re
from datetime import date

import numpy as np

# 视图定义：(由物体指向相机的方向, 上方向)。right 视图的实际方向取决于投影法（见 resolve_view_defs）。
VIEW_DEFS = {
    "front": ((0.0, -1.0, 0.0), (0.0, 0.0, 1.0)),
    "top": ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),
    "right": ((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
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


def _fit_scale(s: float) -> float:
    """在不超过 s 的前提下取标准比例；小于最小标准比例时按实际比例绘制。"""
    s = float(s)
    if not math.isfinite(s) or s <= 0:
        return STD_SCALES[0]
    if s >= STD_SCALES[-1]:
        return STD_SCALES[-1]
    if s < STD_SCALES[0]:
        return s
    return _round_scale(s)


def _is_first_angle(projection) -> bool:
    s = str(projection or "first").strip().lower()
    return not (s.startswith("t") or "第三" in s or "third" in s)


def resolve_view_defs(projection="first") -> dict:
    """按投影法返回视图方向：第一角为左视图（从 -X 看，放主视图右侧）；第三角为右视图（从 +X 看）。"""
    d = dict(VIEW_DEFS)
    d["right"] = ((-1.0, 0.0, 0.0) if _is_first_angle(projection) else (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
    return d


def resolve_view_names(projection="first") -> dict:
    n = dict(VIEW_NAMES)
    n["right"] = "左视图" if _is_first_angle(projection) else "右视图"
    return n


def _density_for(material, category: str = "") -> float:
    """根据材料名 / 项目类别取密度（g/cm³），无法识别时回落默认材料。"""
    try:
        from . import materials as _mats
    except Exception:  # noqa: BLE001
        return 1.24
    s = str(material or "").strip().lower()
    if s:
        tokens = re.findall(r"[a-z]*\d+[a-z0-9]*|[a-z]{2,}", s)
        for m in _mats.MATERIALS:
            mn, mk = str(m["name"]).lower(), str(m["key"]).lower()
            if s == mk or s in mn or mn in s or any(len(t) >= 2 and (t in mk or t in mn) for t in tokens):
                return float(m["density"])
    try:
        return float(_mats.pick_material(None, category)["density"])
    except Exception:  # noqa: BLE001
        return 1.24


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


def make_view(edges3: np.ndarray, tris: np.ndarray, name: str, vdefs: dict | None = None) -> dict:
    """正交投影 + 射线遮挡判定虚实线。返回 2D 线段（u,v）与包围盒。"""
    from .dfm_mold import _occluded_mask

    d, up = (vdefs or VIEW_DEFS)[name]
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


def _cluster_stations(vals: list[tuple[float, float]], tol: float) -> list[tuple[float, float]]:
    """[(coord, weight)] → 按 tol 合并邻近坐标，返回 [(加权中心, 权重)]。"""
    vals = sorted(vals)
    out: list[list[float]] = []
    acc = 0.0
    cnt = 0.0
    for c, w in vals:
        if out and (c - out[-1][0]) <= tol:
            out[-1][0] = (out[-1][0] * out[-1][1] + c * w) / (out[-1][1] + w)
            out[-1][1] += w
        else:
            out.append([c, w])
    return [(a, b) for a, b in out]


def auto_dims(view: dict, max_stops: int = 4) -> dict:
    """从可见轮廓边自动提取内部台阶位置，生成链式尺寸标注站位。
    返回 {"x": [x0, ..., x1] 或 [], "y": [y0, ..., y1] 或 [], "x_gaps": [...], "y_gaps": [...]}。"""
    b = view.get("bounds") or [0, 0, 0, 0]
    x0, y0, x1, y1 = [float(v) for v in b]
    w, h = x1 - x0, y1 - y0
    if w <= 1e-9 or h <= 1e-9:
        return {"x": [], "y": [], "x_gaps": [], "y_gaps": []}
    tol = max(0.05, 0.004 * max(w, h))

    def extract(segs, axis: int, span_other: float):
        # axis=0: 竖直边 → x 站位；axis=1: 水平边 → y 站位
        acc: list[tuple[float, float]] = []
        for a, c in segs:
            du, dv = abs(c[0] - a[0]), abs(c[1] - a[1])
            L = math.hypot(du, dv)
            if L < 1e-9:
                continue
            perp = du if axis == 0 else dv
            if perp <= 0.03 * L and L >= 0.15 * span_other:
                acc.append(((a[axis] + c[axis]) / 2.0, L))
        return acc

    # 可见边 + 隐藏边都参与台阶提取：被遮挡的台阶（如左视图背面的阶梯）同样需要标注
    segs = [(tuple(a), tuple(c)) for a, c in ((view.get("visible") or []) + (view.get("hidden") or []))]
    vx = _cluster_stations(extract(segs, 0, h), max(tol, 0.02 * w))
    vy = _cluster_stations(extract(segs, 1, w), max(tol, 0.02 * h))
    # 去掉与包围盒边界重合的站位
    margin_x = max(tol, 0.02 * w)
    margin_y = max(tol, 0.02 * h)
    inner_x = [(c, wt) for c, wt in vx if (x0 + margin_x) < c < (x1 - margin_x)]
    inner_y = [(c, wt) for c, wt in vy if (y0 + margin_y) < c < (y1 - margin_y)]
    inner_x = sorted(sorted(inner_x, key=lambda t: -t[1])[:max_stops])
    inner_y = sorted(sorted(inner_y, key=lambda t: -t[1])[:max_stops])

    def build(inner, lo, hi):
        if not inner:
            return [], []
        stops = [round(lo, 3)] + [round(c, 3) for c, _ in inner] + [round(hi, 3)]
        gaps = [round(stops[i + 1] - stops[i], 3) for i in range(len(stops) - 1)]
        return stops, gaps

    xs, xg = build(inner_x, x0, x1)
    ys, yg = build(inner_y, y0, y1)
    return {"x": xs, "y": ys, "x_gaps": xg, "y_gaps": yg}


# ═══════════════════════ 剖视图 ═══════════════════════

PLANE_LABELS = {"x": "YZ 平面", "y": "XZ 平面", "z": "XY 平面"}


def _plane_frame(axis: str = "x", normal=None):
    """剖切平面坐标系：返回 (法向 n, 平面内基 u/v, 轴名, o1, o2)。
    轴向 x/y/z 时 u/v 分别沿另外两坐标轴（x → YZ，y → XZ，z → XY）。"""
    if normal is not None:
        n = _unit(normal)
        if float(np.dot(n, n)) < 1e-12:
            raise ValueError("剖切法向量不能为零向量")
        ref = np.array([0.0, 0.0, 1.0]) if abs(float(n[2])) < 0.9 else np.array([1.0, 0.0, 0.0])
        u = _unit(np.cross(ref, n))
        v = _unit(np.cross(n, u))
        return n, u, v, "n", None, None
    ax = str(axis or "x").lower()
    if ax not in ("x", "y", "z"):
        raise ValueError("剖切方向须为 X / Y / Z（或提供法向量）")
    k = {"x": 0, "y": 1, "z": 2}[ax]
    n = np.zeros(3)
    n[k] = 1.0
    o1, o2 = [i for i in range(3) if i != k]
    u = np.zeros(3)
    u[o1] = 1.0
    v = np.zeros(3)
    v[o2] = 1.0
    return n, u, v, ax, o1, o2


def _loop_area(pts) -> float:
    """二维多边形有向面积（鞋带公式）。"""
    a = 0.0
    m = len(pts)
    for i in range(m):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % m]
        a += x1 * y2 - x2 * y1
    return 0.5 * a


def _pt_in_loop(pt, lp) -> bool:
    """射线法判断二维点是否在环内。"""
    x, y = float(pt[0]), float(pt[1])
    inside = False
    m = len(lp)
    for i in range(m):
        x1, y1 = lp[i]
        x2, y2 = lp[(i + 1) % m]
        if (y1 > y) != (y2 > y):
            xc = x1 + (y - y1) / (y2 - y1) * (x2 - x1)
            if x < xc:
                inside = not inside
    return inside


def _loops_area(loops) -> float:
    """多环轮廓毛面积：按嵌套深度奇偶加减，与环走向无关（外环+、内孔-、孔中岛+…）。"""
    valid = [lp for lp in loops if len(lp) >= 3]
    absa = [abs(_loop_area(lp)) for lp in valid]
    total = 0.0
    for i, lp in enumerate(valid):
        depth = 0
        for j, other in enumerate(valid):
            if j == i or absa[j] <= absa[i] + 1e-12:
                continue
            if _pt_in_loop(lp[0], other):
                depth += 1
        total += absa[i] if depth % 2 == 0 else -absa[i]
    return max(0.0, total)


def _hatch_loops(loops, spacing: float = 3.0) -> list:
    """在闭合轮廓环内生成 45° 剖面线（奇偶规则求交），输出每段两点的折线。"""
    inv = 1.0 / math.sqrt(2.0)
    polys = []
    s_min, s_max = float("inf"), float("-inf")
    for lp in loops:
        if len(lp) < 3:
            continue
        q = [((x + y) * inv, (x - y) * inv) for x, y in lp]
        polys.append(q)
        for s, _t in q:
            if s < s_min:
                s_min = s
            if s > s_max:
                s_max = s
    out = []
    if not polys or not math.isfinite(s_min) or spacing <= 1e-9:
        return out
    sp = max(float(spacing), 1e-6)
    s0 = math.ceil(s_min / sp) * sp
    guard = 0
    while s0 <= s_max + 1e-9 and guard < 6000:
        guard += 1
        ts = []
        for q in polys:
            m = len(q)
            for i in range(m):
                s1, t1 = q[i]
                s2, t2 = q[(i + 1) % m]
                if (s1 <= s0 < s2) or (s2 <= s0 < s1):
                    ts.append(t1 + (s0 - s1) / (s2 - s1) * (t2 - t1))
        ts.sort()
        for i in range(0, len(ts) - 1, 2):
            ta, tb = ts[i], ts[i + 1]
            if tb - ta < 1e-9:
                continue
            out.append([((s0 + ta) * inv, (s0 - ta) * inv), ((s0 + tb) * inv, (s0 - tb) * inv)])
        s0 += sp
    return out


def _stitch_loops(seg2: list, tol: float = 1e-4) -> tuple[list, list]:
    """把 2D 剖面线段缝合成闭合环与开放折线。"""
    if not seg2:
        return [], []
    q = max(float(tol), 1e-7)

    def key(p):
        return (int(round(p[0] / q)), int(round(p[1] / q)))

    segs = []
    seen = set()
    for a, b in seg2:
        ka, kb = key(a), key(b)
        if ka == kb:
            continue
        ek = (ka, kb) if ka <= kb else (kb, ka)
        if ek in seen:
            continue
        seen.add(ek)
        segs.append((a, b, ka, kb))
    adj: dict[tuple, list[int]] = {}
    for i, (_a, _b, ka, kb) in enumerate(segs):
        adj.setdefault(ka, []).append(i)
        adj.setdefault(kb, []).append(i)
    used = [False] * len(segs)

    def extend(start_k, start_pt, i0):
        pts = [start_pt]
        k = start_k
        i = i0
        guard = 0
        while guard < len(segs) + 5:
            guard += 1
            if used[i]:
                break
            used[i] = True
            _a, _b, ka, kb = segs[i]
            if ka == k:
                k2, p2 = kb, _b
            else:
                k2, p2 = ka, _a
            pts.append(p2)
            if k2 == start_k:
                return pts, True
            nxt = [j for j in adj.get(k2, []) if not used[j]]
            if not nxt:
                return pts, False
            i = nxt[0]
            k = k2
        return pts, False

    loops, chains = [], []
    for i in range(len(segs)):
        if used[i]:
            continue
        _a, _b, ka, _kb = segs[i]
        pts, closed = extend(ka, _a, i)
        if closed:
            if len(pts) >= 4:
                loops.append(pts[:-1])
        else:
            chains.append(pts)
    return loops, chains


def section_cut(tris: np.ndarray, axis: str = "x", frac: float = 0.5, max_cells: int = 52,
                pos: float | None = None, normal=None, label: str = "A") -> dict:
    """精确平面剖切（平面-三角网格求交）：返回剖面轮廓段、闭合环、45° 剖面线与剖面面积。
    axis 为 x/y/z 时 pos 是剖切平面的绝对坐标（mm）；normal 为自定义法向量时 pos 是沿法向
    相对包围盒中心的偏移（mm）。pos 为空时按包围盒比例 frac 定位（落在空腔会自动就近重试）。"""
    if len(tris) == 0:
        return {"ok": False, "segments": [], "loops": [], "hatch": [], "bounds": [0, 0, 0, 0], "reason": "空网格"}
    try:
        n, u, v, ax, o1, o2 = _plane_frame(axis, normal)
    except ValueError as e:
        return {"ok": False, "segments": [], "loops": [], "hatch": [], "bounds": [0, 0, 0, 0], "reason": str(e)}
    allp = tris.reshape(-1, 3)
    bmin, bmax = allp.min(axis=0), allp.max(axis=0)
    center = (bmin + bmax) / 2.0
    diag = float(np.linalg.norm(bmax - bmin))
    scale = max(diag, 1e-6)
    eps = max(1e-6, 1e-6 * scale)
    attempts: list[float] = []
    if ax == "n":
        ext = float(np.abs(bmax - bmin) @ np.abs(n))
        rng = [-ext / 2.0, ext / 2.0]
        if pos is not None:
            off = float(pos)
            if off < rng[0] - 1e-6 or off > rng[1] + 1e-6:
                return {"ok": False, "axis": ax, "normal": [round(float(x), 6) for x in n], "pos": round(off, 3),
                        "range": [round(float(rng[0]), 3), round(float(rng[1]), 3)],
                        "segments": [], "loops": [], "hatch": [], "bounds": [0, 0, 0, 0],
                        "reason": "剖切位置 %.2f mm 超出模型范围（%.2f ~ %.2f mm）" % (off, rng[0], rng[1])}
            attempts = [off]
        else:
            attempts = [0.0, 0.15 * ext, -0.15 * ext, 0.3 * ext, -0.3 * ext]
        pos_ret = attempts[0]
    else:
        k = {"x": 0, "y": 1, "z": 2}[ax]
        rng = [float(bmin[k]), float(bmax[k])]
        if rng[1] - rng[0] <= 1e-6:
            return {"ok": False, "axis": ax, "segments": [], "loops": [], "hatch": [], "bounds": [0, 0, 0, 0],
                    "range": [round(rng[0], 3), round(rng[1], 3)], "reason": "该方向尺寸为零，无法剖切"}
        if pos is not None:
            pval = float(pos)
            if pval < rng[0] - 1e-6 or pval > rng[1] + 1e-6:
                return {"ok": False, "axis": ax, "pos": round(pval, 3), "range": [round(rng[0], 3), round(rng[1], 3)],
                        "segments": [], "loops": [], "hatch": [], "bounds": [0, 0, 0, 0],
                        "reason": "剖切位置 %s = %.2f mm 超出模型范围（%.2f ~ %.2f mm）" % (ax.upper(), pval, rng[0], rng[1])}
            attempts = [pval]
        else:
            fr = min(0.98, max(0.02, float(frac)))
            attempts = [rng[0] + (rng[1] - rng[0]) * f for f in (fr,) + tuple(x for x in (0.5, 0.35, 0.65, 0.25, 0.75) if abs(x - fr) > 1e-6)]
        pos_ret = attempts[0]

    def _cut_at(dpos: float) -> list:
        D = (allp @ n - dpos).reshape(len(tris), 3)
        S = np.where(np.abs(D) <= eps, 0, np.where(D > 0, 1, -1))
        smin = S.min(axis=1)
        smax = S.max(axis=1)
        cand = np.nonzero((smin <= 0) & (smax >= 0) & ~((smin == 0) & (smax == 0)))[0]
        out = []
        for ti in cand.tolist():
            tri = tris[ti]
            ds = D[ti]
            ss = S[ti]
            pts: list[np.ndarray] = []
            for a in range(3):
                b = (a + 1) % 3
                sa, sb = int(ss[a]), int(ss[b])
                if sa == 0:
                    if not any(float(np.linalg.norm(tri[a] - q)) <= eps * 4 for q in pts):
                        pts.append(tri[a])
                if sa * sb < 0:
                    t = float(ds[a]) / (float(ds[a]) - float(ds[b]))
                    pt = tri[a] + (tri[b] - tri[a]) * t
                    if not any(float(np.linalg.norm(pt - q)) <= eps * 4 for q in pts):
                        pts.append(pt)
            if len(pts) >= 2:
                a2 = (float(pts[0] @ u), float(pts[0] @ v))
                b2 = (float(pts[1] @ u), float(pts[1] @ v))
                if abs(a2[0] - b2[0]) + abs(a2[1] - b2[1]) > eps * 0.5:
                    out.append((a2, b2))
        return out

    seg2: list = []
    for off in attempts:
        dpos = float(np.dot(n, center + n * off)) if ax == "n" else float(off)
        s_try = _cut_at(dpos)
        if s_try:
            seg2 = s_try
            pos_ret = float(off)
            break
    if seg2:
        # 同一条交界边可能被相邻三角面各输出一次，按端点量化去重
        dq = max(1e-5, scale * 1e-6)

        def _pk(p):
            return (int(round(p[0] / dq)), int(round(p[1] / dq)))

        seen_seg = set()
        uniq = []
        for a, b in seg2:
            ka, kb = _pk(a), _pk(b)
            if ka == kb:
                continue
            ek = (ka, kb) if ka <= kb else (kb, ka)
            if ek in seen_seg:
                continue
            seen_seg.add(ek)
            uniq.append((a, b))
        seg2 = uniq
    if not seg2:
        return {"ok": False, "axis": ax, "normal": [round(float(x), 6) for x in n], "pos": round(float(pos_ret), 3),
                "range": [round(float(rng[0]), 3), round(float(rng[1]), 3)],
                "segments": [], "loops": [], "hatch": [], "bounds": [0, 0, 0, 0], "reason": "剖切平面未与模型相交"}

    loops, chains = _stitch_loops(seg2, tol=max(1e-5, scale * 1e-6))
    if ax != "n":
        bu = [float(bmin @ u), float(bmax @ u)]
        bv = [float(bmin @ v), float(bmax @ v)]
        bounds = [min(bu), min(bv), max(bu), max(bv)]
    else:
        U = allp @ u
        V = allp @ v
        bounds = [float(U.min()), float(V.min()), float(U.max()), float(V.max())]
    area = _loops_area(loops)
    hatch_sp = max(0.8, min(6.0, max(bounds[2] - bounds[0], bounds[3] - bounds[1]) / 42.0))
    hatch = _hatch_loops(loops, hatch_sp)
    bw = max(bounds[2] - bounds[0], 1e-9)
    bh = max(bounds[3] - bounds[1], 1e-9)
    return {"ok": True, "axis": ax, "normal": [round(float(x), 6) for x in n], "pos": round(float(pos_ret), 3),
            "plane": {"x": "X", "y": "Y", "z": "Z"}.get(ax, "N"),
            "plane_label": PLANE_LABELS.get(ax, "法向剖面"), "label": label,
            "range": [round(float(rng[0]), 3), round(float(rng[1]), 3)],
            "segments": [[[round(float(a[0]), 4), round(float(a[1]), 4)], [round(float(b[0]), 4), round(float(b[1]), 4)]] for a, b in seg2],
            "loops": [[[round(float(x), 4), round(float(y), 4)] for x, y in lp] for lp in loops],
            "chains": [[[round(float(x), 4), round(float(y), 4)] for x, y in ch] for ch in chains],
            "hatch": [[[round(float(x), 4), round(float(y), 4)] for x, y in run] for run in hatch],
            "bounds": [round(float(x), 4) for x in bounds], "closed": bool(loops) and not chains,
            "area": round(float(area), 3), "inside_ratio": round(min(1.0, area / (bw * bh)), 3)}


# ═══════════════════════ 数据组装 ═══════════════════════

def default_spec(name: str = "") -> dict:
    return {
        "title": name or "零件图", "doc_no": "", "material": "", "designer": "", "company": "", "date": "",
        "projection": "first", "notes": ["未注公差按 GB/T 1804-m", "未注圆角 R1~R2，去除毛刺锐边"],
        "views": ["front", "top", "right", "iso"],
        "section": {"enabled": True, "axis": "x", "frac": 0.5, "pos": None, "normal": None},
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
    vdefs = resolve_view_defs(sp.get("projection"))
    views = {}
    for vn in views_wanted:
        views[vn] = make_view(edges3, tris, vn, vdefs)
        if vn in ("front", "top", "right"):
            views[vn]["auto_dims"] = auto_dims(views[vn])
    # 剖视
    section = None
    section_error = None
    sec_cfg = sp.get("section") or {}
    if sec_cfg.get("enabled", True) and len(tris) > 0:
        nrm = sec_cfg.get("normal")
        if isinstance(nrm, (list, tuple)) and len(nrm) == 3:
            try:
                nrm = [float(x) for x in nrm]
            except (TypeError, ValueError):
                nrm = None
            if nrm is not None and sum(abs(x) for x in nrm) < 1e-9:
                nrm = None
        else:
            nrm = None
        axis = "x" if nrm is not None else str(sec_cfg.get("axis") or "x").lower()
        pv = sec_cfg.get("pos")
        try:
            p_num = float(pv) if pv not in (None, "") else None
        except (TypeError, ValueError):
            p_num = None
        try:
            fr = float(sec_cfg.get("frac", 0.5))
        except (TypeError, ValueError):
            fr = 0.5
        if nrm is not None:
            sc = section_cut(tris, "x", pos=(0.0 if p_num is None else p_num), normal=nrm)
        elif p_num is not None:
            sc = section_cut(tris, axis, pos=p_num)
        else:
            sc = section_cut(tris, axis, frac=fr)
        if sc.get("ok"):
            sc["label"] = "A—A"
            section = sc
        else:
            section_error = str(sc.get("reason") or "剖切失败")
    # 局部放大：俯视图上取最大孔
    detail = None
    rows = hole_rows(meta)
    if sp.get("detail") and "top" in views and rows:
        top = views["top"]
        b = top["bounds"]
        # 俯视图中只有轴向为 Z 的孔显示为圆，局部放大以 Z 向孔为准
        big = max([c for c in (meta.get("cyl") or []) if isinstance(c, dict) and c.get("kind") == "hole"
                   and str(c.get("axis") or "Z").upper() == "Z"], key=lambda c: float(c.get("d") or 0), default=None)
        if big is not None:
            cu, cv = float(big["c"][0]), float(big["c"][1])
            rad = max(float(big["d"]) * 1.6, 0.12 * max(b[2] - b[0], b[3] - b[1]), 3.0)
            rad = min(rad, 0.45 * max(b[2] - b[0], b[3] - b[1]))
            detail = {"label": "I", "center": [round(cu, 3), round(cv, 3)], "radius": round(rad, 3), "scale": 2.0,
                      "hole_d": round(float(big.get("d") or 0), 2), "hole_axis": str(big.get("axis") or ""),
                      "through": bool(big.get("through"))}
    gdt = auto_gdt(meta, rows, sp)
    mat_name = str(sp.get("material") or meta.get("material") or "").strip()
    vol_mm3 = float(meta.get("volume") or 0)
    if vol_mm3 <= 0 and tris is not None and len(tris) > 0:
        try:  # 有向四面体体积之和（闭合网格）
            vv = np.asarray(tris, float)
            vol_mm3 = abs(float(np.einsum("ij,ij->i", vv[:, 0], np.cross(vv[:, 1], vv[:, 2])).sum())) / 6.0
        except Exception:  # noqa: BLE001
            vol_mm3 = 0.0
    mass_g = float(meta.get("mass_g") or 0)
    if mass_g <= 0 and vol_mm3 > 0:
        mass_g = vol_mm3 / 1000.0 * _density_for(mat_name, str(meta.get("category") or ""))
    title = {
        "title": sp.get("title") or "零件图", "doc_no": sp.get("doc_no") or ("OWL-%s-001" % date.today().strftime("%Y%m%d")),
        "material": mat_name or "—", "designer": sp.get("designer") or "—",
        "company": sp.get("company") or "Owl-cad", "date": sp.get("date") or date.today().isoformat(),
        "projection": "第一角" if _is_first_angle(sp.get("projection")) else "第三角",
        "scale": 1.0, "weight_g": round(mass_g, 1), "volume_cm3": round(vol_mm3 / 1000.0, 2),
        "notes": sp.get("notes") or [], "bom_title": sp.get("bom_title") or "明细表",
    }
    auto_dim_map = {vn: views[vn]["auto_dims"] for vn in views if views[vn].get("auto_dims") and (views[vn]["auto_dims"]["x"] or views[vn]["auto_dims"]["y"])}
    # 孔标注：俯视图上每个规格取首个孔位做引线标注（Ø 直径 × 数量 通孔/盲孔）
    callouts = []
    if "top" in views:
        tb = views["top"]["bounds"]
        for r in rows[:5]:
            pos = (r.get("positions") or [[]])[0]
            if len(pos) < 2:
                continue
            cu, cv = float(pos[0]), float(pos[1])
            if not (tb[0] - 1e-6 <= cu <= tb[2] + 1e-6 and tb[1] - 1e-6 <= cv <= tb[3] + 1e-6):
                continue
            callouts.append({"no": r["no"], "d": r["d"], "count": r["count"], "through": r["through"],
                             "u": round(cu, 3), "v": round(cv, 3),
                             "text": "%d×Ø%g %s" % (r["count"], round(r["d"], 2), "通孔" if r["through"] else "盲孔"),
                             "positions": r.get("positions") or []})
    return {"ok": True, "bbox": bbox, "bmin": [round(float(x), 3) for x in bmin], "bmax": [round(float(x), 3) for x in bmax],
            "views": views, "view_order": views_wanted, "section": section, "section_error": section_error, "detail": detail, "holes": rows,
            "auto_dims": auto_dim_map, "hole_callouts": callouts,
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


def _clip_seg_circle(a, b, c, r):
    """线段对圆（圆心 c，半径 r）的精确裁剪，返回圆内子段或 None。"""
    dx, dy = b[0] - a[0], b[1] - a[1]
    fx, fy = a[0] - c[0], a[1] - c[1]
    A = dx * dx + dy * dy
    if A < 1e-12:
        return None
    B = 2.0 * (fx * dx + fy * dy)
    C = fx * fx + fy * fy - r * r
    disc = B * B - 4.0 * A * C
    if disc <= 0.0:
        return (a, b) if C <= 0.0 else None
    sq = math.sqrt(disc)
    t1 = max(0.0, (-B - sq) / (2.0 * A))
    t2 = min(1.0, (-B + sq) / (2.0 * A))
    if t2 - t1 < 1e-6:
        return None
    return ((a[0] + dx * t1, a[1] + dy * t1), (a[0] + dx * t2, a[1] + dy * t2))


def _dimfmt(v: float) -> str:
    v = abs(float(v))
    if v >= 10:
        return "%.1f" % v
    return ("%.2f" % v).rstrip("0").rstrip(".") or "0"


def _draw_chain_dims(prims, view, P, scale=1.0):
    """内部台阶链式尺寸：x 站位标在下方，y 站位标在左侧。
    图面间距过小的链（缩尺后相邻站位 < 6mm）直接省略，避免数字重叠。"""
    ad = view.get("auto_dims") or {}
    b = view["bounds"]
    x0, y0, x1, y1 = b
    sc = max(float(scale or 1.0), 1e-6)
    xs = ad.get("x") or []
    if len(xs) >= 3 and (xs[-1] - xs[0]) * sc >= 24.0 and all((c - a) * sc >= 6.0 for a, c in zip(xs[:-1], xs[1:])):
        base_y = P(x0, y0)[1]
        dy = 16.5
        yy = base_y + dy
        pts = [P(s, y0)[0] for s in xs]
        for px in pts:
            prims.append(_line((px, base_y + 2.0), (px, yy + 1.5), "DIM"))
        prims.append(_line((pts[0] - 1.0, yy), (pts[-1] + 1.0, yy), "DIM"))
        for a, c in zip(pts[:-1], pts[1:]):
            mx = (a + c) / 2.0
            prims.append(_line((a, yy - 1.3), (a, yy + 1.3), "DIM"))
            prims.append(_line((c, yy - 1.3), (c, yy + 1.3), "DIM"))
            prims.append(_txt(_dimfmt(c - a), mx, yy - 1.0, 2.6, "DIM", "middle"))
        prims.append(_line((pts[-1], yy - 1.3), (pts[-1], yy + 1.3), "DIM"))
    ys = ad.get("y") or []
    if len(ys) >= 3 and (ys[-1] - ys[0]) * sc >= 24.0 and all((c - a) * sc >= 6.0 for a, c in zip(ys[:-1], ys[1:])):
        base_x = P(x0, y0)[0]
        dx = 16.5
        xx = base_x - dx
        pts = [P(x0, s)[1] for s in ys]
        for py in pts:
            prims.append(_line((base_x - 2.0, py), (xx - 1.5, py), "DIM"))
        prims.append(_line((xx, pts[0] - 1.0), (xx, pts[-1] + 1.0), "DIM"))
        for a, c in zip(pts[:-1], pts[1:]):
            my = (a + c) / 2.0
            prims.append(_line((xx - 1.3, a), (xx + 1.3, a), "DIM"))
            prims.append(_line((xx - 1.3, c), (xx + 1.3, c), "DIM"))
            prims.append({"t": "text", "s": _dimfmt(c - a), "x": xx - 1.3, "y": my, "h": 2.6, "layer": "DIM",
                          "anchor": "middle", "bold": False, "rot": -90})
        prims.append(_line((xx - 1.3, pts[-1]), (xx + 1.3, pts[-1]), "DIM"))


def _draw_hole_callouts(prims, P, box, callouts):
    """俯视图孔标注：中心十字 + 引线 + 数量×Ø直径 通孔/盲孔。"""
    for co in callouts:
        cx, cy = P(co["u"], co["v"])
        for pos in co.get("positions") or []:
            if len(pos) >= 2:
                px, py = P(pos[0], pos[1])
                prims.append(_line((px - 1.6, py), (px + 1.6, py), "DIM"))
                prims.append(_line((px, py - 1.6), (px, py + 1.6), "DIM"))
        # 引线向右上方 45° 引出后水平
        sx, sy = cx + 9.0, max(box[1] + 3.0, cy - 11.0)
        if sx > box[2] - 2.0:
            sx, sy = cx - 9.0, max(box[1] + 3.0, cy - 11.0)
        ex = min(box[2] - 1.0, sx + max(22.0, 2.6 * len(co["text"])))
        if sx < cx:
            ex0 = sx
            shelf_a, shelf_b = max(box[0] + 1.0, sx - max(22.0, 2.6 * len(co["text"]))), sx
            prims.append(_line((cx, cy), (sx, sy), "DIM"))
            prims.append(_line((shelf_a, sy), (shelf_b, sy), "DIM"))
            prims.append(_txt(co["text"], (shelf_a + shelf_b) / 2.0, sy - 1.0, 2.7, "DIM", "middle"))
        else:
            prims.append(_line((cx, cy), (sx, sy), "DIM"))
            prims.append(_line((sx, sy), (ex, sy), "DIM"))
            prims.append(_txt(co["text"], (sx + ex) / 2.0, sy - 1.0, 2.7, "DIM", "middle"))


def _draw_view(prims, view, P, box, scale, label=True, with_dims=False, clip=True, chains=False, projection="first"):
    for kind, layer in (("hidden", "HIDDEN"), ("visible", "VISIBLE")):
        for a, b in view.get(kind) or []:
            pa, pb = P(*a), P(*b)
            if clip:
                r = _clip_seg(pa, pb, box)
                if r is None:
                    continue
            prims.append(_line(pa, pb, layer))
    if label:
        vnames = resolve_view_names(projection)
        prims.append(_txt(vnames.get(view["name"], view["name"]), (box[0] + box[2]) / 2.0, box[3] + 5.5, 3.4, "TEXT", "middle"))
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
    if chains:
        _draw_chain_dims(prims, view, P, scale)


def compose_sheets(dw: dict) -> list[dict]:
    """把数据模型合成为若干图纸页（每页为图元列表，页面坐标 mm，Y 向下）。"""
    sheets: list[dict] = []
    title = dw["title"]
    views = dw["views"]
    order = [v for v in dw["view_order"] if v in ("front", "top", "right", "iso")]
    bbox = dw["bbox"]

    # ── 第 1 页：零件图（四视图 + 总尺寸 + 标题栏 + 技术要求 + GD&T）──
    sp = dw.get("spec") or {}
    first = _is_first_angle(sp.get("projection"))
    prims: list[dict] = [_rect((10, 10), (PAGE_W - 10, PAGE_H - 10), "BORDER")]
    if first:
        # 第一角：俯视图在主视图下方，左视图在主视图右侧
        boxes = {"front": (24, 22, 136, 128), "top": (24, 146, 136, 236), "right": (146, 22, 252, 128), "iso": (146, 146, 252, 236)}
    else:
        # 第三角：俯视图在主视图上方，右视图在主视图右侧
        boxes = {"top": (24, 22, 136, 128), "front": (24, 146, 136, 236), "right": (146, 146, 252, 236), "iso": (146, 22, 252, 128)}
    # 全局比例：带尺寸标注的视图需在其左侧/下方预留尺寸与视图名称的位置
    s_cap = 99.0
    for vn in order:
        b = views[vn]["bounds"]
        bx = boxes[vn]
        ew, eh = max(1e-6, b[2] - b[0]), max(1e-6, b[3] - b[1])
        ann = vn in ("front", "top", "right")
        aw = max(20.0, (bx[2] - bx[0]) - (22.0 if ann else 0.0))
        ah = max(20.0, (bx[3] - bx[1]) - (20.0 if ann else 0.0))
        s_cap = min(s_cap, aw * 0.94 / ew, ah * 0.94 / eh)
    sc = _fit_scale(min(s_cap, 6.0))
    title["scale"] = sc
    for vn in order:
        v = views[vn]
        b = v["bounds"]
        cu, cv = (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0
        bx = boxes[vn]
        ann = vn in ("front", "top", "right")
        cx = (bx[0] + bx[2]) / 2.0 + (9.0 if ann else 0.0)
        cy = (bx[1] + bx[3]) / 2.0 - (5.0 if ann else 0.0)

        def P(u, v_, cu=cu, cv=cv, cx=cx, cy=cy, sc=sc):
            return (cx + (u - cu) * sc, cy - (v_ - cv) * sc)

        _draw_view(prims, v, P, bx, sc, label=True, with_dims=ann, chains=True, projection=sp.get("projection"))
        if vn == "top" and dw.get("hole_callouts"):
            _draw_hole_callouts(prims, P, bx, dw["hole_callouts"])
    # 右列：技术要求 + GD&T + 属性摘要
    rx0, rx1 = 258.0, PAGE_W - 14.0
    y = 26.0
    prims.append(_txt("技术要求", rx0, y, 4.0, "TEXT", "start", True))
    y += 6.0
    note_list = list(title["notes"])
    for i, note in enumerate(note_list[:16]):
        prims.append(_txt("%d. %s" % (i + 1, str(note)[:48]), rx0, y, 3.0, "TEXT"))
        y += 5.0
    if len(note_list) > 16:
        prims.append(_txt("…… 其余 %d 条略" % (len(note_list) - 16), rx0, y, 3.0, "TEXT"))
        y += 5.0
    y += 3.0
    prims.append(_txt("几何公差（GD&T）", rx0, y, 4.0, "TEXT", "start", True))
    y += 3.0
    gcols = [("特征", 42.0), ("公差类型", 26.0), ("公差值", 22.0), ("基准", max(24.0, rx1 - rx0 - 90.0))]
    gy0 = y
    ry = y + 6.0
    prims.append(_line((rx0, ry), (rx1, ry), "TABLE"))
    x = rx0
    for hname, w in gcols:
        prims.append(_txt(hname, x + w / 2.0, gy0 + 4.2, 2.7, "TEXT", "middle"))
        x += w
    for g in dw["gdt"][:9]:
        prims.append(_line((rx0, ry), (rx1, ry), "TABLE"))
        vals = [str(g.get("feature", ""))[:16], str(g.get("symbol", "")), str(g.get("tol", "")), str(g.get("datum", ""))]
        x = rx0
        for (hname, w), val in zip(gcols, vals):
            if hname == "特征":
                prims.append(_txt(val, x + 1.5, ry + 4.2, 2.7, "TEXT"))
            else:
                prims.append(_txt(val, x + w / 2.0, ry + 4.2, 2.7, "TEXT", "middle"))
            x += w
        ry += 6.0
    prims.append(_rect((rx0, gy0), (rx1, ry), "TABLE"))
    gx = rx0
    for _hname, w in gcols[:-1]:
        gx += w
        prims.append(_line((gx, gy0), (gx, ry), "TABLE"))
    y = ry + 9.0
    prims.append(_txt("基本参数", rx0, y, 4.0, "TEXT", "start", True))
    y += 5.5
    info = [("外形尺寸", "%.1f × %.1f × %.1f mm" % tuple(bbox)), ("体积", "%.2f cm³" % title["volume_cm3"]),
            ("估算质量", "%.1f g" % title["weight_g"]), ("特征边 / 三角面", "%d / %d" % (dw["edge_count"], dw["triangles"])),
            ("孔特征数", "%d 组 %d 个" % (len(dw["holes"]), sum(h["count"] for h in dw["holes"]))),
            ("自动尺寸", "%d 视图链式标注" % len(dw.get("auto_dims") or {}))]
    for k, v in info:
        prims.append(_txt("%s：%s" % (k, v), rx0, y, 3.0, "TEXT"))
        y += 5.0
    # 标题栏（第 1 页）
    pages_total = 2 + (1 if dw["bom"] else 0)
    tx0, tx1, ty0, ty1 = 240.0, PAGE_W - 10.0, PAGE_H - 46.0, PAGE_H - 10.0
    prims.append(_rect((tx0, ty0), (tx1, ty1), "TITLE"))
    prims.append(_line((tx0, ty0 + 12), (tx1, ty0 + 12), "TITLE"))
    prims.append(_txt(title["title"][:22], (tx0 + tx1) / 2.0, ty0 + 8.2, 5.2, "TEXT", "middle", True))
    rows = [("图号", title["doc_no"], "比例", _scale_txt(sc)),
            ("材料", title["material"], "投影", title["projection"]),
            ("设计", title["designer"], "日期", title["date"]),
            ("质量", "%.1f g" % title["weight_g"], "第 1 页", "共 %d 页 · %s" % (pages_total, title["company"]))]
    cx1, cx2, cx3 = tx0 + 18.0, tx0 + 90.0, tx0 + 110.0
    rh = (ty1 - ty0 - 12.0) / 4.0
    for i, (a, b, c, d) in enumerate(rows):
        yy = ty0 + 12.0 + i * rh
        if i > 0:
            prims.append(_line((tx0, yy), (tx1, yy), "TITLE"))
        prims.append(_txt(a, tx0 + 2.0, yy + rh * 0.68, 2.6, "TEXT"))
        prims.append(_txt(b, cx1 + 2.0, yy + rh * 0.68, 2.6, "TEXT"))
        prims.append(_txt(c, cx2 + 2.0, yy + rh * 0.68, 2.6, "TEXT"))
        prims.append(_txt(d, cx3 + 2.0, yy + rh * 0.68, 2.6, "TEXT"))
    for xv in (cx1, cx2, cx3):
        prims.append(_line((xv, ty0 + 12), (xv, ty1), "TITLE"))
    sheets.append({"index": 1, "title": "零件图（四视图）", "prims": prims})

    # ── 第 2 页：剖视图 + 局部放大 + 孔表 ──
    show_holes = bool(sp.get("holes_table", True))
    p2_title = "剖视图与孔表" if show_holes else "剖视图与局部放大"
    p2: list[dict] = [_rect((10, 10), (PAGE_W - 10, PAGE_H - 10), "BORDER")]
    p2.append(_txt("第 2 页  %s" % p2_title, 16, 20, 4.6, "TEXT", "start", True))
    # 剖视
    sec = dw.get("section")
    sbox = (26.0, 34.0, 240.0, 180.0)
    if sec:
        b = sec["bounds"]
        ew, eh = max(1e-6, b[2] - b[0]), max(1e-6, b[3] - b[1])
        s2 = _fit_scale(min((sbox[2] - sbox[0]) * 0.8 / ew, (sbox[3] - sbox[1]) * 0.8 / eh, 8.0))
        cu, cv = (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0
        cx, cy = (sbox[0] + sbox[2]) / 2.0, (sbox[1] + sbox[3]) / 2.0

        def PS(u, v_, cu=cu, cv=cv, cx=cx, cy=cy, s2=s2):
            return (cx + (u - cu) * s2, cy - (v_ - cv) * s2)

        pl = sec.get("plane_label") or PLANE_LABELS.get(sec["axis"], "")
        if sec.get("axis") == "n":
            nrm = sec.get("normal") or [0, 0, 1]
            cap = "A—A 剖视图（法向 (%.2f, %.2f, %.2f)，偏移 %.2f mm）  比例 %s" % (nrm[0], nrm[1], nrm[2], sec["pos"], _scale_txt(s2))
        else:
            cap = "A—A 剖视图（%s，%s = %.1f mm）  比例 %s" % (pl, sec.get("plane", "X"), sec["pos"], _scale_txt(s2))
        p2.append(_txt(cap, sbox[0], sbox[1] - 4, 3.4, "SECTION"))
        for a, b2 in sec["segments"]:
            p2.append(_line(PS(*a), PS(*b2), "SECTION"))
        loops = sec.get("loops") or []
        hh = _hatch_loops(loops, 2.4 / max(s2, 1e-6)) if loops else (sec.get("hatch") or [])
        for run in hh:
            pts = [PS(u, v_) for u, v_ in run]
            p2.append(_poly(pts, "HATCH"))
        p2.append(_txt("剖面线：45° 细实线 · 剖面面积 %.1f mm²" % float(sec.get("area") or 0), sbox[0], sbox[3] + 6, 2.8, "TEXT"))
        # 剖面尺寸
        pa, pb = PS(b[0], b[1]), PS(b[2], b[1])
        dy = 9.0
        p2.append(_line((pa[0], pa[1] + 11), (pa[0], pa[1] + dy + 11), "DIM"))
        p2.append(_line((pb[0], pb[1] + 11), (pb[0], pb[1] + dy + 11), "DIM"))
        p2.append(_line((pa[0] - 1, pa[1] + dy + 11), (pb[0] + 1, pb[1] + dy + 11), "DIM"))
        p2.append(_txt("%.1f" % (b[2] - b[0]), (pa[0] + pb[0]) / 2.0, pa[1] + dy + 10.0, 3.0, "DIM", "middle"))
    else:
        p2.append(_txt("当前模型未生成剖视图：%s" % (dw.get("section_error") or "剖切平面为空或已关闭"), sbox[0], sbox[1] + 10, 3.2, "TEXT"))
    # 局部放大：按标准比例取 k，并以图形圆精确裁剪（避免线段越出圆外/页面）
    det = dw.get("detail")
    dbox = (256.0, 34.0, 404.0, 150.0)
    if det and "top" in views:
        top = views["top"]
        cu, cv = det["center"]
        r = max(float(det["radius"] or 1e-6), 1e-6)
        cx, cy = (dbox[0] + dbox[2]) / 2.0, (dbox[1] + dbox[3]) / 2.0 + 1.0
        rmax = min((dbox[2] - dbox[0]) / 2.0 - 12.0, (dbox[3] - dbox[1]) / 2.0 - 12.0)
        k = _fit_scale(min(rmax / r, STD_SCALES[-1]))
        ring = min(rmax, r * k)
        det["scale"] = k
        p2.append(_txt("局部放大 %s（%s）" % (det["label"], _scale_txt(k)), dbox[0], dbox[1] - 4, 3.4, "SECTION"))
        p2.append(_circle((cx, cy), ring, "BORDER"))
        for kind, layer in (("hidden", "HIDDEN"), ("visible", "VISIBLE")):
            for a, b3 in top.get(kind) or []:
                pa = (cx + (a[0] - cu) * k, cy - (a[1] - cv) * k)
                pb = (cx + (b3[0] - cu) * k, cy - (b3[1] - cv) * k)
                seg = _clip_seg_circle(pa, pb, (cx, cy), ring)
                if seg is None:
                    continue
                p2.append(_line(seg[0], seg[1], layer))
        p2.append(_txt("放大区域：俯视图 (%.1f, %.1f) 半径 %.1f mm" % (cu, cv, r), dbox[0], dbox[3] + 8, 2.8, "TEXT"))
        if det.get("hole_d"):
            p2.append(_txt("Ø%.2f %s孔" % (det["hole_d"], "通" if det.get("through") else "盲"), cx, cy - ring - 3, 3.0, "DIM", "middle"))
    else:
        p2.append(_txt("无局部放大特征（模型中未检测到圆柱孔）", dbox[0], dbox[1] + 10, 3.2, "TEXT"))
    # 孔表
    rows = dw.get("holes") or []
    if show_holes:
        ty = 208.0
        p2.append(_txt("孔表（共 %d 种规格）" % len(rows) if len(rows) > 10 else "孔表", 26, ty - 3, 4.2, "TEXT", "start", True))
        cols = [("序号", 14), ("规格", 34), ("数量", 16), ("轴向", 16), ("通/盲", 18), ("位置 (X, Y, Z)", 112)]
        widths = [c[1] for c in cols]
        tw = sum(widths)
        p2.append(_rect((26, ty), (26 + tw, ty + 7), "TABLE"))
        xx = 26.0
        for (name, w), _c in zip(cols, cols):
            p2.append(_txt(name, xx + w / 2.0, ty + 4.8, 2.8, "TEXT", "middle"))
            xx += w
        yy = ty + 7.0
        rh = 6.0
        if not rows:
            p2.append(_txt("（未检测到贯通/盲孔圆柱特征）", 28, yy + 4.5, 2.8, "TEXT"))
            yy += rh
        for r in rows[:10]:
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
        if len(rows) > 10:
            p2.append(_txt("…… 其余 %d 种规格略（见俯视图孔标注）" % (len(rows) - 10), 26, yy + 4.4, 2.7, "TEXT"))
    # 第 2 页标题栏（简）：24mm 高，两行文字间距 8.5mm 避免重叠
    p2.append(_rect((240, PAGE_H - 34), (PAGE_W - 10, PAGE_H - 10), "TITLE"))
    p2.append(_txt("%s  ·  %s" % (str(title["title"])[:22], title["doc_no"]), 246, PAGE_H - 22.0, 3.4, "TEXT", "start", True))
    p2.append(_txt("第 2 页  共 %d 页   %s" % (pages_total, title["company"]), 246, PAGE_H - 14.5, 2.6, "TEXT"))
    sheets.append({"index": 2, "title": p2_title, "prims": p2})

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
        p3.append(_txt("合计：%d 项，总重约 %.1f g%s" % (len(bom), tot, ("（表中仅列出前 18 项，其余 %d 项略）" % (len(bom) - 18)) if len(bom) > 18 else ""),
                       x0 + 2, yy + 8, 3.2, "TEXT"))
        p3.append(_txt("说明：装配明细由装配体各部件汇总，材料/单重来自项目估算（默认密度）", x0 + 2, yy + 15, 2.8, "TEXT"))
        sheets.append({"index": 3, "title": title["bom_title"], "prims": p3})
    return sheets


# ═══════════════════════ 单页剖面图（3D → 2D 剖面） ═══════════════════════

def _scale_txt(sc: float) -> str:
    sc = float(sc or 1.0)
    if sc < 1:
        return "1:%g" % round(1.0 / sc, 2)
    return "%g:1" % round(sc, 2)


def build_section_only(tris: np.ndarray, meta: dict | None = None, axis: str = "x", frac: float | None = None,
                       pos: float | None = None, normal=None, title: str = "", doc_no: str = "",
                       material: str = "") -> dict:
    """单页剖面图数据：精确剖切 + 标题/图号/面积/可调范围。剖切失败抛出 ValueError。"""
    meta = meta or {}
    if len(tris) == 0:
        raise ValueError("当前版本没有可剖切的网格模型")
    ax = "x" if normal is not None else str(axis or "x").lower()
    if normal is None and ax not in ("x", "y", "z"):
        raise ValueError("剖切方向须为 X / Y / Z")
    sc = section_cut(tris, ax, frac=(0.5 if frac is None else float(frac)), pos=pos, normal=normal)
    if not sc.get("ok"):
        raise ValueError(str(sc.get("reason") or "剖切平面未与模型相交"))
    sc["label"] = "A—A"
    allp = tris.reshape(-1, 3)
    bmin, bmax = allp.min(axis=0), allp.max(axis=0)
    bbox = [round(float((bmax - bmin)[i]), 3) for i in range(3)]
    t = title or str(meta.get("name") or "零件")
    return {"ok": True, "section": sc, "bbox": bbox,
            "bmin": [round(float(x), 3) for x in bmin], "bmax": [round(float(x), 3) for x in bmax],
            "title": {"title": t, "doc_no": doc_no or ("OWL-SEC-%s" % date.today().strftime("%Y%m%d")),
                      "material": material or str(meta.get("material") or "—"), "date": date.today().isoformat(),
                      "company": "Owl-cad"},
            "range": sc.get("range") or [0.0, 0.0]}


def compose_section_sheet(dw: dict) -> dict:
    """把单剖面数据合成一页 A3 横向图纸（图元坐标 mm，Y 向下）。"""
    sec = dw["section"]
    title = dw["title"]
    prims: list[dict] = [_rect((10, 10), (PAGE_W - 10, PAGE_H - 10), "BORDER")]
    sbox = (30.0, 42.0, PAGE_W - 30.0, 236.0)
    b = sec["bounds"]
    ew, eh = max(1e-6, b[2] - b[0]), max(1e-6, b[3] - b[1])
    sc = _round_scale(min((sbox[2] - sbox[0]) * 0.72 / ew, (sbox[3] - sbox[1]) * 0.68 / eh, 10.0))
    cu, cv = (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0
    cx, cy = (sbox[0] + sbox[2]) / 2.0, (sbox[1] + sbox[3]) / 2.0 - 3.0

    def P(u, v_, cu=cu, cv=cv, cx=cx, cy=cy, sc=sc):
        return (cx + (u - cu) * sc, cy - (v_ - cv) * sc)

    pl = sec.get("plane_label") or PLANE_LABELS.get(sec["axis"], "剖面")
    if sec.get("axis") == "n":
        nrm = sec.get("normal") or [0, 0, 1]
        where = "法向 (%.2f, %.2f, %.2f)，偏移 %.2f mm" % (nrm[0], nrm[1], nrm[2], sec["pos"])
    else:
        where = "%s，%s = %.2f mm" % (pl, sec.get("plane", "X"), sec["pos"])
    cap = "A—A 剖视图（%s）  比例 %s" % (where, _scale_txt(sc))
    prims.append(_txt(cap, sbox[0], sbox[1] - 10, 4.2, "SECTION", "start", True))
    for a, b2 in sec.get("segments") or []:
        prims.append(_line(P(*a), P(*b2), "SECTION"))
    loops = sec.get("loops") or []
    hh = _hatch_loops(loops, 2.4 / max(sc, 1e-6)) if loops else (sec.get("hatch") or [])
    for run in hh:
        prims.append(_poly([P(u, v_) for u, v_ in run], "HATCH"))
    # 尺寸：下方水平（u 向）与左侧垂直（v 向）
    x0, y0 = P(b[0], b[1])
    x1, y1 = P(b[2], b[3])
    dy = 10.0
    yb = max(y0, y1) + 10.0
    prims.append(_line((x0, yb - 6), (x0, yb + dy), "DIM"))
    prims.append(_line((x1, yb - 6), (x1, yb + dy), "DIM"))
    prims.append(_line((x0 - 1, yb + dy), (x1 + 1, yb + dy), "DIM"))
    prims.append(_txt("%.1f" % (b[2] - b[0]), (x0 + x1) / 2.0, yb + dy - 1.4, 3.2, "DIM", "middle"))
    xl = min(x0, x1) - 10.0
    yt, ybot = min(y0, y1), max(y0, y1)
    prims.append(_line((xl - 6, yt), (xl + 6, yt), "DIM"))
    prims.append(_line((xl - 6, ybot), (xl + 6, ybot), "DIM"))
    prims.append(_line((xl - 6, yt - 1), (xl - 6, ybot + 1), "DIM"))
    prims.append({"t": "text", "s": "%.1f" % (b[3] - b[1]), "x": xl - 1.8, "y": (yt + ybot) / 2.0, "h": 3.2, "layer": "DIM",
                  "anchor": "middle", "bold": False, "rot": -90})
    # 说明
    notes = [
        "剖切平面：%s" % where,
        "剖面面积：%.2f mm²（轮廓 %d 段，闭合环 %d 个）" % (float(sec.get("area") or 0), len(sec.get("segments") or []), len(loops)),
        "剖面线：45° 细实线；模型外形尺寸：%.2f × %.2f × %.2f mm" % tuple((dw.get("bbox") or [0, 0, 0])[:3]),
    ]
    ny = PAGE_H - 50.0
    for i, s in enumerate(notes):
        prims.append(_txt("%d. %s" % (i + 1, s), 30.0, ny + i * 5.2, 3.0, "TEXT"))
    # 标题栏
    tx0, tx1, ty0, ty1 = 236.0, PAGE_W - 10.0, PAGE_H - 42.0, PAGE_H - 10.0
    prims.append(_rect((tx0, ty0), (tx1, ty1), "TITLE"))
    prims.append(_line((tx0, ty0 + 12), (tx1, ty0 + 12), "TITLE"))
    prims.append(_txt(str(title.get("title") or "零件")[:22], (tx0 + tx1) / 2.0, ty0 + 8.2, 5.0, "TEXT", "middle", True))
    prims.append(_line((tx0, ty0 + 19.5), (tx1, ty0 + 19.5), "TITLE"))
    prims.append(_line((tx0, ty0 + 26.0), (tx1, ty0 + 26.0), "TITLE"))
    prims.append(_txt("图号 %s" % title.get("doc_no", ""), tx0 + 2.0, ty0 + 17.2, 2.8, "TEXT"))
    prims.append(_txt("比例 %s" % _scale_txt(sc), tx0 + 98.0, ty0 + 17.2, 2.8, "TEXT"))
    prims.append(_txt("材料 %s" % title.get("material", "—"), tx0 + 2.0, ty0 + 23.8, 2.8, "TEXT"))
    prims.append(_txt("日期 %s" % title.get("date", ""), tx0 + 98.0, ty0 + 23.8, 2.8, "TEXT"))
    prims.append(_txt("Owl-cad  ·  第 1 页 共 1 页", tx0 + 2.0, ty0 + 29.8, 2.6, "TEXT"))
    return {"index": 1, "title": "A—A 剖视图", "prims": prims}


def section_svg(dw: dict) -> str:
    return drawing_svg({}, [compose_section_sheet(dw)])


def section_dxf(dw: dict) -> str:
    return drawing_dxf({}, [compose_section_sheet(dw)])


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
                tr = ' transform="rotate(%.0f %.2f %.2f)"' % (p["rot"], p["x"] * px, p["y"] * px) if p.get("rot") else ""
                fill = col if layer != "TEXT" else "#0f172a"
                out.append('<text x="%.2f" y="%.2f" font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" font-size="%.1f" fill="%s" text-anchor="%s"%s%s>%s</text>'
                           % (p["x"] * px, p["y"] * px, size, fill, anchor, wt, tr, s))
        out.append("</g>")
    out.append("</svg>")
    return "\n".join(out)


# ═══════════════════════ DXF 输出 ═══════════════════════

def drawing_dxf(dw: dict, sheets: list[dict] | None = None) -> str:
    import ezdxf
    from ezdxf.enums import TextEntityAlignment

    sheets = sheets if sheets is not None else compose_sheets(dw)
    # setup=True 写入标准线型表（含 DASHED）——缺少线型定义的 DXF 会被 AutoCAD 等判为无效图纸
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4      # 毫米
    doc.header["$MEASUREMENT"] = 1   # 公制
    doc.header["$LTSCALE"] = 2.5     # 页面单位 mm 下的虚线间距
    doc.header["$LWDISPLAY"] = 1
    doc.header["$TEXTSTYLE"] = "CJK"
    styles = doc.styles
    if "CJK" not in styles:
        # SimSun 覆盖 Ø / ² / ³ 等符号（SimHei 缺少这些字形，CAD 中会显示为方框）；PDF 渲染时若本机无此字体会自动回退
        try:
            styles.add("CJK", font="simsun.ttc")
        except Exception:  # noqa: BLE001
            styles.add("CJK")
    layers = {"VISIBLE": (7, "Continuous", 50), "HIDDEN": (8, "DASHED", 25), "DIM": (5, "Continuous", 18),
              "SECTION": (7, "Continuous", 50), "HATCH": (9, "Continuous", 13), "BORDER": (7, "Continuous", 50),
              "TITLE": (7, "Continuous", 25), "TABLE": (4, "Continuous", 18), "TEXT": (7, "Continuous", 18)}
    for name, (color, lt, lw) in layers.items():
        if name in doc.layers:
            continue
        if lt not in doc.linetypes:
            lt = "Continuous"
        try:
            doc.layers.add(name, color=color, linetype=lt, lineweight=lw)
        except Exception:  # noqa: BLE001
            doc.layers.add(name, color=color)
    msp = doc.modelspace()
    xmin = ymin = float("inf")
    xmax = ymax = float("-inf")

    def track(pt):
        nonlocal xmin, ymin, xmax, ymax
        x, y = float(pt[0]), float(pt[1])
        xmin, xmax = min(xmin, x), max(xmax, x)
        ymin, ymax = min(ymin, y), max(ymax, y)

    align_map = {"middle": TextEntityAlignment.CENTER, "end": TextEntityAlignment.RIGHT}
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
                a, b = T(p["a"]), T(p["b"])
                msp.add_line(a, b, dxfattribs=att)
                track(a)
                track(b)
            elif t == "rect":
                a, b = p["a"], p["b"]
                pts = [T((a[0], a[1])), T((b[0], a[1])), T((b[0], b[1])), T((a[0], b[1]))]
                msp.add_lwpolyline(pts, close=True, dxfattribs=att)
                for q in pts:
                    track(q)
            elif t == "circle":
                c = T(p["c"])
                r = float(p["r"])
                msp.add_circle(c, r, dxfattribs=att)
                track((c[0] - r, c[1] - r))
                track((c[0] + r, c[1] + r))
            elif t == "poly":
                pts = [T(q) for q in p["pts"]]
                msp.add_lwpolyline(pts, close=bool(p.get("close")), dxfattribs=att)
                for q in pts:
                    track(q)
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
                # 必须使用 TextEntityAlignment 枚举：CENTER = 水平居中 + 基线对齐（与 SVG text-anchor:middle 一致）
                te.set_placement((tx, ty), align=align_map.get(anchor, TextEntityAlignment.LEFT))
                track((tx - h, ty - h))
                track((tx + h, ty + h))
        gx += PAGE_W + 40.0
    if xmax > xmin:
        # 写导出范围必须落在 MODEL_SPACE 布局上：ezdxf 导出时会用 msp.dxf.extmin/extmax 覆盖 header，
        # 否则 $EXTMIN/$EXTMAX 仍是 ±1e20，部分 CAD 打开后缩放到“全图”会一片空白。
        msp.dxf.extmin = (xmin - 5.0, ymin - 5.0, 0.0)
        msp.dxf.extmax = (xmax + 5.0, ymax + 5.0, 0.0)
        msp.dxf.limmin = (xmin, ymin)
        msp.dxf.limmax = (xmax, ymax)
        doc.header["$EXTMIN"] = msp.dxf.extmin
        doc.header["$EXTMAX"] = msp.dxf.extmax
        doc.header["$LIMMIN"] = msp.dxf.limmin
        doc.header["$LIMMAX"] = msp.dxf.limmax
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue()
