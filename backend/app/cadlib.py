# -*- coding: utf-8 -*-
"""塑胶外壳建模工具箱（build123d 代数模式）

AI 生成的脚本可以直接 `from cadlib import *` 使用这里的函数。
所有尺寸单位为 mm，坐标系：Z 轴向上，XY 居中，零件底面在 Z=0。
所有函数返回 build123d 实体（Part / Compound），可以直接用 `+` `-` 组合。
"""
import math
from functools import reduce

from build123d import (
    Align, Axis, Box, Compound, Cylinder, Pos, Rot, Vector,
    fillet, chamfer,
)

__all__ = [
    "rounded_box", "shell", "lid", "closed_enclosure",
    "boss", "corner_bosses", "standoffs", "rib", "ribs",
    "vent_grille", "rect_cutout", "round_cutout", "panel_cutouts",
    "cylinder_params", "delete_faces", "remove_features",
]


def _union(shapes):
    shapes = [s for s in shapes if s is not None]
    if not shapes:
        raise ValueError("没有可合并的实体")
    return reduce(lambda a, b: a + b, shapes)


def _clamp_r(length, width, r):
    r = float(r)
    if r <= 0:
        return 0.0
    return min(r, min(length, width) / 2 - 0.01)


def rounded_box(length, width, height, corner_r=5.0, z0=0.0):
    """圆角长方体：竖直棱（Z 方向）倒圆角 corner_r；底面在 z0。"""
    length, width, height = float(length), float(width), float(height)
    if min(length, width, height) <= 0:
        raise ValueError("rounded_box: 尺寸必须大于 0")
    part = Box(length, width, height, align=(Align.CENTER, Align.CENTER, Align.MIN))
    r = _clamp_r(length, width, corner_r)
    if r > 0.05:
        part = fillet(part.edges().filter_by(Axis.Z), r)
    if z0:
        part = part.translate((0, 0, float(z0)))
    return part


def shell(length, width, height, wall=2.0, corner_r=5.0, floor=None, top=True):
    """圆角外壳（顶部开口的空心盒）。

    length/width/height: 外形尺寸
    wall: 侧壁厚；floor: 底厚（默认与壁厚相同）
    corner_r: 外侧竖直圆角半径；顶部开口
    """
    length, width, height, wall = float(length), float(width), float(height), float(wall)
    floor = wall if floor is None else float(floor)
    if wall <= 0 or floor <= 0 or height <= floor or min(length, width) <= 2 * wall:
        raise ValueError("shell: 壁厚/底厚/高度不合理")
    outer = rounded_box(length, width, height, corner_r)
    r_out = _clamp_r(length, width, corner_r)
    r_in = max(r_out - wall, 0.3) if r_out > 0 else 0.0
    cav_h = height - floor + 1.0
    cavity = rounded_box(length - 2 * wall, width - 2 * wall, cav_h, r_in, z0=floor)
    return outer - cavity


def lid(length, width, wall=2.0, corner_r=5.0, lip=1.5, lip_height=1.5,
        clearance=0.25, shell_wall=2.0):
    """带止口的顶盖（单独零件，底面在 Z=0，总高 = lip_height + wall）。

    下面 lip_height 高、厚 lip 的部分是止口（插入外壳内腔），上面是 wall 厚的顶板。
    与开口外壳配合时：把盖子整体抬高 (外壳高度 - lip_height) 即可，见 closed_enclosure()。
    length/width/corner_r 与外壳外形一致；shell_wall 是外壳的壁厚（用来定止口尺寸）。
    """
    length, width, wall = float(length), float(width), float(wall)
    corner_r, lip, lip_height = float(corner_r), float(lip), float(lip_height)
    shell_wall, clearance = float(shell_wall), float(clearance)
    if wall <= 0 or min(length, width) <= 2 * wall:
        raise ValueError("lid: 尺寸/壁厚不合理")
    plate = rounded_box(length, width, wall, corner_r, z0=lip_height)
    if lip > 0 and lip_height > 0:
        lw = length - 2 * shell_wall - 2 * clearance
        ww = width - 2 * shell_wall - 2 * clearance
        if lw <= 2 * lip or ww <= 2 * lip:
            raise ValueError("lid: 止口尺寸过大")
        r_lip = max(_clamp_r(length, width, corner_r) - shell_wall - clearance, 0.3)
        # 止口向上多伸 0.5mm 嵌入顶板，保证布尔合并可靠
        lip_outer = rounded_box(lw, ww, lip_height + 0.5, r_lip)
        lip_inner = rounded_box(lw - 2 * lip, ww - 2 * lip, lip_height + 1.5, max(r_lip - lip, 0.2), z0=-1.0)
        ring = lip_outer - lip_inner
        plate = plate + ring
    return plate


