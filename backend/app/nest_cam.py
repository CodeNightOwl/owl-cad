# -*- coding: utf-8 -*-
"""二维套料（DXF 轮廓 → 板材排版，底左启发式 + 栅格碰撞，支持多张板）与 2.5D CAM 刀路 / G-code 生成。

支持 GRBL / LinuxCNC / Marlin 后处理，刀路含外轮廓、孔、开槽。
"""
from __future__ import annotations

import io
import math

import numpy as np


# ─────────────────────────────── DXF 轮廓读取 ───────────────────────────────

def _arc_pts(cx, cy, r, a0, a1, seg_deg=6.0) -> list[tuple[float, float]]:
    sweep = a1 - a0
    if sweep <= 1e-9:
        sweep += 2 * math.pi
    n = max(3, int(abs(math.degrees(sweep)) / seg_deg) + 1)
    return [(cx + r * math.cos(a0 + sweep * i / n), cy + r * math.sin(a0 + sweep * i / n)) for i in range(n + 1)]


def _lw_points(ent) -> tuple[np.ndarray, bool]:
    """LWPOLYLINE / POLYLINE → 采样点（含 bulge 圆弧近似）。"""
    pts: list[tuple[float, float]] = []
    if ent.dxftype() == "LWPOLYLINE":
        raw = list(ent.get_points("xyb"))
        closed = bool(ent.closed)
    else:
        raw = [(v.dxf.location.x, v.dxf.location.y, v.dxf.bulge) for v in ent.vertices]
        closed = bool(ent.is_closed)
    if not raw:
        return np.zeros((0, 2)), closed
    for i, (x, y, b) in enumerate(raw):
        pts.append((float(x), float(y)))
        if abs(b) > 1e-9 and i + 1 < len(raw):
            nx, ny = float(raw[i + 1][0]), float(raw[i + 1][1])
            dx, dy = nx - x, ny - y
            chord = math.hypot(dx, dy)
            if chord < 1e-9:
                continue
            theta = 4.0 * math.atan(b)                  # 有符号圆心角
            r = chord / (2.0 * math.sin(abs(theta) / 2.0))
            # 圆心位于弦中垂线上，距弦中点 r*cos(theta/2)，正 bulge 时在弦右侧（顺时针走弧）
            mx, my = (x + nx) / 2.0, (y + ny) / 2.0
            d = r * math.cos(abs(theta) / 2.0)
            sgn = 1.0 if b > 0 else -1.0
            cx, cy = mx + (-dy / chord) * d * sgn, my + (dx / chord) * d * sgn
            a0 = math.atan2(y - cy, x - cx)
            mids = _arc_pts(cx, cy, r, a0, a0 + theta, 8.0)
            pts.extend(mids[1:-1])
    return np.asarray(pts, dtype=np.float64), closed


def read_dxf_polylines(path) -> dict:
    """读取 DXF，返回 {"loops": [闭合轮廓...], "opens": [开放折线/槽...]}（均为 Nx2 numpy 数组）。"""
    import ezdxf

    doc = ezdxf.readfile(str(path))
    msp = doc.modelspace()
    pieces: list[tuple[np.ndarray, bool]] = []
    for ent in msp:
        try:
            t = ent.dxftype()
            if t in ("LWPOLYLINE", "POLYLINE"):
                p, c = _lw_points(ent)
                if len(p) >= 2:
                    pieces.append((p, c))
            elif t == "LINE":
                s, e = ent.dxf.start, ent.dxf.end
                pieces.append((np.array([[s.x, s.y], [e.x, e.y]], dtype=np.float64), False))
            elif t == "CIRCLE":
                c = ent.dxf.center
                r = float(ent.dxf.radius)
                pieces.append((np.asarray(_arc_pts(c.x, c.y, r, 0, 2 * math.pi)[:-1], dtype=np.float64), True))
            elif t == "ARC":
                c = ent.dxf.center
                r = float(ent.dxf.radius)
                a0, a1 = math.radians(float(ent.dxf.start_angle)), math.radians(float(ent.dxf.end_angle))
                pieces.append((np.asarray(_arc_pts(c.x, c.y, r, a0, a1), dtype=np.float64), False))
            elif t == "SPLINE":
                pts = [(float(x), float(y)) for x, y in ent.flattening(0.2)]
                if len(pts) >= 2:
                    pieces.append((np.asarray(pts, dtype=np.float64), bool(ent.closed)))
        except Exception:  # noqa: BLE001
            continue
    closed, opens = [], []
    open_list: list[list[tuple[float, float]]] = []
    for p, c in pieces:
        if c and len(p) >= 3:
            closed.append(p)
        elif len(p) >= 2:
            open_list.append([(float(x), float(y)) for x, y in p])

    def key(pt):
        return (round(pt[0] * 100), round(pt[1] * 100))

    used = [False] * len(open_list)
    for i in range(len(open_list)):
        if used[i]:
            continue
        used[i] = True
        chain = list(open_list[i])
        changed = True
        while changed:
            changed = False
            if len(chain) > 2 and key(chain[0]) == key(chain[-1]):
                break
            for j in range(len(open_list)):
                if used[j]:
                    continue
                seg = open_list[j]
                if key(seg[0]) == key(chain[-1]):
                    chain.extend(seg[1:])
                elif key(seg[-1]) == key(chain[-1]):
                    chain.extend(list(reversed(seg))[1:])
                elif key(seg[-1]) == key(chain[0]):
                    chain = seg[:-1] + chain
                elif key(seg[0]) == key(chain[0]):
                    chain = list(reversed(seg))[:-1] + chain
                else:
                    continue
                used[j] = True
                changed = True
                break
        arr = np.asarray(chain, dtype=np.float64)
        if len(arr) >= 3 and key(chain[0]) == key(chain[-1]):
            closed.append(arr[:-1])
        elif len(arr) >= 2:
            opens.append(arr)
    return {"loops": closed, "opens": opens}


