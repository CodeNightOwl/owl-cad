# -*- coding: utf-8 -*-
"""2D 工程图（SVG）生成：由 worker 输出的三视图投影 polynline（HLR 消隐）+ 几何元数据 + 外观方案 spec
绘制 A3 横向比例的图纸：主视/俯视/右视/等轴测 + 外形尺寸 + 孔/凸台中心线 + 引出标注 + PCB 尺寸图 + 标题栏。

视图坐标约定（与 worker.py 的 VIEWS 一致）：
  front: u = X, v = Z      top: u = X, v = Y      right: u = Y, v = Z
  iso  : u = (x+y)/√2, v = (-x+y+2z)/√6
"""
import html
import math

SHEET_W, SHEET_H = 1600, 1180
SHEET_TW, SHEET_TH = 752, 440
M = 32
TILE_Y0, TILE_GAP = 118, 16
PAD = {"l": 64, "r": 80, "t": 58, "b": 62}

VIEWS = [
    {"key": "front", "title": "主视图（前视）", "dir": (0, -1, 0), "up": (0, 0, 1)},
    {"key": "top", "title": "俯视图", "dir": (0, 0, 1), "up": (0, 1, 0)},
    {"key": "right", "title": "右视图", "dir": (1, 0, 0), "up": (0, 0, 1)},
    {"key": "iso", "title": "等轴测", "dir": (1, -1.25, 0.9), "up": (0, 0, 1)},
]
FONT = '"Microsoft YaHei","PingFang SC","Noto Sans CJK SC",system-ui,sans-serif'


# ────────────────────────── 格式化工具 ──────────────────────────
def fmt_n(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    if abs(f - round(f)) < 0.05:
        return "%d" % round(f)
    return ("%.2f" % f).rstrip("0").rstrip(".")


def _esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def est_text_w(text, size):
    w = 0.0
    for ch in str(text):
        cp = ord(ch)
        if cp > 0x2E7F:
            w += size * 1.0
        elif ch == " ":
            w += size * 0.32
        elif ch in "Ø×±°":
            w += size * 0.72
        else:
            w += size * 0.56
    return w


def _truncate(text, size, max_w):
    t = str(text)
    if est_text_w(t, size) <= max_w:
        return t
    while len(t) > 1 and est_text_w(t + "…", size) > max_w:
        t = t[:-1]
    return t + "…"


class _Svg:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.out = []

    def add(self, s):
        self.out.append(s)

    def text(self, x, y, s, size=12, color="#233046", bold=False, anchor="start", baseline="middle"):
        self.add(
            '<text x="%.2f" y="%.2f" font-size="%s" fill="%s" font-weight="%s" text-anchor="%s" dominant-baseline="%s">%s</text>'
            % (x, y, size, color, "700" if bold else "400", anchor, baseline, _esc(s))
        )

    def line(self, x1, y1, x2, y2, color="#2f3b4f", width=1.0, dash=None):
        d = ' stroke-dasharray="%s"' % dash if dash else ""
        self.add('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="%s"%s/>' % (x1, y1, x2, y2, color, width, d))

    def polyline(self, pts, color="#1f2c40", width=1.4, dash=None):
        d = ' stroke-dasharray="%s"' % dash if dash else ""
        p = " ".join("%.2f,%.2f" % (x, y) for x, y in pts)
        self.add('<polyline points="%s" fill="none" stroke="%s" stroke-width="%s" stroke-linejoin="round" stroke-linecap="round"%s/>' % (p, color, width, d))

    def rect(self, x, y, w, h, fill="#ffffff", stroke="#cbd3e0", width=1.5, rx=0, dash=None, opacity=None):
        d = ' stroke-dasharray="%s"' % dash if dash else ""
        o = ' fill-opacity="%s"' % opacity if opacity is not None else ""
        self.add('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="%s" fill="%s"%s stroke="%s" stroke-width="%s"%s/>' % (x, y, w, h, rx, fill, o, stroke, width, d))

    def circle(self, cx, cy, r, fill="none", stroke="none", width=1.0, dash=None, opacity=None):
        d = ' stroke-dasharray="%s"' % dash if dash else ""
        o = ' fill-opacity="%s"' % opacity if opacity is not None else ""
        self.add('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="%s"%s stroke="%s" stroke-width="%s"%s/>' % (cx, cy, r, fill, o, stroke, width, d))

    def tag(self, text, x, y, size=12, color="#1f2c40", bg="#ffffff", pad=5):
        w = est_text_w(text, size) + pad * 2
        h = size + 6
        if bg:
            self.rect(x - w / 2, y - h / 2, w, h, fill=bg, stroke="none", width=0)
        self.text(x, y + 0.5, text, size=size, color=color, anchor="middle")

    def arrow(self, x1, y1, x2, y2):
        self.line(x1, y1, x2, y2, color="#2f3b4f", width=1.4)
        ang = math.atan2(y2 - y1, x2 - x1)
        ah = 9
        for (x, y, a) in ((x1, y1, ang + math.pi), (x2, y2, ang)):
            p1 = (x + math.cos(a + 0.42) * ah, y + math.sin(a + 0.42) * ah)
            p2 = (x + math.cos(a - 0.42) * ah, y + math.sin(a - 0.42) * ah)
            self.add('<polygon points="%.2f,%.2f %.2f,%.2f %.2f,%.2f" fill="#2f3b4f"/>' % (x, y, p1[0], p1[1], p2[0], p2[1]))

    def render(self):
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family=\'%s\'>\n'
            '<rect width="%d" height="%d" fill="#eef1f6"/>\n%s\n</svg>'
            % (self.w, self.h, self.w, self.h, FONT, self.w, self.h, "\n".join(self.out))
        )


