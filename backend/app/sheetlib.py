# -*- coding: utf-8 -*-
"""钣金建模工具箱（build123d 代数模式）

单位 mm，坐标系 Z 轴向上，XY 居中，底面 Z=0。
所有 3D 函数返回 build123d 实体；展开图函数 `sheet_box_flat()` 返回 dict
{"outline": 轮廓边, "bend": 折弯线, "holes": 底板孔}，供脚本赋值给变量 `flat`，
执行器会自动导出 DXF（OUTLINE / BEND / HOLES 图层）与 SVG 预览。

折弯约定：
  bend_r  内圆角半径（默认 = 板厚 t），外圆角 = bend_r + t
  k_factor  中性层系数，冷轧钢板/不锈钢 0.40，铝 0.42，铜 0.44
  折弯补偿 BA = (π/2) × (bend_r + k_factor × t)
"""
import math
from functools import reduce

from build123d import (
    Align, Axis, Box, Compound, Cylinder, Edge, GeomType, Pos, Rot,
    fillet, chamfer,
)

__all__ = [
    "bend_allowance", "bend_deduction", "sheet_box", "sheet_box_flat",
    "sheet_lid", "bend_bracket", "u_bracket", "flat_blank", "slot_cutter",
]


def _union(shapes):
    shapes = [s for s in shapes if s is not None]
    if not shapes:
        raise ValueError("没有可合并的实体")
    return reduce(lambda a, b: a + b, shapes)


def bend_allowance(bend_r, t, k_factor=0.4, angle=90.0):
    """折弯补偿（展平长度）BA = rad(angle) × (R + K×t)"""
    return math.radians(float(angle)) * (float(bend_r) + float(k_factor) * float(t))


def bend_deduction(bend_r, t, k_factor=0.4):
    """90° 折弯扣除 BD = 2×(R+t) − BA"""
    return 2.0 * (float(bend_r) + float(t)) - bend_allowance(bend_r, t, k_factor, 90.0)


def _valid_r(bend_r, t):
    r = float(t) if bend_r is None else float(bend_r)
    return max(r, 0.2)


def slot_cutter(width, length, depth):
    """长圆孔刀体：长轴沿 X、总长 length、宽 width、沿 Z 贯穿 depth，中心在原点。"""
    w, l, d = float(width), float(length), float(depth)
    if min(w, l, d) <= 0 or l < w:
        raise ValueError("slot_cutter: 尺寸不合理（需 length ≥ width > 0）")
    body = Box(l - w, w, d)
    c1 = Cylinder(w / 2, d).rotate(Axis.X, 90).translate(((l - w) / 2, 0, 0))
    c2 = Cylinder(w / 2, d).rotate(Axis.X, 90).translate((-(l - w) / 2, 0, 0))
    return body + c1 + c2