def poly_area(pts: np.ndarray) -> float:
    x, y = pts[:, 0], pts[:, 1]
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2.0)


def poly_length(pts: np.ndarray, closed: bool = True) -> float:
    if len(pts) < 2:
        return 0.0
    d = np.diff(np.vstack([pts, pts[:1]]) if closed else pts, axis=0)
    return float(np.hypot(d[:, 0], d[:, 1]).sum())


def point_in_poly(pts: np.ndarray, poly: np.ndarray) -> np.ndarray:
    """向量化射线法：pts (M,2) 是否在 poly (N,2) 内。"""
    x, y = pts[:, 0][:, None], pts[:, 1][:, None]
    px, py = poly[:, 0][None, :], poly[:, 1][None, :]
    px2, py2 = np.roll(poly[:, 0], -1)[None, :], np.roll(poly[:, 1], -1)[None, :]
    cond = (py > y) != (py2 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xint = (px2 - px) * (y - py) / (py2 - py + 1e-30) + px
    cross = cond & (x < xint)
    return (cross.sum(axis=1) % 2) == 1


def classify_parts(loops: list[np.ndarray]) -> list[dict]:
    """区分外轮廓与孔：被其它轮廓包含的环作为其内部孔。返回 [{outer, holes, area}]。"""
    areas = [poly_area(l) for l in loops]
    order = sorted(range(len(loops)), key=lambda i: -areas[i])
    parent: dict[int, int | None] = {}
    for a_i, i in enumerate(order):
        sample = loops[i][::max(1, len(loops[i]) // 12)][:12]
        best = None
        for j in order[:a_i]:
            if areas[j] <= areas[i] + 1e-6:
                continue
            if point_in_poly(sample, loops[j]).all():
                best = j
                break
        parent[i] = best
    parts = []
    for i in order:
        if parent[i] is None:
            holes = [loops[k] for k in order if parent.get(k) == i]
            net = areas[i] - sum(poly_area(h) for h in holes)
            parts.append({"outer": loops[i], "holes": holes, "area": max(net, 1e-9)})
    return parts


# ─────────────────────────────── 套料 ───────────────────────────────

def _bbox(p: np.ndarray):
    return float(p[:, 0].min()), float(p[:, 1].min()), float(p[:, 0].max()), float(p[:, 1].max())


def _rot_poly(p: np.ndarray, rot: int) -> np.ndarray:
    q = p.copy()
    for _ in range((int(rot) % 360) // 90):
        q = np.stack([-q[:, 1], q[:, 0]], axis=1)
    return q


def _raster(p: np.ndarray, cell: float):
    x0, y0, x1, y1 = _bbox(p)
    w = max(1, int(math.ceil((x1 - x0) / cell)))
    h = max(1, int(math.ceil((y1 - y0) / cell)))
    gx = x0 + (np.arange(w) + 0.5) * cell
    gy = y0 + (np.arange(h) + 0.5) * cell
    pts = np.stack(np.meshgrid(gx, gy), axis=-1).reshape(-1, 2)
    mask = point_in_poly(pts, p).reshape(h, w)
    if not mask.any():
        # 极小轮廓：至少占 1 格
        mask[h // 2, w // 2] = True
    return mask


def _dilate(mask: np.ndarray, pad: int) -> np.ndarray:
    if pad <= 0:
        return mask
    h, w = mask.shape
    out = np.zeros((h + 2 * pad, w + 2 * pad), dtype=bool)
    out[pad:pad + h, pad:pad + w] = mask
    # 可分离膨胀（方形结构元）
    acc = out.copy()
    for d in range(1, pad + 1):
        acc[d:, :] |= out[:-d, :]
        acc[:-d, :] |= out[d:, :]
    out2 = acc.copy()
    for d in range(1, pad + 1):
        out2[:, d:] |= acc[:, :-d]
        out2[:, :-d] |= acc[:, d:]
    return out2


def _nest_one(parts: list[dict], jobs: list[int], sheet_w: float, sheet_h: float, gap: float, margin: float,
              allow_rotate: bool, cell: float, mask_cache: dict):
    rows = int(math.ceil(sheet_h / cell))
    cols = int(math.ceil(sheet_w / cell))
    m_cells = int(round(margin / cell))
    pad = int(math.ceil(gap / cell))
    occ = np.zeros((rows + 2, cols + 2), dtype=np.int32)   # 四周留 1 格安全边
    placed = []
    failed = []

    def integral():
        return occ.cumsum(axis=0).cumsum(axis=1)

    J = integral()
    for pi in jobs:
        rots = [0, 90] if allow_rotate else [0]
        found = None
        for rot in rots:
            k = (pi, rot)
            if k not in mask_cache:
                q = _rot_poly(parts[pi]["outer"], rot)
                x0, y0, x1, y1 = _bbox(q)
                m = _raster(q, cell)
                pad_mask = _dilate(m, pad)
                mask_cache[k] = (m, pad_mask, q - np.array([x0, y0]))
            m, dm, q = mask_cache[k]
            h, w = dm.shape
            if h > rows - 2 * m_cells or w > cols - 2 * m_cells:
                continue
            for gy in range(m_cells, rows - m_cells - h + 1):
                y2 = gy + h - 1
                # 积分图：区域和（含四周安全边偏移 1）
                for gx in range(m_cells, cols - m_cells - w + 1):
                    x2 = gx + w - 1
                    s = int(J[y2 + 1, x2 + 1] - J[gy, x2 + 1] - J[y2 + 1, gx] + J[gy, gx])
                    if s > 0:
                        continue
                    region = occ[gy:gy + h, gx:gx + w]
                    if not (region[dm] > 0).any():
                        found = (rot, gx, gy, m, dm, q)
                        break
                if found:
                    break
            if found:
                break
        if not found:
            failed.append(pi)
            continue
        rot, gx, gy, m, dm, q = found
        h, w = dm.shape
        x_mm = gx * cell
        y_mm = gy * cell
        outer_t = q + np.array([x_mm, y_mm])
        holes_t = []
        for hp in parts[pi]["holes"]:
            r = _rot_poly(hp, rot)
            rx0, ry0, _, _ = _bbox(_rot_poly(parts[pi]["outer"], rot))
            holes_t.append(r + np.array([x_mm - rx0, y_mm - ry0]))
        placed.append({"part": int(pi), "rot": rot, "x": round(x_mm, 2), "y": round(y_mm, 2),
                       "outer": outer_t, "holes": holes_t, "area": parts[pi]["area"]})
        occ[gy:gy + h, gx:gx + w][dm] = 1
        J = integral()
    return placed, failed


def nest(parts: list[dict], sheet_w: float, sheet_h: float, gap: float = 3.0, margin: float = 5.0,
         allow_rotate: bool = True, qty: int = 1, qtys: list[int] | None = None, max_sheets: int = 10,
         cell: float | None = None) -> dict:
    """多张板套料（贪心：大件优先，放不下的进入下一张板）。"""
    sheet_w = max(20.0, float(sheet_w))
    sheet_h = max(20.0, float(sheet_h))
    gap = max(0.0, float(gap))
    margin = max(0.0, min(float(margin), sheet_w / 4, sheet_h / 4))
    if not parts:
        return {"ok": False, "error": "没有可套料的闭合轮廓"}
    cell = float(cell) if cell else max(1.0, math.sqrt(sheet_w * sheet_h / 45000.0))
    cell = max(0.5, min(10.0, cell))
    jobs = []
    for idx, pt in enumerate(parts):
        n = int(qtys[idx]) if qtys and idx < len(qtys) else int(qty)
        jobs.extend([idx] * max(0, n))
    if not jobs:
        return {"ok": False, "error": "数量为 0"}
    jobs.sort(key=lambda i: -parts[i]["area"])
    mask_cache: dict = {}
    remaining = jobs
    sheets = []
    first_sheet_fail: list[int] = []
    max_sheets = max(1, min(20, int(max_sheets)))
    while remaining and len(sheets) < max_sheets:
        placed, failed = _nest_one(parts, remaining, sheet_w, sheet_h, gap, margin, allow_rotate, cell, mask_cache)
        if not placed:
            first_sheet_fail = failed
            break
        for p in placed:
            p["sheet"] = len(sheets)
        sheets.append(placed)
        remaining = failed
    all_placed = [p for s in sheets for p in s]
    if not all_placed:
        return {"ok": False, "error": "零件尺寸超过板材（%.0f×%.0f mm）" % (sheet_w, sheet_h), "failed": len(jobs)}
    used = sum(p["area"] for p in all_placed)
    sheet_area = sheet_w * sheet_h
    util = used / (sheet_area * len(sheets))
    out_sheets = []
    for si, pl in enumerate(sheets):
        full = [p for p in pl]
        out_sheets.append({"index": si, "placed": len(pl), "full": full})
    return {"ok": True, "sheet_w": sheet_w, "sheet_h": sheet_h, "gap": gap, "margin": round(margin, 2),
            "cell": round(cell, 2), "qty": len(jobs), "placed": len(all_placed), "failed": len(remaining),
            "utilization": round(util, 4), "used_area": round(used, 1), "sheet_area": round(sheet_area, 1),
            "sheet_count": len(sheets), "sheets": out_sheets,
            "parts": [{"index": i, "area": round(pt["area"], 1), "holes": len(pt["holes"]),
                       "bbox": [round(x, 2) for x in _bbox(pt["outer"])]} for i, pt in enumerate(parts)]}


def _public_nest(r: dict) -> dict:
    """去掉 numpy 数组，供 JSON 返回。"""
    if not r.get("ok"):
        return r
    out = {k: v for k, v in r.items() if k != "sheets"}
    out["sheets"] = []
    for s in r["sheets"]:
        out["sheets"].append({"index": s["index"], "placed": s["placed"],
                              "placements": [{k: v for k, v in p.items() if k not in ("outer", "holes")} for p in s["full"]]})
    return out


def nest_svg(result: dict, title: str = "套料排版") -> str:
    sw, sh = result["sheet_w"], result["sheet_h"]
    sheets = result.get("sheets") or []
    if not sheets:
        return '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="80"><text x="10" y="30">无排版结果</text></svg>'
    ns = len(sheets)
    scale = min(1.0, 860.0 / sw, 420.0 / sh)
    pw, ph = sw * scale, sh * scale
    W = max(pw + 60, 900.0)
    H = 56 + ns * (ph + 46) + 16
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="%.0f" height="%.0f" viewBox="0 0 %.0f %.0f">' % (W, H, W, H),
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           '<text x="24" y="30" font-family="sans-serif" font-size="16" fill="#111">%s · %.0f×%.0f mm · 利用率 %.1f%% · %d 件 / %d 张板</text>'
           % (title, sw, sh, result["utilization"] * 100, result["placed"], ns)]
    colors = ["#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4", "#ec4899", "#84cc16"]
    ox = 30.0
    for si, s in enumerate(sheets):
        oy = 50.0 + si * (ph + 46)
        out.append('<text x="%.0f" y="%.0f" font-family="sans-serif" font-size="12" fill="#475569">板 %d（%d 件）</text>'
                   % (ox, oy + 12, si + 1, s["placed"]))
        oy += 18
        out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="#f8fafc" stroke="#334155" stroke-width="1.5"/>'
                   % (ox, oy, pw, ph))
        m = result.get("margin", 0)
        out.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" fill="none" stroke="#94a3b8" stroke-dasharray="4 3"/>'
                   % (ox + m * scale, oy + m * scale, (sw - 2 * m) * scale, (sh - 2 * m) * scale))

        def path_d(poly):
            return "M " + " L ".join("%.2f %.2f" % (ox + float(x) * scale, oy + (sh - float(y)) * scale) for x, y in poly) + " Z"

        for p in s["full"]:
            col = colors[p["part"] % len(colors)]
            d = path_d(p["outer"]) + " " + " ".join(path_d(h) for h in p.get("holes") or [])
            out.append('<path d="%s" fill="%s" fill-opacity="0.35" fill-rule="evenodd" stroke="%s" stroke-width="1.2"/>' % (d, col, col))
            cx = float(np.mean(p["outer"][:, 0]))
            cy = float(np.mean(p["outer"][:, 1]))
            out.append('<text x="%.2f" y="%.2f" font-family="sans-serif" font-size="11" text-anchor="middle" fill="#0f172a">#%d</text>'
                       % (ox + cx * scale, oy + (sh - cy) * scale, p["part"] + 1))
    out.append("</svg>")
    return "\n".join(out)


def nest_dxf(result: dict) -> str:
    import ezdxf

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for si, s in enumerate(result.get("sheets") or []):
        ox = si * (result["sheet_w"] + 50.0)
        msp.add_lwpolyline([(ox, 0), (ox + result["sheet_w"], 0), (ox + result["sheet_w"], result["sheet_h"]), (ox, result["sheet_h"])],
                           close=True, dxfattribs={"layer": "SHEET"})
        for p in s["full"]:
            msp.add_lwpolyline([(float(x) + ox, float(y)) for x, y in p["outer"]], close=True, dxfattribs={"layer": "PART"})
            for h in p.get("holes") or []:
                msp.add_lwpolyline([(float(x) + ox, float(y)) for x, y in h], close=True, dxfattribs={"layer": "PART"})
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue()


# ─────────────────────────────── 2.5D CAM ───────────────────────────────

def _fmt(v: float) -> str:
    s = ("%.3f" % float(v)).rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def cam_toolpaths(data: dict, tool_d: float = 3.175, depth: float = 3.0, stepdown: float = 1.5,
                  feed: float = 600.0, plunge: float = 200.0, safe_z: float = 5.0, spindle: int = 10000,
                  post: str = "grbl") -> dict:
    """由 DXF 轮廓生成 2.5D 刀路与 G-code。data 来自 read_dxf_polylines。"""
    loops = list(data.get("loops") or [])
    opens = list(data.get("opens") or [])
    if not isinstance(data.get("loops"), list) or (not loops and not opens and data.get("sheets")):
        # 兼容套料结果：直接对排版后的轮廓生成刀路（多张板沿 X 平移排列）
        loops, opens = [], []
        pitch = float(data.get("sheet_w", 0) or 0) + 50.0
        for si, s in enumerate(data.get("sheets") or []):
            ox = si * pitch
            for pl in s.get("full") or s.get("placements") or []:
                if "outer" not in pl:
                    continue
                loops.append(np.asarray(pl["outer"], dtype=np.float64) + np.array([ox, 0.0]))
                for hp in pl.get("holes") or []:
                    loops.append(np.asarray(hp, dtype=np.float64) + np.array([ox, 0.0]))
    if not loops and not opens:
        raise ValueError("DXF 中没有可用轮廓")
    tool_d = max(0.2, float(tool_d))
    depth = max(0.1, float(depth))
    stepdown = max(0.05, min(float(stepdown), depth))
    feed = max(10.0, float(feed))
    plunge = max(5.0, float(plunge))
    safe_z = max(1.0, float(safe_z))
    spindle = max(0, int(spindle))
    n_passes = int(math.ceil(depth / stepdown - 1e-9))
    post = (post or "grbl").lower()
    if post not in ("grbl", "linuxcnc", "marlin"):
        raise ValueError("不支持的后处理：%s（可选 grbl / linuxcnc / marlin）" % post)
    lines: list[str] = []
    name = {"grbl": "GRBL", "linuxcnc": "LinuxCNC", "marlin": "Marlin"}[post]
    lines += ["(Owl-cad 2.5D CAM - %s post)" % name,
              "(Tool D=%.3f mm, depth=%.2f mm, stepdown=%.2f mm, passes=%d)" % (tool_d, depth, stepdown, n_passes),
              "(Note: tool center follows contour, no cutter compensation)"]
    if post == "grbl":
        lines += ["G21", "G90", "G94", "G17", "G0 Z%s" % _fmt(safe_z), "M3 S%d" % spindle]
    elif post == "linuxcnc":
        lines += ["G21 G90 G94 G17 G40 G49 G80", "G0 Z%s" % _fmt(safe_z), "M3 S%d" % spindle, "F%s" % _fmt(feed)]
    else:
        lines += ["G21", "G90", "G0 Z%s" % _fmt(safe_z), "M3 S%d" % spindle]
    rapid_len = 0.0
    cur = None

    paths = [(l, True) for l in loops] + [(o, False) for o in opens]
    for pts, closed in paths:
        p = np.asarray(pts, dtype=np.float64)
        seq = np.vstack([p, p[:1]]) if closed else p
        start = seq[0]
        if cur is not None:
            rapid_len += float(math.hypot(start[0] - cur[0], start[1] - cur[1]))
        lines.append("G0 X%s Y%s" % (_fmt(start[0]), _fmt(start[1])))
        for k in range(1, n_passes + 1):
            z = -min(depth, k * stepdown)
            lines.append("G1 Z%s F%s" % (_fmt(z), _fmt(plunge)))
            for q in seq[1:]:
                lines.append("G1 X%s Y%s F%s" % (_fmt(q[0]), _fmt(q[1]), _fmt(feed)))
            lines.append("G0 Z%s" % _fmt(safe_z))
        cur = seq[-1]
    cut_len = sum(poly_length(l, True) * n_passes for l in loops) + sum(poly_length(o, False) * n_passes for o in opens)
    if post == "linuxcnc":
        lines += ["M5", "G0 Z%s" % _fmt(safe_z), "M2"]
    elif post == "marlin":
        lines += ["M5", "G0 Z%s" % _fmt(safe_z), "M84"]
    else:
        lines += ["M5", "G0 Z%s" % _fmt(safe_z), "M30"]
    plunge_time = len(paths) * n_passes * (depth / n_passes / plunge * 60.0 + 1.5)
    time_s = cut_len / feed * 60.0 + plunge_time + rapid_len / 4000.0 * 60.0 + 5.0
    return {"ok": True, "post": post, "gcode": "\n".join(lines) + "\n", "passes": n_passes,
            "loops": len(loops), "slots": len(opens), "cut_length_mm": round(cut_len, 1),
            "rapid_length_mm": round(rapid_len, 1), "time_s": round(time_s, 1),
            "tool_d": tool_d, "depth": depth, "stepdown": stepdown, "feed": feed}


def toolpath_svg(data: dict, gcode_info: dict | None = None, title: str = "刀路预览") -> str:
    loops, opens = data.get("loops") or [], data.get("opens") or []
    allp = loops + opens
    if not allp:
        return '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="60"><text x="10" y="30">无刀路</text></svg>'
    xs = np.concatenate([p[:, 0] for p in allp])
    ys = np.concatenate([p[:, 1] for p in allp])
    x0, y0, x1, y1 = float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())
    w, h = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
    scale = min(860.0 / w, 560.0 / h)
    pad = 40.0
    W, H = w * scale + pad * 2, h * scale + pad * 2 + 24

    def P(pt):
        return (pad + (float(pt[0]) - x0) * scale, H - pad - (float(pt[1]) - y0) * scale)

    head = title + ((" · 切削 %.0f mm · 约 %.0f s" % (gcode_info.get("cut_length_mm", 0), gcode_info.get("time_s", 0))) if gcode_info else "")
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="%.0f" height="%.0f" viewBox="0 0 %.0f %.0f">' % (W, H, W, H),
           '<rect width="100%" height="100%" fill="#0f172a"/>',
           '<text x="12" y="20" font-family="sans-serif" font-size="13" fill="#e2e8f0">%s</text>' % head]
    prev = None
    for p, closed in [(l, True) for l in loops] + [(o, False) for o in opens]:
        a = P(p[0])
        if prev is not None:
            out.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="#475569" stroke-width="1" stroke-dasharray="4 4"/>'
                       % (prev[0], prev[1], a[0], a[1]))
        d = "M " + " L ".join("%.2f %.2f" % P(q) for q in p) + (" Z" if closed else "")
        out.append('<path d="%s" fill="none" stroke="#38bdf8" stroke-width="1.6"/>' % d)
        prev = P(p[-1])
    out.append("</svg>")
    return "\n".join(out)