def closed_enclosure(length, width, height, wall=2.0, corner_r=5.0, lip=1.5,
                     lip_height=1.5, clearance=0.25, gap=0.0):
    """外壳 + 顶盖合在一起的闭合外壳（单个结果）。

    gap=0 时顶盖与外壳口沿贴合融合成一个实体；gap>0 时盖子悬空 gap 毫米（两个实体）。
    """
    length, width, height, wall = float(length), float(width), float(height), float(wall)
    s = shell(length, width, height, wall=wall, corner_r=corner_r)
    l = lid(length, width, wall=wall, corner_r=corner_r, lip=lip,
            lip_height=lip_height, clearance=clearance, shell_wall=wall)
    z = height - lip_height + gap
    l = l.translate((0, 0, z))
    if gap <= 0:
        return s + l
    return Compound(children=[s, l])


def boss(x, y, height, hole_d=2.5, boss_d=6.5, z0=0.0, through=False):
    """螺丝柱：外径 boss_d、高 height 的圆柱，同轴中心孔 hole_d。

    (x, y) 为柱中心；默认是自攻螺丝盲孔（孔底留 0.6mm 不钻穿），through=True 为通孔。
    用 + 与外壳合并即可。
    """
    height, hole_d, boss_d = float(height), float(hole_d), float(boss_d)
    if height <= 0 or boss_d <= 0:
        raise ValueError("boss: 尺寸必须大于 0")
    if hole_d >= boss_d:
        raise ValueError("boss: hole_d 必须小于 boss_d")
    b = Cylinder(boss_d / 2, height, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, z0))
    if hole_d > 0:
        if through:
            h = Cylinder(hole_d / 2, height + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, z0 - 1))
        else:
            depth = max(height - 0.6, 1.0)
            h = Cylinder(hole_d / 2, depth + 1, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, z0 + height - depth))
        b = b - h
    return b


def corner_bosses(length, width, height, margin=8.0, hole_d=2.5, boss_d=6.5,
                  z0=0.0, through=False):
    """四角螺丝柱：柱心位于距外形边 margin 的内角。"""
    length, width = float(length), float(width)
    pts = [
        (-(length / 2 - margin), -(width / 2 - margin)),
        (-(length / 2 - margin), +(width / 2 - margin)),
        (+(length / 2 - margin), -(width / 2 - margin)),
        (+(length / 2 - margin), +(width / 2 - margin)),
    ]
    return standoffs(pts, height, hole_d=hole_d, od=boss_d, z0=z0, through=through)


def standoffs(points, height, hole_d=2.5, od=6.5, z0=0.0, through=False):
    """一组圆柱柱/PCB 支撑柱，points=[(x, y), ...]。"""
    return _union([boss(x, y, height, hole_d=hole_d, boss_d=od, z0=z0, through=through) for x, y in points])


def rib(length, height, thickness=1.0, z0=0.0):
    """加强筋：沿 X 方向长 length、Y 方向厚 thickness、高 height 的薄板，中心在原点。"""
    length, height, thickness = float(length), float(height), float(thickness)
    if min(length, height, thickness) <= 0:
        raise ValueError("rib: 尺寸必须大于 0")
    return Box(length, thickness, height, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, z0))


def ribs(length, width, height, thickness=1.0, z0=0.0, nx=0, ny=0):
    """内腔底部纵横加强筋：nx 条沿 Y 方向（横向分布），ny 条沿 X 方向（纵向分布）。

    length/width 为筋板跨度（一般取内腔尺寸）；返回居中的网格状筋板。
    """
    shapes = []
    for i in range(nx):
        x = -length / 2 + length * (i + 1) / (nx + 1)
        b = Box(thickness, width, height, align=(Align.CENTER, Align.CENTER, Align.MIN))
        shapes.append(b.translate((x, 0, z0)))
    for j in range(ny):
        y = -width / 2 + width * (j + 1) / (ny + 1)
        b = Box(length, thickness, height, align=(Align.CENTER, Align.CENTER, Align.MIN))
        shapes.append(b.translate((0, y, z0)))
    if not shapes:
        raise ValueError("ribs: nx 和 ny 不能同时为 0")
    return _union(shapes)


