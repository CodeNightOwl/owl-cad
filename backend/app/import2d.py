# -*- coding: utf-8 -*-
"""2D 轮廓 / 图片导入：
- SVG（path / rect / circle / ellipse / polygon / polyline / line + transform）→ 闭合轮廓
- DXF（复用 nest_cam.read_dxf_polylines）→ 闭合轮廓
- 轮廓 → build123d 拉伸脚本（自动识别外轮廓与孔）
- 图片 → 浮雕 / 铭牌高度场 → 水密 STL 网格
"""
from __future__ import annotations

import io
import math
import re
import xml.etree.ElementTree as ET

import numpy as np

_NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_CMD_RE = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]")
_LEN_RE = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([a-zA-Z%]*)\s*$")
_UNITS = {"mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72.0, "pc": 25.4 / 6.0, "px": 25.4 / 96.0, "m": 1000.0, "": 1.0}


# ────────────────────────── 矩阵 / 变换 ──────────────────────────

def _mat_mul(m1, m2):
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (a1 * a2 + c1 * b2, b1 * a2 + d1 * b2, a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
            a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1)


def _mat_apply(m, pts):
    a, b, c, d, e, f = m
    return [(a * x + c * y + e, b * x + d * y + f) for x, y in pts]


def _parse_transform(s: str):
    m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if not s:
        return m
    for name, args in re.findall(r"([a-zA-Z]+)\s*\(([^)]*)\)", s):
        v = [float(x) for x in _NUM_RE.findall(args)]
        nm = name.lower()
        t = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
        if nm == "translate" and v:
            t = (1.0, 0.0, 0.0, 1.0, v[0], v[1] if len(v) > 1 else 0.0)
        elif nm == "scale" and v:
            sx = v[0]
            sy = v[1] if len(v) > 1 else sx
            t = (sx, 0.0, 0.0, sy, 0.0, 0.0)
        elif nm == "rotate" and v:
            ang = math.radians(v[0])
            cs, sn = math.cos(ang), math.sin(ang)
            r = (cs, sn, -sn, cs, 0.0, 0.0)
            if len(v) >= 3:
                t = _mat_mul(_mat_mul((1, 0, 0, 1, v[1], v[2]), r), (1, 0, 0, 1, -v[1], -v[2]))
            else:
                t = r
        elif nm == "matrix" and len(v) >= 6:
            t = tuple(v[:6])
        elif nm == "skewx" and v:
            t = (1.0, 0.0, math.tan(math.radians(v[0])), 1.0, 0.0, 0.0)
        elif nm == "skewy" and v:
            t = (1.0, math.tan(math.radians(v[0])), 0.0, 1.0, 0.0, 0.0)
        m = _mat_mul(m, t)
    return m


# ────────────────────────── SVG 路径 ──────────────────────────

def _arc_to_pts(x1, y1, rx, ry, phi_deg, large, sweep, x2, y2, n=None):
    """SVG 端点式圆弧 → 采样点（不含起点）。"""
    if rx == 0 or ry == 0:
        return [(x2, y2)]
    rx, ry = abs(rx), abs(ry)
    phi = math.radians(phi_deg % 360.0)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p = cp * dx + sp * dy
    y1p = -sp * dx + cp * dy
    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1.0:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = math.sqrt(max(0.0, num / den)) if den > 1e-12 else 0.0
    if bool(large) == bool(sweep):
        coef = -coef
    cxp = coef * rx * y1p / ry
    cyp = -coef * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2.0
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2.0

    def ang(ux, uy, vx, vy):
        d = math.hypot(ux, uy) * math.hypot(vx, vy)
        if d < 1e-12:
            return 0.0
        c = max(-1.0, min(1.0, (ux * vx + uy * vy) / d))
        a = math.acos(c)
        return -a if ux * vy - uy * vx < 0 else a

    th1 = ang(1.0, 0.0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dth = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not sweep and dth > 0:
        dth -= 2 * math.pi
    elif sweep and dth < 0:
        dth += 2 * math.pi
    if n is None:
        n = max(4, int(abs(dth) / (math.pi / 24.0)) + 1)
    out = []
    for i in range(1, n + 1):
        th = th1 + dth * i / n
        ex, ey = rx * math.cos(th), ry * math.sin(th)
        out.append((cp * ex - sp * ey + cx, sp * ex + cp * ey + cy))
    out[-1] = (x2, y2)
    return out


def _parse_path(d: str) -> list[tuple[list[tuple[float, float]], bool]]:
    """解析 path d → [(points, closed)]。"""
    subpaths: list[tuple[list[tuple[float, float]], bool]] = []
    cur: list[tuple[float, float]] = []
    x = y = 0.0
    sx = sy = 0.0
    last_cmd = ""
    last_ctrl = None
    tokens = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", d or "")
    i = 0
    cmd = ""

    def flush(closed):
        nonlocal cur
        if len(cur) >= 2:
            if closed and (abs(cur[0][0] - cur[-1][0]) > 1e-9 or abs(cur[0][1] - cur[-1][1]) > 1e-9):
                cur.append(cur[0])
            subpaths.append((cur, closed))
        cur = []

    def num():
        nonlocal i
        v = float(tokens[i])
        i += 1
        return v

    while i < len(tokens):
        t = tokens[i]
        if t.isalpha():
            cmd = t
            i += 1
            if cmd in "Zz":
                if cur:
                    x, y = sx, sy
                    flush(True)
                last_ctrl = None
                last_cmd = cmd
                continue
        elif not cmd:
            break
        rel = cmd.islower()
        c = cmd.upper()
        try:
            if c == "M":
                nx, ny = num(), num()
                if rel:
                    nx += x
                    ny += y
                flush(False)
                cur = [(nx, ny)]
                x, y = nx, ny
                sx, sy = x, y
                cmd = "l" if rel else "L"      # 后续隐式坐标对视为 lineto
                last_ctrl = None
            elif c == "L":
                nx, ny = num(), num()
                if rel:
                    nx += x
                    ny += y
                x, y = nx, ny
                cur.append((x, y))
                last_ctrl = None
            elif c == "H":
                nx = num()
                x = x + nx if rel else nx
                cur.append((x, y))
                last_ctrl = None
            elif c == "V":
                ny = num()
                y = y + ny if rel else ny
                cur.append((x, y))
                last_ctrl = None
            elif c in ("C", "S"):
                if c == "C":
                    x1, y1, x2, y2, nx, ny = num(), num(), num(), num(), num(), num()
                    if rel:
                        x1 += x
                        y1 += y
                        x2 += x
                        y2 += y
                        nx += x
                        ny += y
                else:
                    x2, y2, nx, ny = num(), num(), num(), num()
                    if rel:
                        x2 += x
                        y2 += y
                        nx += x
                        ny += y
                    if last_cmd in "CcSs" and last_ctrl:
                        x1, y1 = 2 * x - last_ctrl[0], 2 * y - last_ctrl[1]
                    else:
                        x1, y1 = x, y
                for k in range(1, 13):
                    tt = k / 12.0
                    mt = 1 - tt
                    px = mt ** 3 * x + 3 * mt * mt * tt * x1 + 3 * mt * tt * tt * x2 + tt ** 3 * nx
                    py = mt ** 3 * y + 3 * mt * mt * tt * y1 + 3 * mt * tt * tt * y2 + tt ** 3 * ny
                    cur.append((px, py))
                last_ctrl = (x2, y2)
                x, y = nx, ny
            elif c in ("Q", "T"):
                if c == "Q":
                    x1, y1, nx, ny = num(), num(), num(), num()
                    if rel:
                        x1 += x
                        y1 += y
                        nx += x
                        ny += y
                else:
                    nx, ny = num(), num()
                    if rel:
                        nx += x
                        ny += y
                    if last_cmd in "QqTt" and last_ctrl:
                        x1, y1 = 2 * x - last_ctrl[0], 2 * y - last_ctrl[1]
                    else:
                        x1, y1 = x, y
                for k in range(1, 9):
                    tt = k / 8.0
                    mt = 1 - tt
                    px = mt * mt * x + 2 * mt * tt * x1 + tt * tt * nx
                    py = mt * mt * y + 2 * mt * tt * y1 + tt * tt * ny
                    cur.append((px, py))
                last_ctrl = (x1, y1)
                x, y = nx, ny
            elif c == "A":
                rx, ry, phi, large, sweep, nx, ny = num(), num(), num(), num(), num(), num(), num()
                if rel:
                    nx += x
                    ny += y
                pts = _arc_to_pts(x, y, rx, ry, phi, int(large), int(sweep), nx, ny)
                cur.extend(pts)
                x, y = nx, ny
                last_ctrl = None
            else:
                i += 1
        except (IndexError, ValueError):
            break
        last_cmd = cmd
    flush(False)
    return subpaths


def _ellipse_pts(cx, cy, rx, ry, n=48):
    return [(cx + rx * math.cos(2 * math.pi * k / n), cy + ry * math.sin(2 * math.pi * k / n)) for k in range(n)]


def _tag(el) -> str:
    return el.tag.split("}")[-1] if isinstance(el.tag, str) else ""


def _len_mm(s: str | None, unit: str = "auto") -> float | None:
    if not s:
        return None
    m = _LEN_RE.match(s)
    if not m:
        return None
    v, u = float(m.group(1)), m.group(2).lower()
    if u == "" and unit in ("mm", "px", "in"):
        return v * _UNITS[unit]
    if u == "%":
        return None
    return v * _UNITS.get(u, 1.0)


def parse_svg(text: str, unit: str = "auto") -> dict:
    """解析 SVG 文本 → {"loops": [Nx2 ndarray], "opens": [...], "size":[w,h], "warnings": []}。
    坐标单位为 mm，Y 轴翻转为向上，原点归一化到 (0,0)。"""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise ValueError("SVG 解析失败：%s" % e)
    vb = root.attrib.get("viewBox") or root.attrib.get("viewbox")
    vb_vals = [float(x) for x in _NUM_RE.findall(vb)] if vb else None
    w_attr, h_attr = root.attrib.get("width"), root.attrib.get("height")
    wm = _len_mm(w_attr, unit)
    hm = _len_mm(h_attr, unit)
    warnings: list[str] = []
    vb_x = vb_y = 0.0
    vb_w = vb_h = 0.0
    if vb_vals and len(vb_vals) == 4:
        vb_x, vb_y, vb_w, vb_h = vb_vals
    # 像素 → mm 比例
    if wm and vb_w:
        scale = wm / vb_w
    elif wm and not vb_w:
        scale = 1.0 if (w_attr or "").lower().endswith("mm") else 1.0
    elif vb_w:
        # 无物理尺寸：unit=auto 按 1 user unit = 1 mm 处理（激光/刻字导出常见）
        scale = 1.0
    else:
        scale = 1.0

    raw_paths: list[tuple[list[tuple[float, float]], bool]] = []

    def walk(el, mat):
        tag = _tag(el)
        if tag in ("defs", "clipPath", "mask", "symbol", "metadata", "title", "desc", "style", "script"):
            return
        own = _parse_transform(el.attrib.get("transform", ""))
        m = _mat_mul(mat, own)
        if tag == "path":
            for pts, closed in _parse_path(el.attrib.get("d", "")):
                raw_paths.append((_mat_apply(m, pts), closed))
        elif tag == "rect":
            x = float(el.attrib.get("x", 0) or 0)
            y = float(el.attrib.get("y", 0) or 0)
            w = float(el.attrib.get("width", 0) or 0)
            h = float(el.attrib.get("height", 0) or 0)
            rx = float(el.attrib.get("rx", 0) or 0)
            ry = float(el.attrib.get("ry", rx) or rx or 0)
            if w > 0 and h > 0:
                if rx > 0 or ry > 0:
                    rx = min(rx or ry, w / 2.0)
                    ry = min(ry or rx, h / 2.0)
                    pts = []
                    for cx, cy, a0 in ((x + w - rx, y + ry, -90), (x + w - rx, y + h - ry, 0),
                                       (x + rx, y + h - ry, 90), (x + rx, y + ry, 180)):
                        for k in range(7):
                            a = math.radians(a0 + 90.0 * k / 6.0)
                            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
                    pts.append(pts[0])
                else:
                    pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
                raw_paths.append((_mat_apply(m, pts), True))
        elif tag in ("circle", "ellipse"):
            cx = float(el.attrib.get("cx", 0) or 0)
            cy = float(el.attrib.get("cy", 0) or 0)
            if tag == "circle":
                rr = float(el.attrib.get("r", 0) or 0)
                rx = ry = rr
            else:
                rx = float(el.attrib.get("rx", 0) or 0)
                ry = float(el.attrib.get("ry", 0) or 0)
            if rx > 0 and ry > 0:
                pts = _ellipse_pts(cx, cy, rx, ry)
                pts.append(pts[0])
                raw_paths.append((_mat_apply(m, pts), True))
        elif tag in ("polygon", "polyline"):
            vals = [float(x) for x in _NUM_RE.findall(el.attrib.get("points", ""))]
            pts = [(vals[k], vals[k + 1]) for k in range(0, len(vals) - 1, 2)]
            if len(pts) >= 2:
                closed = tag == "polygon"
                if closed:
                    pts.append(pts[0])
                raw_paths.append((_mat_apply(m, pts), closed))
        elif tag == "line":
            x1, y1 = float(el.attrib.get("x1", 0) or 0), float(el.attrib.get("y1", 0) or 0)
            x2, y2 = float(el.attrib.get("x2", 0) or 0), float(el.attrib.get("y2", 0) or 0)
            raw_paths.append((_mat_apply(m, [(x1, y1), (x2, y2)]), False))
        for child in list(el):
            walk(child, m)

    walk(root, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0))

    # 视图框映射：用户坐标 (x - vb_x) * scale，Y 轴翻转（相对视框高度）
    if not vb_w:
        xs = [p[0] for pts, _ in raw_paths for p in pts] or [0.0]
        ys = [p[1] for pts, _ in raw_paths for p in pts] or [0.0]
        vb_x, vb_y = min(xs), min(ys)
        vb_w, vb_h = max(xs) - vb_x, max(ys) - vb_y
    bb = root.attrib.get("stroke") or ""
    _ = bb
    out_loops, out_opens = [], []
    for pts, closed in raw_paths:
        conv = [((px - vb_x) * scale, (vb_y + vb_h - py) * scale) for px, py in pts]
        arr = np.asarray(conv, dtype=np.float64)
        # 去掉连续重复点
        if len(arr) >= 2:
            keep = [0]
            for k in range(1, len(arr)):
                if abs(arr[k, 0] - arr[keep[-1], 0]) > 1e-7 or abs(arr[k, 1] - arr[keep[-1], 1]) > 1e-7:
                    keep.append(k)
            arr = arr[keep]
        if len(arr) < 2:
            continue
        same = abs(arr[0, 0] - arr[-1, 0]) < 1e-6 and abs(arr[0, 1] - arr[-1, 1]) < 1e-6
        if closed or (same and len(arr) >= 4):
            if same:
                arr = arr[:-1]
            if len(arr) >= 3:
                # 去掉共线冗余点
                out_loops.append(_simplify_collinear(arr))
        else:
            out_opens.append(arr)
    # 拼接首尾相连的开放路径
    if out_opens:
        loops2, opens2 = _chain(out_loops, out_opens)
        out_loops, out_opens = loops2, opens2
    if not out_loops:
        raise ValueError("SVG 中没有找到闭合轮廓（支持 path/rect/circle/ellipse/polygon/polyline/line 首尾相接）")
    # 归一化到 (0,0)
    allpts = np.vstack(out_loops)
    mn = allpts.min(axis=0)
    out_loops = [np.round(l - mn, 4) for l in out_loops]
    out_opens = [np.round(o - mn, 4) for o in out_opens]
    mx = allpts.max(axis=0) - mn
    if out_opens:
        warnings.append("有 %d 条开放路径未闭合，已忽略" % len(out_opens))
    return {"loops": out_loops, "opens": out_opens, "size": [round(float(mx[0]), 3), round(float(mx[1]), 3)],
            "unit_scale": round(scale, 5), "warnings": warnings}


def _simplify_collinear(arr: np.ndarray) -> np.ndarray:
    n = len(arr)
    if n <= 4:
        return arr
    keep = []
    for i in range(n):
        a, b, c = arr[(i - 1) % n], arr[i], arr[(i + 1) % n]
        cr = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(cr) > 1e-6 * (1.0 + math.hypot(b[0] - a[0], b[1] - a[1]) * math.hypot(c[0] - a[0], c[1] - a[1])):
            keep.append(b)
    if len(keep) < 3:
        return arr
    return np.asarray(keep, dtype=np.float64)


def _chain(loops: list[np.ndarray], opens: list[np.ndarray]):
    def key(p):
        return (round(float(p[0]) * 100), round(float(p[1]) * 100))

    cur = [list(map(tuple, o)) for o in opens]
    out_opens: list[np.ndarray] = []
    while cur:
        chain = cur.pop(0)
        changed = True
        while changed and key(chain[0]) != key(chain[-1]):
            changed = False
            for j in range(len(cur)):
                seg = cur[j]
                if key(seg[0]) == key(chain[-1]):
                    chain = chain + seg[1:]
                elif key(seg[-1]) == key(chain[-1]):
                    chain = chain + list(reversed(seg))[1:]
                elif key(seg[-1]) == key(chain[0]):
                    chain = seg[:-1] + chain
                elif key(seg[0]) == key(chain[0]):
                    chain = list(reversed(seg))[:-1] + chain
                else:
                    continue
                cur.pop(j)
                changed = True
                break
        if len(chain) >= 4 and key(chain[0]) == key(chain[-1]):
            loops.append(_simplify_collinear(np.asarray(chain[:-1], dtype=np.float64)))
        elif len(chain) >= 2:
            out_opens.append(np.asarray(chain, dtype=np.float64))
    return loops, out_opens


def parse_dxf_file(path) -> dict:
    from . import nest_cam

    r = nest_cam.read_dxf_polylines(path)
    loops = [np.asarray(l, dtype=np.float64) for l in r.get("loops") or [] if len(l) >= 3]
    opens = [np.asarray(o, dtype=np.float64) for o in r.get("opens") or [] if len(o) >= 2]
    if not loops:
        raise ValueError("DXF 中没有闭合轮廓（支持闭合 LWPOLYLINE/POLYLINE/CIRCLE 及首尾相接的 LINE/ARC）")
    allpts = np.vstack(loops)
    mn = allpts.min(axis=0)
    loops = [np.round(l - mn, 4) for l in loops]
    mx = allpts.max(axis=0) - mn
    warnings = ["有 %d 条开放路径未闭合，已忽略" % len(opens)] if opens else []
    return {"loops": loops, "opens": opens, "size": [round(float(mx[0]), 3), round(float(mx[1]), 3)], "warnings": warnings}


# ────────────────────────── 轮廓 → build123d 脚本 ──────────────────────────

def classify(loops: list[np.ndarray]) -> list[dict]:
    from . import nest_cam

    return nest_cam.classify_parts(loops)


def loops_to_code(loops: list[np.ndarray], thickness: float = 5.0, name: str = "导入轮廓") -> tuple[str, dict]:
    """闭合轮廓 → build123d 拉伸脚本（外轮廓拉伸，内环做孔）。返回 (code, info)。"""
    from . import nest_cam

    t = max(0.2, float(thickness or 5.0))
    parts = nest_cam.classify_parts(loops)

    def F(v):
        return ("%.3f" % float(v)).rstrip("0").rstrip(".")

    def pts_lit(arr):
        return "[" + ",".join("(%s,%s)" % (F(p[0]), F(p[1])) for p in arr) + "]"

    lines = [
        "# 由 2D 轮廓（SVG/DXF）自动生成的拉伸脚本",
        "from build123d import *",
        "",
        "THICKNESS = %s" % F(t),
        "",
        "def _plate(outer, holes, t):",
        "    face = make_face(Polyline(*[(x, y) for x, y in outer], close=True))",
        "    for h in holes:",
        "        face = face - make_face(Polyline(*[(x, y) for x, y in h], close=True))",
        "    return extrude(face, amount=t)",
        "",
    ]
    total_area = 0.0
    for i, part in enumerate(parts):
        outer = part["outer"]
        holes = part.get("holes") or []
        total_area += float(part.get("area") or 0)
        lines.append("_outer_%d = %s" % (i, pts_lit(outer)))
        lines.append("_holes_%d = [%s]" % (i, ", ".join(pts_lit(h) for h in holes)))
        lines.append("_part_%d = _plate(_outer_%d, _holes_%d, THICKNESS)" % (i, i, i))
    lines.append("result = _part_0")
    for i in range(1, len(parts)):
        lines.append("result = result + _part_%d" % i)
    code = "\n".join(lines) + "\n"
    info = {"parts": len(parts), "area_mm2": round(total_area, 2),
            "part_list": [{"outer_pts": int(len(p["outer"])), "holes": len(p.get("holes") or []),
                           "area_mm2": round(float(p.get("area") or 0), 2)} for p in parts]}
    return code, info


# ────────────────────────── 图片 → 高度场 STL ──────────────────────────

def _otsu(gray: np.ndarray) -> float:
    hist, _ = np.histogram(gray, bins=256, range=(0, 256))
    total = gray.size
    sum_all = float(np.dot(np.arange(256), hist))
    sum_b = 0.0
    w_b = 0.0
    best, thr = -1.0, 128.0
    for i in range(256):
        w_b += hist[i]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += i * hist[i]
        m_b = sum_b / w_b
        m_f = (sum_all - sum_b) / w_f
        var = w_b * w_f * (m_b - m_f) ** 2
        if var > best:
            best, thr = var, float(i)
    return thr


def load_image_gray(data: bytes, max_px: int = 96) -> np.ndarray:
    from PIL import Image, ImageOps

    im = Image.open(io.BytesIO(data))
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg.convert("L")
    else:
        im = im.convert("L")
    w, h = im.size
    m = max(8, min(160, int(max_px)))
    if max(w, h) > m:
        s = m / float(max(w, h))
        im = im.resize((max(4, int(round(w * s))), max(4, int(round(h * s)))), Image.LANCZOS)
    return np.asarray(im, dtype=np.float64)


def _heightfield_tris(Z: np.ndarray, dx: float, dy: float, base: float, ox: float = 0.0, oy: float = 0.0) -> np.ndarray:
    """高度场 Z (R,C) 顶面 z=base+Z → 水密三角网格（顶面 + 四周侧壁 + 底面），法线朝外。"""
    R, C = Z.shape
    X = ox + np.arange(C + 1)[None, :] * dx
    Y = oy + np.arange(R + 1)[:, None] * dy
    # 顶点取单元角点平均高度（兼容任意 R,C 映射：像素中心=格心，角点=相邻均值）
    Zp = np.zeros((R + 2, C + 2))
    Zp[1:-1, 1:-1] = Z
    Zc = 0.25 * (Zp[:-1, :-1] + Zp[:-1, 1:] + Zp[1:, :-1] + Zp[1:, 1:])   # (R+1, C+1)
    Vx = np.broadcast_to(X, (R + 1, C + 1))
    Vy = np.broadcast_to(Y, (R + 1, C + 1))
    Vz = base + Zc + 0.0
    top = np.stack([Vx, Vy, Vz], axis=-1)            # (R+1, C+1, 3)
    bot = np.stack([Vx, Vy, np.zeros_like(Vz)], axis=-1)
    tris = []
    # 顶面
    a = top[:-1, :-1].reshape(-1, 3)
    b = top[:-1, 1:].reshape(-1, 3)
    c = top[1:, 1:].reshape(-1, 3)
    d = top[1:, :-1].reshape(-1, 3)
    tris.append(np.stack([a, b, c], axis=1))
    tris.append(np.stack([a, c, d], axis=1))
    # 底面（法线 -z）
    ab, bb, cb, db = bot[:-1, :-1].reshape(-1, 3), bot[:-1, 1:].reshape(-1, 3), bot[1:, 1:].reshape(-1, 3), bot[1:, :-1].reshape(-1, 3)
    tris.append(np.stack([ab, db, cb], axis=1))
    tris.append(np.stack([ab, cb, bb], axis=1))

    def quad(p0, p1, p2, p3):
        tris.append(np.stack([p0, p1, p2], axis=0)[None, :, :])
        tris.append(np.stack([p0, p2, p3], axis=0)[None, :, :])

    # 四周边界（CCW：底边 +x，右边 +y，顶边 -x，左边 -y），侧壁四边形 (a, B(a), B(b), b)
    for j in range(C):
        quad(top[0, j], bot[0, j], bot[0, j + 1], top[0, j + 1])                    # y- 边
        quad(top[R, j + 1], bot[R, j + 1], bot[R, j], top[R, j])                    # y+ 边
    for i in range(R):
        quad(top[i + 1, C], bot[i + 1, C], bot[i, C], top[i, C])                    # x+ 边
        quad(top[i, 0], bot[i, 0], bot[i + 1, 0], top[i + 1, 0])                    # x- 边
    return np.concatenate(tris, axis=0).astype(np.float64)


def image_to_mesh(data: bytes, mode: str = "relief", width_mm: float = 60.0, max_height: float = 3.0,
                  base: float = 1.0, max_px: int = 72, threshold: float | None = None, invert: bool = False) -> tuple[np.ndarray, dict]:
    """图片 → (tris, info)。
    mode=relief：灰度映射高度（亮/白更高，invert 可反转）；
    mode=plate：铭牌/印章，暗部（低于阈值）凸起 max_height，阈值默认 Otsu 自动。"""
    gray = load_image_gray(data, max_px)
    if invert:
        gray = 255.0 - gray
    R, C = gray.shape
    w = max(5.0, min(2000.0, float(width_mm)))
    dx = w / C
    dy = dx
    base = max(0.2, float(base))
    mh = max(0.1, float(max_height))
    info: dict = {"mode": mode, "grid": [int(R), int(C)], "width_mm": round(C * dx, 2), "height_mm": round(R * dy, 2)}
    if mode == "plate":
        thr = float(threshold) if threshold is not None else _otsu(gray)
        mask = (gray < thr).astype(np.float64)
        Z = mask * mh
        info.update({"threshold": round(thr, 1), "raised_ratio": round(float(mask.mean()), 3)})
    else:
        g = gray / 255.0
        Z = (g - g.min()) / max(1e-6, float(g.max() - g.min())) * mh
        info.update({"height_range": [0.0, round(mh, 2)]})
    tris = _heightfield_tris(Z, dx, dy, base)
    info["base"] = round(base, 2)
    info["triangles"] = int(len(tris))
    # 面积/体积/包围盒
    cr = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    area = float(np.linalg.norm(cr, axis=1).sum() / 2.0)
    vol = float(np.einsum("ij,ij->i", tris[:, 0], np.cross(tris[:, 1], tris[:, 2])).sum() / 6.0)
    bmin = tris.reshape(-1, 3).min(axis=0)
    bmax = tris.reshape(-1, 3).max(axis=0)
    info.update({"area_mm2": round(area, 2), "volume_mm3": round(abs(vol), 2),
                 "bbox_min": [round(float(x), 3) for x in bmin], "bbox_max": [round(float(x), 3) for x in bmax]})
    return tris, info


def mesh_meta(tris: np.ndarray, extra: dict | None = None) -> dict:
    """生成与 worker 输出兼容的 meta（供预览摘要与 DFM/工程图使用）。"""
    cr = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    area = float(np.linalg.norm(cr, axis=1).sum() / 2.0)
    vol = abs(float(np.einsum("ij,ij->i", tris[:, 0], np.cross(tris[:, 1], tris[:, 2])).sum() / 6.0))
    bmin = tris.reshape(-1, 3).min(axis=0)
    bmax = tris.reshape(-1, 3).max(axis=0)
    size = bmax - bmin
    meta = {"bbox": [round(float(x), 3) for x in size], "volume": round(vol, 3), "area": round(area, 3),
            "mass_g": round(vol / 1000.0 * 1.24, 3), "cyl": [], "solids": 1,
            "mesh_only": True, "bbox_min": [round(float(x), 3) for x in bmin], "bbox_max": [round(float(x), 3) for x in bmax]}
    if extra:
        meta.update(extra)
    return meta