def sheet_box(length, width, height, t=1.5, bend_r=None, corner_r=0.0):
    """开口钣金盒体（底板 + 四周折弯立壁，折弯处带内外圆角）。

    length/width/height: 外形尺寸（X/Y/Z），底面 Z=0，XY 居中，顶部开口
    t: 板厚；bend_r: 内折弯半径（默认 = t）；corner_r: 竖直棱圆角（默认尖角，模拟焊接/角码）
    折弯圆角 = 内 R(bend_r) / 外 R(bend_r + t)；半径过大放不下时自动跳过圆角。
    """
    L, W, H, t = float(length), float(width), float(height), float(t)
    if min(L, W, H) <= 0 or t <= 0:
        raise ValueError("sheet_box: 尺寸必须大于 0")
    if min(L, W) <= 2 * t + 0.2 or H <= t + 0.2:
        raise ValueError("sheet_box: 板厚太大或高度太低")
    R = _valid_r(bend_r, t)
    outer = Box(L, W, H, align=(Align.CENTER, Align.CENTER, Align.MIN))
    if corner_r and corner_r > 0.05:
        rr = min(float(corner_r), min(L, W) / 2 - 0.05)
        outer = fillet(outer.edges().filter_by(Axis.Z), rr)
    cavity = Box(L - 2 * t, W - 2 * t, H - t + 1.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
    cavity = cavity.translate((0, 0, t))
    part = outer - cavity

    # 折弯圆角：内 R / 外 R+t，按位置精确选边
    max_r = min(H - t, (min(L, W) - 2 * t) / 2.0) * 0.42
    if R <= max_r and R + t <= max_r * 1.2:
        try:
            inner_edges, outer_edges = [], []
            for e in part.edges():
                try:
                    if e.geom_type != GeomType.LINE:
                        continue
                    c = e.center()
                except Exception:  # noqa: BLE001
                    continue
                cx, cy, cz = c.X, c.Y, c.Z
                if abs(cz - t) < 0.02:
                    if (abs(abs(cy) - (W / 2 - t)) < 0.02 and abs(cx) < 0.02) or \
                       (abs(abs(cx) - (L / 2 - t)) < 0.02 and abs(cy) < 0.02):
                        inner_edges.append(e)
                if abs(cz) < 0.02:
                    if (abs(abs(cy) - W / 2) < 0.02 and abs(cx) < 0.02) or \
                       (abs(abs(cx) - L / 2) < 0.02 and abs(cy) < 0.02):
                        outer_edges.append(e)
            if len(inner_edges) == 4 and len(outer_edges) == 4:
                try:
                    part = fillet(inner_edges, R)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    part = fillet(outer_edges, R + t)
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass
    return part


def _rect_ring(x0, y0, x1, y1):
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return Compound(children=[
        Edge.make_line(pts[i], pts[(i + 1) % 4]) for i in range(4)
    ])


def _seg(p, q):
    return Edge.make_line((float(p[0]), float(p[1]), 0.0), (float(q[0]), float(q[1]), 0.0))


def flat_blank(outline_pts, bend_segments=(), holes=()):
    """通用展开图：outline_pts 闭合折线顶点（逆时针），bend_segments=[((x1,y1),(x2,y2)),...]，
    holes=[("round", d, x, y) | ("rect", w, h, x, y) | ("slot", w, l, x, y), ...]。
    返回 dict {"outline", "bend", "holes"}（XY 平面内的 Edge 组合），可直接赋给 flat。
    """
    n = len(outline_pts)
    outline = Compound(children=[_seg(outline_pts[i], outline_pts[(i + 1) % n]) for i in range(n)])
    bends = Compound(children=[_seg(a, b) for a, b in bend_segments]) if bend_segments else None
    hole_edges = []
    for h in holes or ():
        kind = h[0]
        if kind == "round":
            _, d, x, y = h
            hole_edges.append(Pos(float(x), float(y), 0) * Edge.make_circle(float(d) / 2.0))
        elif kind == "rect":
            _, w, hh, x, y = h
            x, y, w, hh = float(x), float(y), float(w) / 2.0, float(hh) / 2.0
            hole_edges += [_seg((x - w, y - hh), (x + w, y - hh)), _seg((x + w, y - hh), (x + w, y + hh)),
                           _seg((x + w, y + hh), (x - w, y + hh)), _seg((x - w, y + hh), (x - w, y - hh))]
        elif kind == "slot":
            w, l, x, y = h[1], h[2], h[3], h[4]
            orient = str(h[5]).lower() if len(h) > 5 else "x"
            x, y, w, l = float(x), float(y), float(w), float(l)
            a = (l - w) / 2.0
            r = w / 2.0
            if orient == "y":
                # 长轴沿 Y：整体旋转 90°
                hole_edges.append(Pos(x, y - a, 0) * Edge.make_circle(r))
                hole_edges.append(Pos(x, y + a, 0) * Edge.make_circle(r))
                hole_edges += [_seg((x + r, y - a), (x + r, y + a)), _seg((x - r, y - a), (x - r, y + a))]
            else:
                hole_edges.append(Pos(x - a, y, 0) * Edge.make_circle(r))
                hole_edges.append(Pos(x + a, y, 0) * Edge.make_circle(r))
                hole_edges += [_seg((x - a, y + r), (x + a, y + r)), _seg((x - a, y - r), (x + a, y - r))]
    holes_c = Compound(children=hole_edges) if hole_edges else None
    return {"outline": outline, "bend": bends, "holes": holes_c}


def sheet_box_flat(length, width, height, t=1.5, bend_r=None, k_factor=0.4,
                   holes=None, return_dict=False):
    """开口钣金盒体的展开图（十字形毛坯 + 4 条折弯线）。

    展开尺寸：底板区 = (L-2(R+t)) × (W-2(R+t))；四边折弯翼板长 = BA + H - (R+t)，
    其中 BA = (π/2)(R + K·t)。四角不保留（角部切口/焊接角）。
    holes: 底板上的孔 [("round", d, x, y) | ("rect", w, h, x, y) | ("slot", w, l, x, y[, "x"|"y"]), ...]，
           也可写成 dict {"round": [(d, x, y), ...], "rect": [(w, h, x, y), ...], "slot": [(w, l, x, y[, orient]), ...]}；
           坐标与零件坐标系一致（XY 居中）。立壁上的孔/槽不展开。
    return_dict=False 时直接返回展开图 dict（赋给 flat）；True 时同时返回 (flat, 信息)。
    """
    L, W, H, t = float(length), float(width), float(height), float(t)
    R = _valid_r(bend_r, t)
    K = float(k_factor)
    half = R + t
    lb, wb = L - 2 * half, W - 2 * half
    if lb <= 1 or wb <= 1:
        raise ValueError("sheet_box_flat: 板厚/折弯半径过大，无法展开")
    flap = bend_allowance(R, t, K, 90.0) + H - half
    if flap <= 0:
        raise ValueError("sheet_box_flat: 高度不足，无法展开")
    ax, ay = lb / 2.0, wb / 2.0
    pts = [
        (-ax, -ay - flap), (ax, -ay - flap), (ax, -ay),
        (ax + flap, -ay), (ax + flap, ay), (ax, ay),
        (ax, ay + flap), (-ax, ay + flap), (-ax, ay),
        (-ax - flap, ay), (-ax - flap, -ay), (-ax, -ay),
    ]
    bends = [
        ((-ax, -ay), (ax, -ay)), ((ax, -ay), (ax, ay)),
        ((ax, ay), (-ax, ay)), ((-ax, ay), (-ax, -ay)),
    ]
    hole_list = []
    if isinstance(holes, dict):
        for item in holes.get("round", ()) or ():
            hole_list.append(("round",) + tuple(item))
        for item in holes.get("rect", ()) or ():
            hole_list.append(("rect",) + tuple(item))
        for item in holes.get("slot", ()) or ():
            hole_list.append(("slot",) + tuple(item))
    elif holes:
        hole_list = list(holes)
    d = flat_blank(pts, bends, hole_list)
    info = {"flat_length": round(lb + 2 * flap, 2), "flat_width": round(wb + 2 * flap, 2),
            "bend_allowance": round(bend_allowance(R, t, K, 90.0), 3),
            "bend_deduction": round(bend_deduction(R, t, K), 3),
            "base_l": round(lb, 2), "base_w": round(wb, 2), "flap": round(flap, 2),
            "bend_r_inner": R, "k_factor": K}
    return (d, info) if return_dict else d


def sheet_lid(length, width, t=1.5, corner_r=3.0, holes=None):
    """钣金盖板：圆角矩形平板 + 孔。holes=[(d, x, y), ...] 圆孔或 [("slot", w, l, x, y)]。"""
    L, W, t = float(length), float(width), float(t)
    if min(L, W, t) <= 0:
        raise ValueError("sheet_lid: 尺寸必须大于 0")
    part = Box(L, W, t, align=(Align.CENTER, Align.CENTER, Align.MIN))
    if corner_r and corner_r > 0.05:
        rr = min(float(corner_r), min(L, W) / 2 - 0.05)
        part = fillet(part.edges().filter_by(Axis.Z), rr)
    cutters = []
    for h in holes or ():
        if isinstance(h, (tuple, list)) and len(h) == 3 and not isinstance(h[0], str):
            d, x, y = h
            cutters.append(Cylinder(float(d) / 2, t + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((float(x), float(y), -1)))
        elif isinstance(h, (tuple, list)) and h and h[0] in ("round", "rect", "slot"):
            kind = h[0]
            if kind == "round":
                _, d, x, y = h
                cutters.append(Cylinder(float(d) / 2, t + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((float(x), float(y), -1)))
            elif kind == "rect":
                _, w, hh, x, y = h
                cutters.append(Box(float(w), float(hh), t + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((float(x), float(y), -1)))
            else:
                _, w, l, x, y = h
                cutters.append(slot_cutter(w, l, t + 2).translate((float(x), float(y), t / 2)))
    if cutters:
        part = part - _union(cutters)
    return part


def bend_bracket(length, depth, height, t=2.0, bend_r=None, base_holes=None, wall_holes=None):
    """L 形折弯钣金件：底板（X 长 × Y 深）+ 在 +Y 边向上折弯的立壁（总高 height）。

    base_holes: [(d, x, y)] 底板通孔（零件坐标）；wall_holes: [(d, x, z)] 立壁通孔（立壁中面 y=depth/2-t/2）。
    折弯处：内 R(bend_r) / 外 R(bend_r+t)；定位孔离折弯线应 ≥ 2t + R。
    """
    L, D, H, t = float(length), float(depth), float(height), float(t)
    if min(L, D, H) <= 0 or t <= 0 or D <= t or H <= t:
        raise ValueError("bend_bracket: 尺寸必须大于 0")
    R = _valid_r(bend_r, t)
    base = Box(L, D, t, align=(Align.CENTER, Align.CENTER, Align.MIN))
    wall = Box(L, t, H, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, D / 2 - t / 2, 0))
    part = base + wall
    if R <= min(D - t, H - t) * 0.42:
        try:
            inner, outer = [], []
            for e in part.edges():
                try:
                    if e.geom_type != GeomType.LINE:
                        continue
                    c = e.center()
                except Exception:  # noqa: BLE001
                    continue
                if abs(c.X) > 0.02 or abs(c.Y) > D / 2 + 0.02:
                    continue
                if abs(c.Z - t) < 0.02 and abs(c.Y - (D / 2 - t)) < 0.02:
                    inner.append(e)
                if abs(c.Z) < 0.02 and abs(c.Y - D / 2) < 0.02:
                    outer.append(e)
            # 每条折弯线只取贯穿全长的那一条（L 方向）
            inner = [e for e in inner if abs(e.bounding_box().size.X - L) < 0.1]
            outer = [e for e in outer if abs(e.bounding_box().size.X - L) < 0.1]
            if inner:
                try:
                    part = fillet(inner, R)
                except Exception:  # noqa: BLE001
                    pass
            if outer:
                try:
                    part = fillet(outer, R + t)
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass
    cutters = []
    for h in base_holes or ():
        d, x, y = h
        cutters.append(Cylinder(float(d) / 2, t + 4, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((float(x), float(y), -1)))
    for h in wall_holes or ():
        d, x, z = h
        c = Cylinder(float(d) / 2, t + 4).rotate(Axis.X, 90).translate((float(x), D / 2 - t / 2, float(z)))
        cutters.append(c)
    if cutters:
        part = part - _union(cutters)
    return part


def u_bracket(length, depth, height, t=2.0, bend_r=None, base_holes=None, wall_holes=None):
    """U 形折弯件：底板 + 两侧（±Y 边）向上折弯立壁，总高 height。

    base_holes: [(d, x, y)]；wall_holes: [("+Y"|"-Y", d, x, z)] 可选，默认两面都开 -> [(d, x, z)] 表示对称两面。
    """
    L, D, H, t = float(length), float(depth), float(height), float(t)
    if min(L, D, H) <= 0 or D <= 2 * t or H <= t:
        raise ValueError("u_bracket: 尺寸不合理")
    R = _valid_r(bend_r, t)
    base = Box(L, D, t, align=(Align.CENTER, Align.CENTER, Align.MIN))
    w1 = Box(L, t, H, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, D / 2 - t / 2, 0))
    w2 = Box(L, t, H, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, -D / 2 + t / 2, 0))
    part = base + w1 + w2
    if R <= min(D / 2 - t, H - t) * 0.42:
        try:
            inner, outer = [], []
            for e in part.edges():
                try:
                    if e.geom_type != GeomType.LINE:
                        continue
                    c = e.center()
                except Exception:  # noqa: BLE001
                    continue
                if abs(c.X) > 0.02:
                    continue
                if abs(e.bounding_box().size.X - L) > 0.1:
                    continue
                if abs(c.Z - t) < 0.02 and abs(abs(c.Y) - (D / 2 - t)) < 0.02:
                    inner.append(e)
                if abs(c.Z) < 0.02 and abs(abs(c.Y) - D / 2) < 0.02:
                    outer.append(e)
            if inner:
                try:
                    part = fillet(inner, R)
                except Exception:  # noqa: BLE001
                    pass
            if outer:
                try:
                    part = fillet(outer, R + t)
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass
    cutters = []
    for h in base_holes or ():
        d, x, y = h
        cutters.append(Cylinder(float(d) / 2, t + 4, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((float(x), float(y), -1)))
    for h in wall_holes or ():
        if len(h) == 4:
            side, d, x, z = h
            ys = [(D / 2 - t / 2) if side == "+Y" else -(D / 2 - t / 2)]
        else:
            d, x, z = h
            ys = [D / 2 - t / 2, -(D / 2 - t / 2)]
        for y in ys:
            cutters.append(Cylinder(float(d) / 2, t + 4).rotate(Axis.X, 90).translate((float(x), y, float(z))))
    if cutters:
        part = part - _union(cutters)
    return part