def vent_grille(width, height, cols=5, rows=1, slot_w=2.0, slot_h=None,
                gap=3.0, depth=8.0, round_r=None):
    """散热格栅刀体（从外壁上减去用）。

    格栅位于 XZ 平面、中心在原点：X 方向总宽 width，Z 方向总高 height；
    开槽沿 Y 方向贯穿 depth 厚（放在侧壁 y=±W/2 处时 depth 取壁厚+余量即可）。
    旋转：`Pos(0, W/2, zc) * vent_grille(...)` 切 Y 向侧壁；切 X 向侧壁用 `Rot(Z=90)` 配合。
    """
    width, height = float(width), float(height)
    cols, rows = int(cols), int(rows)
    slot_w, gap, depth = float(slot_w), float(gap), float(depth)
    if cols <= 0 or rows <= 0:
        raise ValueError("vent_grille: cols/rows 必须大于 0")
    if slot_w <= 0 or gap < 0 or depth <= 0:
        raise ValueError("vent_grille: 槽宽/间距/深度不合理")
    total_w = cols * slot_w + (cols - 1) * gap
    if total_w > width + 1e-6:
        raise ValueError("vent_grille: 格栅总宽超过 width")
    cell_h = height / rows
    sh = float(slot_h) if slot_h else max(cell_h - gap, 0.5)
    if sh <= 0:
        raise ValueError("vent_grille: 槽高不合理")
    shapes = []
    for r in range(rows):
        zc = -height / 2 + cell_h * (r + 0.5)
        for c in range(cols):
            xc = -total_w / 2 + slot_w / 2 + c * (slot_w + gap)
            b = Box(slot_w, depth, sh)
            shapes.append(b.translate((xc, 0, zc)))
    part = _union(shapes)
    if round_r is None:
        round_r = slot_w / 2
    rr = min(float(round_r), slot_w / 2 - 0.01, sh / 2 - 0.01)
    if rr > 0.1:
        part = fillet(part.edges().filter_by(Axis.Y), rr)
    return part


def rect_cutout(width, height, depth=10.0):
    """矩形开孔刀体：X 宽 width、Z 高 height、Y 深 depth，中心在原点。"""
    if min(float(width), float(height), float(depth)) <= 0:
        raise ValueError("rect_cutout: 尺寸必须大于 0")
    return Box(float(width), float(depth), float(height))


def round_cutout(diameter, depth=10.0):
    """圆孔刀体：沿 Y 轴、直径 diameter、深 depth，中心在原点。"""
    if min(float(diameter), float(depth)) <= 0:
        raise ValueError("round_cutout: 尺寸必须大于 0")
    return Cylinder(float(diameter) / 2, float(depth)).rotate(Axis.X, 90)


def panel_cutouts(width, height, thickness, items, x=0.0, y=0.0, z=0.0, rotate_z=0.0):
    """在面板（局部 XZ 平面，法向 Y）上一次性开多个孔，返回刀体。

    items: [("rect", 9.0, 3.5, dx, dz), ("round", 6.0, dx, dz), ...]
      每项: ("rect", 宽, 高, 相对中心的 X 偏移, Z 偏移) 或 ("round", 直径, X 偏移, Z 偏移)
    thickness: 刀体沿 Y 的深度（一般取壁厚*4 以便完全穿透）
    (x, y, z): 面板局部坐标系原点位置；rotate_z: 绕 Z 轴旋转角度（90 表示贴到 X 向侧壁）
    """
    shapes = []
    for it in items:
        kind = it[0]
        if kind == "rect":
            _, w, h, dx, dz = it
            shapes.append(Box(float(w), float(thickness), float(h)).translate((dx, 0, dz)))
        elif kind == "round":
            _, d, dx, dz = it
            c = Cylinder(float(d) / 2, float(thickness)).rotate(Axis.X, 90)
            shapes.append(c.translate((dx, 0, dz)))
        else:
            raise ValueError("panel_cutouts: 未知类型 %r" % (kind,))
    part = _union(shapes)
    if rotate_z:
        part = Rot(0, 0, float(rotate_z)) * part
    return part.translate((x, y, z))


def cylinder_params(face):
    """读取圆柱面的几何参数，返回 (轴上一点 Vector, 轴向单位 Vector, 半径 float)。"""
    from OCP.BRepAdaptor import BRepAdaptor_Surface

    cyl = BRepAdaptor_Surface(face.wrapped).Cylinder()
    loc = cyl.Location()
    d = cyl.Axis().Direction()
    return Vector(loc.X(), loc.Y(), loc.Z()), Vector(d.X(), d.Y(), d.Z()), float(cyl.Radius())