# ────────────────────────── 自动标注（无 spec 时从 meta 提取） ──────────────────────────
def _draw_uv(axis, p):
    if axis == "X":
        return [p[1], p[2]]
    if axis == "Y":
        return [p[0], p[2]]
    return [p[0], p[1]]


def _cyl_label(g):
    return "%sØ%s%s" % (
        ("%d×" % g["n"]) if g["n"] > 1 else "",
        fmt_n(g["d"]),
        " 凸台" if g["kind"] == "boss" else (" 通孔" if g["through"] else " 孔深 " + fmt_n(g["len"])),
    )


def auto_centers(meta):
    """每个圆柱孔/凸台在其呈圆的投影视图上画中心线（Z→俯视、Y→主视、X→右视）。"""
    lst = list((meta or {}).get("cyl") or []) + list((meta or {}).get("arcs") or [])
    out, seen = [], set()
    for c in lst:
        if len(out) >= 80:
            break
        if not isinstance(c, dict):
            continue
        cc = c.get("c")
        if not isinstance(cc, list) or len(cc) != 3:
            continue
        try:
            d = float(c.get("d") or 0)
            p = [float(v) for v in cc]
        except (TypeError, ValueError):
            continue
        if d < 1.5 or not all(math.isfinite(v) for v in p):
            continue
        axis = c.get("axis") if c.get("axis") in ("X", "Y") else "Z"
        view = "top" if axis == "Z" else ("front" if axis == "Y" else "right")
        uv = _draw_uv(axis, p)
        key = (view, round(uv[0] * 10), round(uv[1] * 10), round(d, 1))
        if key in seen:
            continue
        seen.add(key)
        out.append({"view": view, "u": uv[0], "v": uv[1], "d": d})
    return out


def _sym_vals(vals):
    r = []
    for v0 in vals:
        v = round(float(v0) * 100) / 100
        if not math.isfinite(v):
            continue
        if not any(abs(x - v) < 0.02 for x in r):
            r.append(v)
    if not r:
        return "—"
    if all(abs(v) < 0.02 for v in r):
        return "0"
    if all(any(abs(x + v) < 0.03 for x in r) for v in r):
        absv = sorted({round(abs(v) * 100) / 100 for v in r}, reverse=True)
        return "，".join(("0" if v < 0.02 else "±" + fmt_n(v)) for v in absv[:3]) + (" 等" if len(absv) > 3 else "")
    r.sort()
    return " / ".join(fmt_n(v) for v in r[:4]) + (" / …" if len(r) > 4 else "")


def auto_spec(meta, name):
    """无外观方案时，根据几何元数据自动生成 spec（产品名 / 自动标注 / 说明）。"""
    bbox = (meta or {}).get("bbox") or []
    L, W, H = (float(bbox[i]) if len(bbox) == 3 else 0.0 for i in range(3))
    bmin = (meta or {}).get("bmin") if isinstance((meta or {}).get("bmin"), list) and len((meta or {}).get("bmin")) == 3 else [0, 0, 0]
    bmin = [float(x) for x in bmin]
    cx0, cy0 = bmin[0] + L / 2.0, bmin[1] + W / 2.0
    cyl = [c for c in ((meta or {}).get("cyl") or []) if isinstance(c, dict) and isinstance(c.get("c"), list) and len(c["c"]) == 3 and float(c.get("d") or 0) > 0]

    groups, gmap = [], {}
    for c in cyl:
        axis = c.get("axis") if c.get("axis") in ("X", "Y") else "Z"
        kind = "boss" if c.get("kind") == "boss" else "hole"
        through = bool(c.get("through"))
        d = round(float(c["d"]) * 100) / 100
        ln = round(float(c.get("len") or 0) * 10) / 10
        key = (axis, kind, through, d, ln)
        g = gmap.get(key)
        if not g:
            g = gmap[key] = {"axis": axis, "kind": kind, "through": through, "d": d, "len": ln, "pts": [], "n": 0}
            groups.append(g)
        g["n"] += 1
        g["pts"].append([float(x) for x in c["c"]])

    TW, TH, FS, BH = SHEET_TW, SHEET_TH, 12.5, 21
    PADL, PADR, PADT, PADB = 64, 80, 58, 62
    placed = {}
    callouts = []

    def hit(lst, b):
        return any(not (b[2] < o[0] or b[0] > o[2] or b[3] < o[1] or b[1] > o[3]) for o in lst)

    for g in groups:
        if len(callouts) >= 12 or not (L > 0 and W > 0 and H > 0):
            break
        if g["axis"] == "X":
            vr = {"view": "right", "umin": bmin[1], "umax": bmin[1] + W, "vmin": bmin[2], "vmax": bmin[2] + H}
        elif g["axis"] == "Y":
            vr = {"view": "front", "umin": bmin[0], "umax": bmin[0] + L, "vmin": bmin[2], "vmax": bmin[2] + H}
        else:
            vr = {"view": "top", "umin": bmin[0], "umax": bmin[0] + L, "vmin": bmin[1], "vmax": bmin[1] + W}
        span_u, span_v = vr["umax"] - vr["umin"], vr["vmax"] - vr["vmin"]
        if span_u <= 0 or span_v <= 0:
            continue
        s = min((TW - PADL - PADR) / span_u, (TH - PADT - PADB) / span_v)
        uc, vc = (vr["umin"] + vr["umax"]) / 2, (vr["vmin"] + vr["vmax"]) / 2
        cu, cv = _draw_uv(g["axis"], g["pts"][0])
        ax, ay = TW / 2 + (cu - uc) * s, TH / 2 - (cv - vc) * s
        px_umax = TW / 2 + (vr["umax"] - uc) * s
        py_vmin = TH / 2 - (vr["vmin"] - vc) * s
        txt = _cyl_label(g)
        w = min(est_text_w(txt, FS) + 10, TW - 40)
        x_min = 6 + w / 2
        x_max = max(x_min, min(TW - 6 - w / 2, px_umax + 26 - w / 2))
        y_min = 46 + BH / 2
        y_max = max(y_min, py_vmin + 22 - BH / 2)
        su = 1 if ax >= TW / 2 else -1
        sv = 1 if ay <= TH / 2 else -1
        lst = placed.setdefault(vr["view"], [])
        pick = None
        for (du, dv) in ((su, sv), (su, -sv), (-su, sv), (-su, -sv)):
            cx = max(x_min, min(x_max, ax + du * (w / 2 + 26)))
            cy = max(y_min, min(y_max, ay + dv * (BH / 2 + 22)))
            box = [cx - w / 2 - 4, cy - BH / 2 - 4, cx + w / 2 + 4, cy + BH / 2 + 4]
            if pick is None:
                pick = {"cx": cx, "cy": cy, "box": box}
            if not hit(lst, box):
                pick = {"cx": cx, "cy": cy, "box": box}
                break
        lst.append(pick["box"])
        callouts.append({
            "view": vr["view"], "u": cu, "v": cv, "text": txt,
            "dx": round((pick["cx"] - ax) / s * 100) / 100, "dy": round(-(pick["cy"] - ay) / s * 100) / 100,
        })

    notes = []
    if groups:
        parts = [_cyl_label(g) for g in groups[:6]]
        notes.append("自动识别圆柱特征：" + "、".join(parts) + (" 等" if len(groups) > 6 else "")
                     + "（Ø 为圆柱面直径，孔深为圆柱面长度；凸台为外圆柱面）")
    else:
        notes.append("未检测到完整圆柱孔/凸台特征，仅标注外形尺寸；外圆角、倒角等曲面请以 3D 模型为准。")
    pos_lines = 0
    for axis in ("Z", "X", "Y"):
        gs = [g for g in groups if g["axis"] == axis]
        if not gs or pos_lines >= 2:
            continue
        pts = [p for g in gs for p in g["pts"]]
        if axis == "Z":
            line = "Z 轴特征中心：X " + _sym_vals([p[0] - cx0 for p in pts]) + "，Y " + _sym_vals([p[1] - cy0 for p in pts]) + "（相对外形中心，见俯视图）"
        elif axis == "Y":
            line = "Y 轴特征中心：X " + _sym_vals([p[0] - cx0 for p in pts]) + "，Z 距底面 " + _sym_vals([p[2] - bmin[2] for p in pts]) + "（见主视图）"
        else:
            line = "X 轴特征中心：Y " + _sym_vals([p[1] - cy0 for p in pts]) + "，Z 距底面 " + _sym_vals([p[2] - bmin[2] for p in pts]) + "（见右视图）"
        notes.append(line)
        pos_lines += 1
    vol = float((meta or {}).get("volume") or 0)
    notes.append("外形 " + fmt_n(L) + " × " + fmt_n(W) + " × " + fmt_n(H) + " mm"
                 + ("，体积约 " + fmt_n(round(vol / 100) / 10) + " cm³" if vol > 0 else "")
                 + "；尺寸与孔位由 3D 模型几何自动提取，单位 mm，未注圆角/倒角/拔模斜度请以 3D 模型为准。")
    notes.append("孔/凸台中心以点划线中心线标出；一般公差按 GB/T 1804-m（线性 ±0.1 mm，角度 ±0.5°）。")
    return {
        "product": name or "3D 模型",
        "sheetTitle": "2D 尺寸图 · 多视图 + 自动尺寸标注",
        "sheetPill": "由 3D 模型自动生成",
        "overall": {"length": L, "width": W, "height": H},
        "pcb": None,
        "callouts": callouts,
        "notes": notes,
    }