def _defeat_once(shape, faces):
    """用 OCCT Defeaturing 删除面并自动愈合；成功返回新实体，否则 None。"""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Defeaturing
    from OCP.TopTools import TopTools_ListOfShape
    from build123d import Shape

    try:
        df = BRepAlgoAPI_Defeaturing()
        df.SetShape(shape.wrapped)
        lst = TopTools_ListOfShape()
        for f in faces:
            lst.Append(f.wrapped)
        df.AddFacesToRemove(lst)
        df.Build()
        if not df.IsDone() or not df.HasDeleted():
            return None
        try:
            df.Check()
        except Exception:
            return None
        out = Shape.cast(df.Shape())
        if out is None or out.volume <= 1e-6:
            return None
        return out
    except Exception:
        return None


def _faces_touch(f, g):
    """两个面是否共享至少一条边（按边中点判断）。"""
    for e1 in f.edges():
        c = e1.center()
        for e2 in g.edges():
            if (e2.center() - c).length < 1e-4:
                return True
    return False


def _blend_extras(shape, face):
    """删除圆柱孔/凸台时，附带需要一起移除的端面（盲孔底面、凸台顶面等）。"""
    try:
        from build123d import GeomType
        if face.geom_type != GeomType.CYLINDER:
            return []
        C, A, r = cylinder_params(face)
        ax = max(range(3), key=lambda i: abs((A.X, A.Y, A.Z)[i]))
        av = (A.X, A.Y, A.Z)[ax]
        if abs(av) < 0.99:
            return []
        A0 = A * (1.0 if av > 0 else -1.0)
        bb = face.bounding_box()
        mn = (bb.min.X, bb.min.Y, bb.min.Z)[ax]
        mx = (bb.max.X, bb.max.Y, bb.max.Z)[ax]
        Cs = (C.X, C.Y, C.Z)
        other = [i for i in range(3) if i != ax]
        extras = []
        for g in shape.faces():
            if g.wrapped.IsSame(face.wrapped) or g.geom_type != GeomType.PLANE:
                continue
            try:
                n = g.normal_at()
                p = g.position_at(0.5, 0.5)
            except Exception:
                continue
            if abs(n.dot(A0)) < 0.95:
                continue
            tp = (p.X, p.Y, p.Z)[ax]
            if tp < mn - 0.05 or tp > mx + 0.05:
                continue
            rverts = []
            for v in g.vertices():
                co = (v.X, v.Y, v.Z)
                rverts.append(math.hypot(co[other[0]] - Cs[other[0]], co[other[1]] - Cs[other[1]]))
            rmax = max(rverts) if rverts else math.sqrt(max(g.area, 0.0) / math.pi)
            if rmax > 1.05 * r + 0.05:
                continue
            if _faces_touch(face, g):
                extras.append(g)
        return extras
    except Exception:
        return []


def delete_faces(shape, faces):
    """删除给定面并自动愈合（孔/凸台/圆角/倒角/凹槽等特征）；无法愈合返回 None。"""
    faces = [f for f in faces if f is not None]
    if not faces:
        return None
    # 圆柱孔/凸台：优先连同相邻端面一起移除（盲孔底面、凸台顶面、沉孔台阶面等），
    # 否则只删圆柱面可能只得到不完整的愈合结果
    if len(faces) == 1:
        extras = _blend_extras(shape, faces[0])
        if extras:
            out = _defeat_once(shape, faces + extras)
            if out is not None:
                return out
    return _defeat_once(shape, faces)


def remove_features(shape, max_hole_d=0.0, max_blend_r=0.0):
    """简化体：自动移除外径/直径不大于阈值的孔、凸台（max_hole_d）与圆角（max_blend_r）。

    返回 (新实体, 已移除数量)；阈值 <= 0 表示对应类别不处理。
    """
    from build123d import GeomType

    cur = shape
    removed = 0

    def _targets(s):
        res = []
        if max_hole_d <= 0 and max_blend_r <= 0:
            return res
        for f in s.faces():
            if f.geom_type != GeomType.CYLINDER:
                continue
            try:
                C, A, r = cylinder_params(f)
                bb = f.bounding_box()
                ax = max(range(3), key=lambda i: abs((A.X, A.Y, A.Z)[i]))
                h = (bb.max.X, bb.max.Y, bb.max.Z)[ax] - (bb.min.X, bb.min.Y, bb.min.Z)[ax]
                full = h > 1e-6 and f.area >= 0.9 * 2 * math.pi * r * h
            except Exception:
                continue
            if full:
                if max_hole_d > 0 and 2 * r <= max_hole_d + 1e-6:
                    res.append(f)
            else:
                if max_blend_r > 0 and r <= max_blend_r + 1e-6:
                    res.append(f)
        return res

    changed = True
    while changed:
        changed = False
        for f in _targets(cur):
            out = delete_faces(cur, [f])
            if out is not None:
                cur = out
                removed += 1
                changed = True
                break
    return cur, removed