# ────────────────────────── 图纸渲染 ──────────────────────────
def _view_extent(view_key, meta, proj):
    """视图范围：优先由投影折线求包围盒；无投影数据时用包围盒角点投影估算。"""
    pts = []
    if isinstance(proj, dict):
        for k in ("visible", "hidden"):
            for poly in (proj.get(k) or []):
                pts.extend(poly)
    if pts:
        us = [p[0] for p in pts]
        vs = [p[1] for p in pts]
        return min(us), max(us), min(vs), max(vs), True
    bb = (meta or {}).get("bbox") or [100, 100, 100]
    bmin = (meta or {}).get("bmin") or [0, 0, 0]
    x0, y0, z0 = (float(v) for v in bmin)
    x1, y1, z1 = x0 + float(bb[0]), y0 + float(bb[1]), z0 + float(bb[2])
    us, vs = [], []
    for x in (x0, x1):
        for y in (y0, y1):
            for z in (z0, z1):
                if view_key == "front":
                    u, v = x, z
                elif view_key == "top":
                    u, v = x, y
                elif view_key == "right":
                    u, v = y, z
                else:
                    u, v = (x + y) / math.sqrt(2), (-x + y + 2 * z) / math.sqrt(6)
                us.append(u)
                vs.append(v)
    return min(us), max(us), min(vs), max(vs), False


def prepare_spec(meta, spec=None, product=None, category_name=None):
    """补齐外观方案 spec（缺省时按几何自动标注 + 自动中心线），返回 (spec, name)。SVG / DXF 共用。"""
    meta = meta or {}
    auto = (not isinstance(spec, dict)) or (not spec.get("overall"))
    if auto:
        name = product or category_name or "3D 模型"
        spec = auto_spec(meta, name)
    else:
        spec = dict(spec)
        if product:
            spec["product"] = product
    name = spec.get("product") or product or category_name or "3D 模型"
    spec.setdefault("centers", auto_centers(meta))
    return spec, name


def render_drawing_svg(proj, meta, spec=None, product=None, doc_no=None, category_name=None, sheet_title=None, sheet_pill=None):
    """生成 2D 工程图 SVG 字符串。

    proj: worker 导出的 drawing.json（{"front":{"visible":[[[u,v],...]],"hidden":[...]}, ...}）
    meta: 几何元数据（bbox / bmin / cyl / arcs / volume）
    spec: 外观方案 spec（可缺省；缺省时自动从 meta 提取标注）
    返回 (svg_text, product_name)
    """
    meta = meta or {}
    proj = proj or {}
    spec, name = prepare_spec(meta, spec, product, category_name)
    if sheet_title:
        spec["sheetTitle"] = sheet_title
    if sheet_pill:
        spec["sheetPill"] = sheet_pill
    doc_no = doc_no or spec.get("docNo") or "CADFORGE-AUTO"
    spec.setdefault("centers", auto_centers(meta))
    spec.setdefault("docNo", doc_no)

    s = _Svg(SHEET_W, SHEET_H)

    # ── 标题栏（顶部） ──
    s.text(M, 48, _truncate(name, 27, 620), size=27, color="#1b2637", bold=True)
    title_w = min(est_text_w(name, 27), 620)
    s.text(M + title_w + 16, 55, _truncate(spec.get("sheetTitle") or "2D 尺寸图 · 多视图 + 尺寸标注", 16, 640),
           size=16, color="#5a687e")
    o = spec.get("overall") or {}
    sub = "外形尺寸 %s × %s × %s mm" % (fmt_n(o.get("length")), fmt_n(o.get("width")), fmt_n(o.get("height")))
    if spec.get("wall"):
        sub += "  ·  壁厚 %s mm" % fmt_n(spec.get("wall"))
    if spec.get("color"):
        sub += "  ·  " + str(spec.get("color"))
    s.text(SHEET_W - M, 54, sub, size=15, color="#3c4a61", anchor="end")
    pill = spec.get("sheetPill") or "AI 生成 · 待人工确认"
    pw = est_text_w(pill, 13.5) + 24
    s.rect(SHEET_W - M - pw, 66, pw, 26, fill="#fff4e0", stroke="#e8b86a", width=1, rx=13)
    s.text(SHEET_W - M - pw / 2, 79.5, pill, size=13.5, color="#9a5a0a", bold=True, anchor="middle")
    s.line(M, 102, SHEET_W - M, 102, color="#d3dae5", width=1.2)

    tiles = [
        (VIEWS[0], M, TILE_Y0),
        (VIEWS[1], M + SHEET_TW + TILE_GAP, TILE_Y0),
        (VIEWS[2], M, TILE_Y0 + SHEET_TH + TILE_GAP),
        (VIEWS[3], M + SHEET_TW + TILE_GAP, TILE_Y0 + SHEET_TH + TILE_GAP),
    ]
    pcb = spec.get("pcb") if isinstance(spec.get("pcb"), dict) and float((spec.get("pcb") or {}).get("length") or 0) > 0 else None
    callouts = spec.get("callouts") if isinstance(spec.get("callouts"), list) else []
    centers = spec.get("centers") if isinstance(spec.get("centers"), list) else []
    bbox = meta.get("bbox") or [0, 0, 0]

    for vdef, tx, ty in tiles:
        key = vdef["key"]
        umin, umax, vmin, vmax, has_proj = _view_extent(key, meta, proj.get(key))
        span_u = max(umax - umin, 1e-6)
        span_v = max(vmax - vmin, 1e-6)
        s = s  # noqa: PLW0127
        sc = min((SHEET_TW - PAD["l"] - PAD["r"]) / span_u, (SHEET_TH - PAD["t"] - PAD["b"]) / span_v)
        uc, vc = (umin + umax) / 2, (vmin + vmax) / 2

        def px(u, tx=tx, uc=uc, sc=sc):
            return tx + SHEET_TW / 2 + (u - uc) * sc

        def py(v, ty=ty, vc=vc, sc=sc):
            return ty + SHEET_TH / 2 - (v - vc) * sc

        # 底板
        s.rect(tx, ty, SHEET_TW, SHEET_TH, fill="#ffffff", stroke="#cbd3e0", width=1.5, rx=12)
        # 视图线框
        vp = proj.get(key) or {}
        hid = vp.get("hidden") or []
        vis = vp.get("visible") or []
        if has_proj:
            for poly in hid[:220]:
                if len(poly) >= 2:
                    s.polyline([(px(p[0]), py(p[1])) for p in poly], color="#8b98ad", width=0.9, dash="6,4")
            for poly in vis[:220]:
                if len(poly) >= 2:
                    s.polyline([(px(p[0]), py(p[1])) for p in poly], color="#1f2c40", width=1.5)

        # 视图标题
        s.rect(tx + 12, ty + 10, 146, 28, fill="#f1f4f9", stroke="#d5dce8", width=1, rx=8)
        s.text(tx + 22, ty + 24.5, vdef["title"], size=15, color="#2a3a52", bold=True)

        def dim_bottom(u1, u2, v_edge, text):
            x1, x2, y_e = px(u1), px(u2), py(v_edge)
            y_d = y_e + 36
            s.line(x1, y_e + 3, x1, y_d + 5, color="#8a97ac", width=1)
            s.line(x2, y_e + 3, x2, y_d + 5, color="#8a97ac", width=1)
            s.arrow(x1, y_d, x2, y_d)
            s.tag(text, (x1 + x2) / 2, y_d - 1, size=13, color="#1f2c40", bg="#ffffff")

        def dim_right(v1, v2, u_edge, text):
            y1, y2, x_e = py(v1), py(v2), px(u_edge)
            x_d = x_e + 36
            s.line(x_e + 3, y1, x_d + 5, y1, color="#8a97ac", width=1)
            s.line(x_e + 3, y2, x_d + 5, y2, color="#8a97ac", width=1)
            s.arrow(x_d, y1, x_d, y2)
            my = (y1 + y2) / 2
            w_txt = est_text_w(text, 13) + 10
            s.add('<g transform="translate(%.2f,%.2f) rotate(-90)">' % (x_d, my))
            s.rect(-w_txt / 2, -9, w_txt, 18, fill="#ffffff", stroke="none", width=0)
            s.text(0, 0.5, text, size=13, color="#1f2c40", anchor="middle")
            s.add("</g>")

        def callout(cu, cv, text, dx, dy):
            x, y = px(cu), py(cv)
            try:
                du, dv = float(dx), float(dy)
                if not (math.isfinite(du) and math.isfinite(dv)):
                    du, dv = 14.0, 12.0
            except (TypeError, ValueError):
                du, dv = 14.0, 12.0
            lx, ly = px(cu + du), py(cv + dv)
            s.line(x, y, lx, ly, color="#d97706", width=1.3)
            s.circle(x, y, 3.2, fill="#d97706")
            w = est_text_w(text, 12.5) + 10
            h = 21
            bx = max(tx + 4, min(tx + SHEET_TW - w - 4, lx - w / 2))
            by = max(ty + 42, min(ty + SHEET_TH - h - 4, ly - h / 2))
            s.rect(bx, by, w, h, fill="#fffaf0", stroke="#e6b26a", width=1, rx=5, opacity=0.96)
            s.text(bx + 5, by + h / 2 + 0.5, text, size=12.5, color="#8a4b0a")

        def pcb_top_overlay():
            ox, oy, lp, wp_ = float(pcb.get("offset_x") or 0), float(pcb.get("offset_y") or 0), float(pcb["length"]), float(pcb["width"])
            x1, x2 = px(ox - lp / 2), px(ox + lp / 2)
            y1, y2 = py(oy + wp_ / 2), py(oy - wp_ / 2)
            s.rect(x1, y1, x2 - x1, y2 - y1, fill="#c0392b", stroke="#c0392b", width=1.6, dash="7,4", opacity=0.07)
            for hh in (pcb.get("mounting_holes") or []):
                if not isinstance(hh, dict):
                    continue
                try:
                    rr = max(3.2, float(hh.get("d") or 3.2) / 2 * sc)
                    s.circle(px(ox + float(hh.get("x") or 0)), py(oy + float(hh.get("y") or 0)), rr,
                             fill="#c0392b", stroke="#c0392b", width=1.2, dash="3,3", opacity=0.28)
                except (TypeError, ValueError):
                    pass
            for cn in (pcb.get("connectors") or []):
                if not isinstance(cn, dict):
                    continue
                pos = float(cn.get("pos") or 0)
                edge = str(cn.get("edge") or "").strip().upper()
                if edge == "+X":
                    gx, gy = ox + lp / 2, oy + pos
                elif edge == "-X":
                    gx, gy = ox - lp / 2, oy + pos
                elif edge == "+Y":
                    gx, gy = ox + pos, oy + wp_ / 2
                else:
                    gx, gy = ox + pos, oy - wp_ / 2
                gxp, gyp = px(gx), py(gy)
                s.circle(gxp, gyp, 4.2, fill="#c0392b")
                lab = (str(cn.get("name") or "接口")) + ((" " + fmt_n(cn.get("w")) + "×" + fmt_n(cn.get("h"))) if cn.get("w") else "")
                lw = est_text_w(lab, 11.5) + 8
                lx = max(tx + lw / 2 + 4, min(tx + SHEET_TW - lw / 2 - 4, gxp))
                ly = max(ty + 48, min(ty + SHEET_TH - 14, gyp + (-17 if edge == "+Y" else 17)))
                s.tag(lab, lx, ly, size=11.5, color="#a93226", bg="#fff5f3")
            s.tag("PCB %s × %s × %s" % (fmt_n(lp), fmt_n(wp_), fmt_n(pcb.get("thickness") or 1.6)),
                  max(tx + est_text_w("PCB 000 × 000 × 0", 12) / 2 + 10, min(tx + SHEET_TW - 120, (x1 + x2) / 2)),
                  max(ty + 48, y1 - 13), size=12, color="#a93226", bg="#fff5f3")

        def pcb_height_line():
            zb = pcb.get("z_bottom")
            if zb is None:
                return
            try:
                zb = float(zb)
            except (TypeError, ValueError):
                return
            y = py(zb)
            xa, xb = px(umin) + 2, px(umax) - 2
            s.line(xa, y, xb, y, color="#c0392b", width=1.5, dash="10,5,2,5")
            lab = "PCB 底面 z=" + fmt_n(zb)
            lw = est_text_w(lab, 11.5) + 10
            s.tag(lab, min(xb - lw / 2, max(xa + lw / 2, (xa + xb) / 2)), max(ty + 48, y - 12), size=11.5, color="#a93226", bg="#fff5f3")

        # 中心线
        for ct in centers:
            if not isinstance(ct, dict) or ct.get("view") != key:
                continue
            try:
                x, y = px(float(ct.get("u"))), py(float(ct.get("v")))
                dd = float(ct.get("d") or 0)
            except (TypeError, ValueError):
                continue
            if not (tx + 4 <= x <= tx + SHEET_TW - 4 and ty + 4 <= y <= ty + SHEET_TH - 4):
                continue
            ext = min(max(3.5, dd / 2 * sc) + 5, 46)
            s.line(x - ext, y, x + ext, y, color="#3c506e", width=1, dash="7,3,1.5,3")
            s.line(x, y - ext, x, y + ext, color="#3c506e", width=1, dash="7,3,1.5,3")

        for co in callouts:
            if isinstance(co, dict) and co.get("view") == key and co.get("text"):
                try:
                    callout(float(co.get("u") or 0), float(co.get("v") or 0), str(co.get("text")), co.get("dx"), co.get("dy"))
                except (TypeError, ValueError):
                    pass

        if key == "front":
            dim_bottom(umin, umax, vmin, "长 %s mm" % fmt_n(umax - umin))
            dim_right(vmin, vmax, umax, "高 %s mm" % fmt_n(vmax - vmin))
            if pcb:
                pcb_height_line()
        elif key == "top":
            dim_bottom(umin, umax, vmin, "长 %s mm" % fmt_n(umax - umin))
            dim_right(vmin, vmax, umax, "宽 %s mm" % fmt_n(vmax - vmin))
            if pcb:
                pcb_top_overlay()
        elif key == "right":
            dim_bottom(umin, umax, vmin, "宽 %s mm" % fmt_n(umax - umin))
            dim_right(vmin, vmax, umax, "高 %s mm" % fmt_n(vmax - vmin))
            if pcb:
                pcb_height_line()
        else:
            s.tag("%s × %s × %s mm" % (fmt_n(bbox[0]), fmt_n(bbox[1]), fmt_n(bbox[2])),
                  tx + SHEET_TW / 2, ty + SHEET_TH - 22, size=13.5, color="#2a3a52", bg="#f1f4f9")

    # ── 底部：PCB 摘要 + 设计说明 ──
    tiles_bottom = TILE_Y0 + 2 * SHEET_TH + TILE_GAP
    s.line(M, tiles_bottom + 14, SHEET_W - M, tiles_bottom + 14, color="#d3dae5", width=1.2)
    lines = []
    if pcb:
        hs = pcb.get("mounting_holes") or []
        s0 = "PCB 尺寸图：%s × %s × %s mm" % (fmt_n(pcb.get("length")), fmt_n(pcb.get("width")), fmt_n(pcb.get("thickness") or 1.6))
        if hs:
            s0 += "，%d × Ø%s 安装孔" % (len(hs), fmt_n((hs[0] or {}).get("d") or 3.2))
        if pcb.get("z_bottom") is not None:
            s0 += "，底面距外壳内底 %s mm" % fmt_n(pcb.get("z_bottom"))
        if float(pcb.get("offset_x") or 0) or float(pcb.get("offset_y") or 0):
            s0 += "，相对外壳中心偏移 (%s, %s)" % (fmt_n(pcb.get("offset_x") or 0), fmt_n(pcb.get("offset_y") or 0))
        if pcb.get("connectors"):
            s0 += "，接口：" + "、".join("%s(%s)" % ((x or {}).get("name", ""), (x or {}).get("edge", "")) for x in pcb["connectors"])
        lines.append(s0)
    for n in (spec.get("notes") if isinstance(spec.get("notes"), list) else []):
        lines.append("· " + str(n))

    # ── 右下角标题栏 ──
    tb_w = 300
    tb_x = SHEET_W - M - tb_w
    tb_y = tiles_bottom + 22
    rows = [
        [("产品", name, 44, 256)],
        [("图号", doc_no, 44, 152), ("单位", "mm", 36, 68)],
        [("投影法", "第三角投影", 52, 148), ("一般公差", "±0.1 mm", 36, 64)],
    ]
    row_h = [28, 26, 26]
    tb_h = sum(row_h)
    s.rect(tb_x, tb_y, tb_w, tb_h, fill="#ffffff", stroke="#9aa7bb", width=1)
    yy0 = tb_y
    for r, row in enumerate(rows):
        rh = row_h[r]
        mid = yy0 + rh / 2 + 0.5
        if r > 0:
            s.line(tb_x, yy0, tb_x + tb_w, yy0, color="#c9d1de", width=1)
        xx = tb_x
        for (label, value, lw, vw) in row:
            s.line(xx + lw, yy0, xx + lw, yy0 + rh, color="#c9d1de", width=1)
            if not (xx + lw + vw >= tb_x + tb_w - 0.5):
                s.line(xx + lw + vw, yy0, xx + lw + vw, yy0 + rh, color="#c9d1de", width=1)
            s.text(xx + lw / 2, mid, label, size=11, color="#7a879b", anchor="middle")
            s.text(xx + lw + 6, mid, _truncate(value, 12, vw - 12), size=12, color="#233046", bold=True)
            xx += lw + vw
        yy0 += rh

    ly = tiles_bottom + 38
    max_w = tb_x - 16 - M
    for ln in lines[:5]:
        col = "#3a4a63" if ln.startswith("·") else "#8f2d20"
        s.text(M, ly, _truncate(ln, 14.5, max_w), size=14.5, color=col)
        ly += 24
    return s.render(), name
