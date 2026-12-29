# -*- coding: utf-8 -*-
"""塑胶外壳建模工具箱（build123d 代数模式）

AI 生成的脚本可以直接 `from cadlib import *` 使用这里的函数。
所有尺寸单位为 mm，坐标系：Z 轴向上，XY 居中，零件底面在 Z=0。
所有函数返回 build123d 实体（Part / Compound），可以直接用 `+` `-` 组合。
"""
import math
from functools import reduce

from build123d import (
    Align, Axis, Box, Compound, Cylinder, Face, GeomType, Plane, Polyline, Pos, Rot, Shape, Solid, Vector,
    Wire, extrude, fillet, chamfer, loft, make_face, scale, sweep,
)

__all__ = [
    "rounded_box", "shell", "lid", "closed_enclosure",
    "boss", "corner_bosses", "standoffs", "rib", "ribs",
    "vent_grille", "rect_cutout", "round_cutout", "panel_cutouts",
    "cylinder_params", "delete_faces", "remove_features",
    "shift_plane", "move_edge_by_vector", "offset_edge_by_distance",
    "variable_fillet_edges", "blend_faces_by_points", "copy_face_move",
    "sheet_flange", "sweep_along_edge", "loft_between_faces", "thicken_face",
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


# ---------------------------------------------------------------------------
# 同步建模（UG 风格直接编辑）：移动面/边、偏置边、可变圆角、面倒圆、复制面、边法兰
# ---------------------------------------------------------------------------

def _volume(shape):
    """实体总体积（兼容 Solid 与 Compound）。"""
    try:
        ss = shape.solids()
        if ss:
            return sum(float(s.volume) for s in ss)
    except Exception:
        pass
    try:
        return float(shape.volume or 0.0)
    except Exception:
        return 0.0


def shift_plane(shape, face, delta):
    """将平面面沿其外法向平移 delta：正值向外加料，负值向内切除。"""
    delta = float(delta)
    if abs(delta) < 1e-9:
        return shape
    n = face.normal_at()
    p = face.position_at(0.5, 0.5)
    if delta > 0:
        try:
            pad = extrude(face, amount=delta)
            out = shape + pad
        except Exception as e:
            raise ValueError("移动面失败：向外移动量过大或与相邻结构冲突") from e
        return out
    p1 = p + n * delta
    S = max(shape.bounding_box().size) * 2 + 100
    half = Plane(origin=p1, z_dir=n) * Box(S, S, S, align=(Align.CENTER, Align.CENTER, Align.MAX))
    try:
        r = shape & half
    except Exception as e:
        raise ValueError("移动面失败：向内移动时布尔运算失败") from e
    if r is None or len(list(r.solids())) == 0:
        raise ValueError("移动面失败：向内移动量过大，实体被完全切除")
    return r


def _move_cyl_face(shape, face, v):
    C, A, r = cylinder_params(face)
    ax = max(range(3), key=lambda i: abs((A.X, A.Y, A.Z)[i]))
    av = (A.X, A.Y, A.Z)[ax]
    if abs(av) < 0.99:
        raise ValueError("移动面失败：圆柱面仅支持与坐标轴平行的完整圆柱孔或凸台")
    A0 = A * (1.0 if av > 0 else -1.0)
    bb = face.bounding_box()
    mn = (bb.min.X, bb.min.Y, bb.min.Z)[ax]
    mx = (bb.max.X, bb.max.Y, bb.max.Z)[ax]
    cc = (C.X, C.Y, C.Z)[ax]
    O = C + A0 * (mn - cc)
    h = mx - mn
    if h < 0.05 or face.area < 0.9 * 2 * math.pi * r * h:
        raise ValueError("移动面失败：圆柱面仅支持完整整圈的孔或凸台（部分圆柱面请用偏置区域/替换面）")
    boss = (face.position_at(0.5, 0.5) - C).dot(face.normal_at()) > 0
    base = delete_faces(shape, [face])
    if base is None:
        raise ValueError("移动面失败：无法移除原孔/凸台以重建到新位置")
    O2 = O + v
    if boss:
        tool = Plane(origin=O2, z_dir=A0) * Cylinder(r, h, align=(Align.CENTER, Align.CENTER, Align.MIN))
        try:
            out = base + tool
        except Exception as e:
            raise ValueError("移动面失败：凸台移动后无法与原实体合并") from e
        if len(out.solids()) > len(base.solids()):
            raise ValueError("移动面失败：移动后的凸台未与原实体接触（请检查移动方向与距离）")
        if _volume(out) <= _volume(base) + 1e-6:
            raise ValueError("移动面失败：移动后的凸台完全陷入实体内部，未改变外形")
        return out
    try:
        e0 = 0.0 if base.is_inside(O2 - A0 * 0.5) else 1.5
        e1 = 0.0 if base.is_inside(O2 + A0 * (h + 0.5)) else 1.5
    except Exception:
        e0, e1 = 1.5, 1.5
    tool = Plane(origin=O2 - A0 * e0, z_dir=A0) * Cylinder(r, h + e0 + e1, align=(Align.CENTER, Align.CENTER, Align.MIN))
    try:
        out = base - tool
    except Exception as e:
        raise ValueError("移动面失败：移动后的孔切除失败（可能与相邻结构冲突）") from e
    if _volume(base) - _volume(out) < 1e-6:
        raise ValueError("移动面失败：移动后的孔已离开实体，未切除任何材料（请检查移动方向与距离）")
    return out


def move_face_by_vector(shape, face, v):
    """移动面：平面沿 v 的法向分量平移；完整圆柱孔/凸台沿 v 平移位置。"""
    v = Vector(v)
    if v.length < 1e-9:
        raise ValueError("移动面失败：移动距离不能为 0")
    gt = face.geom_type
    if gt == GeomType.PLANE:
        n = face.normal_at()
        delta = n.dot(v)
        if abs(delta) < 1e-9:
            raise ValueError("移动面失败：移动方向与所选平面平行（平面面只能沿法向移动，请给出法向分量）")
        return shift_plane(shape, face, delta)
    if gt == GeomType.CYLINDER:
        return _move_cyl_face(shape, face, v)
    raise ValueError("移动面失败：支持平面面或完整圆柱面（其他曲面请用整体偏置/加厚）")


def _edge_planar_faces(shape, edge, tol=1e-3):
    out = []
    ec = edge.center()
    el = edge.length
    for f in shape.faces():
        if f.geom_type != GeomType.PLANE:
            continue
        for e in f.edges():
            if (e.center() - ec).length < tol and abs(e.length - el) < tol:
                out.append(f)
                break
    return out


def move_edge_by_vector(shape, edge, v):
    """移动直线边：按 v 在两个相邻平面法向上的分量，依次平移这两个平面。"""
    v = Vector(v)
    if v.length < 1e-9:
        raise ValueError("移动边失败：移动距离不能为 0")
    if edge.geom_type != GeomType.LINE:
        raise ValueError("移动边失败：仅支持直线边（圆弧/曲线边请用圆角、偏置区域或面编辑）")
    fs = _edge_planar_faces(shape, edge)
    if len(fs) < 2:
        raise ValueError("移动边失败：该边需要与两个平面相邻（当前相邻平面数 %d）" % len(fs))
    fs = sorted(fs, key=lambda f: -f.area)[:2]
    f1, f2 = fs[0], fs[1]
    n1 = f1.normal_at()
    n2 = f2.normal_at()
    if abs(n1.dot(n2)) > 0.999:
        raise ValueError("移动边失败：相邻两面互相平行，无法确定移动后的角点")
    p2 = f2.position_at(0.5, 0.5)
    d1 = n1.dot(v)
    d2 = n2.dot(v)
    if abs(d1) < 1e-9 and abs(d2) < 1e-9:
        raise ValueError("移动边失败：移动方向与两个相邻面都平行（请给出面法向上的分量）")
    r = shift_plane(shape, f1, d1) if abs(d1) >= 1e-9 else shape
    if abs(d2) < 1e-9:
        return r
    cand = [g for g in r.faces() if g.geom_type == GeomType.PLANE
            and g.normal_at().dot(n2) > 0.999
            and abs((g.position_at(0.5, 0.5) - p2).dot(n2)) < 0.05]
    if not cand:
        raise ValueError("移动边失败：移动第一个相邻面后找不到第二个相邻面（移动量可能过大）")
    f2b = max(cand, key=lambda g: g.area)
    return shift_plane(r, f2b, d2)


def offset_edge_by_distance(shape, edge, distance):
    """偏置边：沿两个相邻平面法向的角平分方向偏移 distance（正值向外）。"""
    distance = float(distance)
    if abs(distance) < 1e-9:
        raise ValueError("偏置边失败：偏置距离不能为 0")
    if edge.geom_type != GeomType.LINE:
        raise ValueError("偏置边失败：仅支持直线边")
    fs = _edge_planar_faces(shape, edge)
    if len(fs) < 2:
        raise ValueError("偏置边失败：该边需要与两个平面相邻")
    fs = sorted(fs, key=lambda f: -f.area)[:2]
    s = fs[0].normal_at() + fs[1].normal_at()
    if s.length < 0.05:
        raise ValueError("偏置边失败：相邻两面法向相反（互相平行），无法确定偏置方向")
    return move_edge_by_vector(shape, edge, s.normalized() * distance)


def variable_fillet_edges(shape, edges, r1, r2):
    """可变半径圆角：沿边从 r1 过渡到 r2。"""
    r1, r2 = float(r1), float(r2)
    if r1 <= 0.05 or r2 <= 0.05:
        raise ValueError("可变圆角失败：两端半径必须大于 0")
    edges = [e for e in edges if e is not None]
    if not edges:
        raise ValueError("可变圆角失败：没有选到边")
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    try:
        mk = BRepFilletAPI_MakeFillet(shape.wrapped)
        for e in edges:
            mk.Add(r1, r2, e.wrapped)
        mk.Build()
        if not mk.IsDone():
            raise ValueError("可变圆角失败：所选边过短、相邻面过小或两端半径过大，请减小半径")
        out = Shape.cast(mk.Shape())
    except ValueError:
        raise
    except Exception as e:
        raise ValueError("可变圆角失败：圆角计算失败，请减小两端半径或检查所选边") from e
    if out is None or len(list(out.solids())) == 0:
        raise ValueError("可变圆角失败：未能生成有效实体")
    return out


def _shared_edges(f, g):
    out = []
    seen = []
    for e1 in f.edges():
        c1 = e1.center()
        l1 = e1.length
        for e2 in g.edges():
            if (e2.center() - c1).length < 1e-4 and abs(e2.length - l1) < 1e-4:
                if not any((c1 - s).length < 1e-4 for s in seen):
                    seen.append(c1)
                    out.append(e1)
                break
    return out


def blend_faces_by_points(shape, pt1, pt2, radius):
    """面倒圆：对两个拾取面之间的公共边倒圆角（支持平面/曲面相邻面）。"""
    radius = float(radius)
    if radius <= 0.05:
        raise ValueError("面倒圆失败：圆角半径必须大于 0")
    faces = list(shape.faces())
    f1 = min(faces, key=lambda f: f.distance_to(pt1))
    f2 = min(faces, key=lambda f: f.distance_to(pt2))
    if f1.wrapped.IsSame(f2.wrapped):
        raise ValueError("面倒圆失败：两次拾取到了同一个面，请分别拾取两个相邻的面")
    sh = _shared_edges(f1, f2)
    if not sh:
        raise ValueError("面倒圆失败：所选两个面不相邻（没有公共边），请拾取相邻的两个面")
    try:
        out = fillet(sh, radius=radius)
    except Exception as e:
        raise ValueError("面倒圆失败：圆角半径过大或与相邻特征冲突，请减小半径（当前 %s mm）" % round(radius, 3)) from e
    return out


def copy_face_move(shape, face, dx, dy, dz, thickness=5.0, mode="add"):
    """复制面并粘贴：将面平移 (dx,dy,dz) 后加厚 thickness 并合并（add）或切除（subtract）。"""
    if face.geom_type != GeomType.PLANE:
        raise ValueError("复制面失败：当前仅支持平面面（曲面请用面偏置/加厚）")
    t = float(thickness)
    if abs(t) < 1e-6:
        raise ValueError("复制面失败：厚度/深度不能为 0")
    moved = Pos(float(dx), float(dy), float(dz)) * face
    try:
        tool = extrude(moved, amount=t)
    except Exception as e:
        raise ValueError("复制面失败：无法由平移后的面生成加厚体") from e
    if str(mode).lower() in ("subtract", "cut", "sub", "remove"):
        try:
            out = shape - tool
        except Exception as e:
            raise ValueError("复制面失败：切除布尔运算失败") from e
        if _volume(shape) - _volume(out) < 1e-6:
            raise ValueError("复制面失败：粘贴的面与实体没有交集，未切除任何材料（请检查平移距离与厚度方向）")
        return out
    try:
        out = shape + tool
    except Exception as e:
        raise ValueError("复制面失败：合并布尔运算失败") from e
    if len(out.solids()) > len(shape.solids()):
        raise ValueError("复制面失败：粘贴的面与实体未接触，请调整平移距离或厚度方向（正厚度沿面法向加料，负值反向）")
    if _volume(out) <= _volume(shape) + 1e-6:
        raise ValueError("复制面失败：粘贴的面没有增加材料（请检查厚度方向与平移距离：正厚度沿面法向加料，负值反向）")
    return out


def sheet_flange(shape, pt, length=20.0, angle=90.0, thickness=0.0):
    """边法兰/折弯（钣金）：沿拾取的板边生成折弯法兰。

    length: 法兰长度（沿折弯方向）；angle: 折弯角度（度，正值为向板面法向一侧折，负值反向）；
    thickness: 板厚（<=0 自动识别）。
    """
    L = float(length)
    if L <= 0.1:
        raise ValueError("边法兰失败：法兰长度必须大于 0")
    e = min(shape.edges(), key=lambda g: (g.center() - pt).length)
    if e.geom_type != GeomType.LINE:
        raise ValueError("边法兰失败：请拾取直线边（板面边缘或已折弯边的外缘）")
    fs = _edge_planar_faces(shape, e)
    if len(fs) != 2:
        raise ValueError("边法兰失败：该边需要与两个平面相邻（当前 %d 个），请拾取板面边缘" % len(fs))
    f = max(fs, key=lambda g: g.area)
    other = fs[0] if fs[1].wrapped.IsSame(f.wrapped) else fs[1]
    n = f.normal_at()
    t = float(thickness)
    if t <= 0:
        projs = [v.X * n.X + v.Y * n.Y + v.Z * n.Z for v in other.vertices()]
        t = (max(projs) - min(projs)) if projs else 0.0
        if t < 1e-6:
            projs = [v.X * n.X + v.Y * n.Y + v.Z * n.Z for v in shape.vertices()]
            t = (max(projs) - min(projs)) if projs else 0.0
        if t <= 1e-6 or t > min(L, e.length) * 0.8:
            raise ValueError("边法兰失败：无法自动识别板厚（推测 %.2f mm），请手动填写板厚 thickness" % t)
    elif t > min(L, e.length) * 0.8:
        raise ValueError("边法兰失败：板厚 %.2f mm 过大（应小于法兰长度与边长的 0.8 倍）" % t)
    ec = e.center()
    fc = f.position_at(0.5, 0.5)
    p0 = e.position_at(0)
    p1 = e.position_at(1)
    ex = (p1 - p0).normalized()
    W = e.length
    u = fc - ec
    u = u - ex * u.dot(ex)
    if u.length < 1e-6:
        raise ValueError("边法兰失败：无法确定板面向内方向，请检查拾取的边")
    w_out = u.normalized() * -1.0
    a = math.radians(float(angle))
    d = w_out * math.cos(a) + n * math.sin(a)
    ev = w_out * math.sin(a) - n * math.cos(a)
    q0 = p0
    q1 = p0 + d * L
    q2 = p0 + d * L + ev * t
    q3 = p0 + ev * t
    pin = p0 - n * t
    try:
        pf = make_face(Polyline(q0, q1, q2, q3, close=True))
        tool = extrude(pf, amount=W, dir=ex)
        if (q3 - pin).length > 1e-6 and (q3 - q0).cross(pin - q0).length > 1e-6:
            tf_ = make_face(Polyline(q0, q3, pin, close=True))
            tool = tool + extrude(tf_, amount=W, dir=ex)
    except Exception as ex_:
        raise ValueError("边法兰失败：无法生成法兰截面（请检查角度/长度/板厚）") from ex_
    nsol = len(shape.solids())
    try:
        out = shape + tool
    except Exception as ex_:
        raise ValueError("边法兰失败：法兰与原实体合并失败") from ex_
    if len(out.solids()) > nsol:
        raise ValueError("边法兰失败：法兰未与原实体接触/连接（请检查角度与板厚）")
    if _volume(out) <= _volume(shape) + 1e-6:
        raise ValueError("边法兰失败：法兰未增加材料（角度/方向可能使法兰贴合或陷入原实体）")
    return out


def _path_chain(edges, seed, tol=1e-3, min_dot=0.94):
    """从种子边出发，沿切向连续（相接且夹角较小）的边双向延伸成边链。"""
    used = [seed]

    def _same(e):
        return any(e.wrapped.IsSame(u.wrapped) for u in used)

    def _extend(p_end, direction, out, start):
        while True:
            best = None
            best_dot = min_dot
            for e in edges:
                if _same(e):
                    continue
                for end in (0, 1):
                    pe = e @ end
                    if (pe - p_end).length > tol:
                        continue
                    td = (e % 0) if end == 0 else (e % 1) * -1.0
                    d = td.normalized().dot(direction)
                    if d > best_dot:
                        best_dot = d
                        best = (e, end)
            if best is None:
                return
            e, end = best
            used.append(e)
            out.append(e)
            if end == 0:
                p_end = e @ 1
                direction = (e % 1).normalized()
            else:
                p_end = e @ 0
                direction = (e % 0).normalized() * -1.0
            if (p_end - start).length < tol:
                return

    fwd = []
    _extend(seed @ 1, (seed % 1).normalized(), fwd, seed @ 0)
    bwd = []
    _extend(seed @ 0, (seed % 0).normalized() * -1.0, bwd, seed @ 1)
    return list(reversed(bwd)) + [seed] + fwd


def sweep_along_edge(shape, profile_pt, path_pt, mode="add", end_scale=1.0):
    """沿边扫掠：把拾取的平面截面沿实体上拾取的边（自动延伸为相切的连续边链/圆环）扫掠成实体。

    profile_pt: 截面面拾取点（必须是平面，取该面的外轮廓为截面）；
    path_pt: 路径边拾取点（自动沿切向连续延伸成边链，闭合边链生成环形扫掠）；
    mode: add 合并 / subtract 切除；end_scale: 末端截面缩放比例（1 为等截面）。
    """
    faces = list(shape.faces())
    edges = list(shape.edges())
    if not faces or not edges:
        raise ValueError("沿边扫掠失败：实体没有可用的面或边")
    prof = min(faces, key=lambda f: f.distance_to(profile_pt))
    if prof.geom_type != GeomType.PLANE:
        raise ValueError("沿边扫掠失败：请拾取平面作为扫掠截面（当前拾取到的是曲面）")
    seed = min(edges, key=lambda e: e.distance_to(path_pt))
    chain = _path_chain(edges, seed)
    try:
        path = Wire(chain)
    except Exception as ex:
        raise ValueError("沿边扫掠失败：无法把所选边连接成路径（边链不连续）") from ex
    if path.length < 1e-6:
        raise ValueError("沿边扫掠失败：路径长度为 0")
    try:
        p_src = Plane(origin=prof.position_at(0.5, 0.5), z_dir=prof.normal_at())
        p_dst = Plane(origin=path @ 0, z_dir=path % 0)
        loc = p_dst.location * p_src.location.inverse()
        sec = Face(prof.outer_wire().moved(loc))
        sc = float(end_scale)
        if abs(sc - 1.0) > 1e-9:
            if sc <= 0:
                raise ValueError("沿边扫掠失败：末端缩放比例必须大于 0")
            sec = scale(sec, by=sc, about=(path @ 0))
        tool = sweep(sec, path=path)
    except ValueError:
        raise
    except Exception as ex:
        raise ValueError("沿边扫掠失败：扫掠计算失败，请检查截面与路径（截面可能自相交）") from ex
    if tool is None or _volume(tool) <= 1e-6:
        raise ValueError("沿边扫掠失败：未能生成有效扫掠体（请检查截面与路径）")
    if str(mode).lower() in ("subtract", "cut", "sub", "remove"):
        try:
            out = shape - tool
        except Exception as ex:
            raise ValueError("沿边扫掠失败：切除布尔运算失败") from ex
        if _volume(shape) - _volume(out) < 1e-6:
            raise ValueError("沿边扫掠失败：扫掠体与实体没有交集，未切除任何材料")
        return out
    nsol = len(shape.solids())
    try:
        out = shape + tool
    except Exception as ex:
        raise ValueError("沿边扫掠失败：合并布尔运算失败") from ex
    if len(out.solids()) > nsol:
        raise ValueError("沿边扫掠失败：扫掠体未与原实体接触（请检查截面面与路径边是否相连或相交）")
    if _volume(out) <= _volume(shape) + 1e-6:
        raise ValueError("沿边扫掠失败：扫掠体没有增加材料（截面可能与实体重叠或路径方向不对）")
    return out


def loft_between_faces(shape, pt1, pt2, ruled=False, mode="add"):
    """面间放样/混合：在两个拾取的平面面外轮廓之间生成过渡体（Loft）并合并或切除。

    pt1/pt2: 两个截面面的拾取点（须为不同、不平行的平面面，可位于同一或不同实体上）；
    ruled: True 为直纹过渡（折线/平直过渡），False 为平滑过渡；mode: add 合并 / subtract 切除。
    """
    faces = list(shape.faces())
    if len(faces) < 2:
        raise ValueError("面间放样失败：实体至少要有一个平面面")
    f1 = min(faces, key=lambda f: f.distance_to(pt1))
    f2 = min(faces, key=lambda f: f.distance_to(pt2))
    if f1.wrapped.IsSame(f2.wrapped):
        raise ValueError("面间放样失败：两次拾取到了同一个面，请分别拾取两个截面")
    if f1.geom_type != GeomType.PLANE or f2.geom_type != GeomType.PLANE:
        raise ValueError("面间放样失败：请拾取平面作为放样截面（当前至少一个是曲面）")
    try:
        sections = [Face(f1.outer_wire()), Face(f2.outer_wire())]
        tool = loft(sections, ruled=bool(ruled))
    except Exception as ex:
        raise ValueError("面间放样失败：无法在两个截面之间生成过渡体（请检查截面是否自相交）") from ex
    if tool is None or _volume(tool) <= 1e-6:
        raise ValueError("面间放样失败：两个截面共面或无法生成过渡体，请选择不同位置的两个截面")
    if str(mode).lower() in ("subtract", "cut", "sub", "remove"):
        try:
            out = shape - tool
        except Exception as ex:
            raise ValueError("面间放样失败：切除布尔运算失败") from ex
        if _volume(shape) - _volume(out) < 1e-6:
            raise ValueError("面间放样失败：过渡体与实体没有交集，未切除任何材料")
        return out
    nsol = len(shape.solids())
    try:
        out = shape + tool
    except Exception as ex:
        raise ValueError("面间放样失败：合并布尔运算失败") from ex
    if len(out.solids()) > nsol:
        raise ValueError("面间放样失败：过渡体未与原实体接触（请检查两个截面是否位于实体表面）")
    if _volume(out) <= _volume(shape) + 1e-6:
        raise ValueError("面间放样失败：过渡体没有增加材料（两个截面可能属于同一凸体或相互包含）")
    return out


def thicken_face(shape, pt, depth, mode="add"):
    """曲面加厚/面加厚：把拾取的任意面（平面/圆柱/圆角/球面等曲面）沿其法向加厚成实体并合并或切除。

    pt: 要加厚的面的拾取点（取距该点最近的面）；depth: 厚度，正值沿面外法向加厚
    （凸台面/外表面加料，孔壁/凹面缩孔），负值沿面内法向（压凹、减薄）；
    mode: add 合并 / subtract 切除。
    """
    d = float(depth)
    if not math.isfinite(d) or abs(d) < 1e-6:
        raise ValueError("曲面加厚失败：厚度不能为 0")
    faces = list(shape.faces())
    if not faces:
        raise ValueError("曲面加厚失败：实体没有可供加厚的面")
    f = min(faces, key=lambda g: g.distance_to(pt))
    try:
        tool = Solid.thicken(f, d)
    except Exception as ex:
        raise ValueError("曲面加厚失败：无法由该面生成加厚体（厚度 %s mm 可能过大或与相邻面冲突）" % round(abs(d), 3)) from ex
    if tool is None or _volume(tool) <= 1e-6:
        raise ValueError("曲面加厚失败：加厚体体积为 0，请检查厚度或重新拾取面")
    if str(mode).lower() in ("subtract", "cut", "sub", "remove"):
        try:
            out = shape - tool
        except Exception as ex:
            raise ValueError("曲面加厚失败：切除布尔运算失败") from ex
        if _volume(shape) - _volume(out) < 1e-6:
            raise ValueError("曲面加厚失败：加厚体与实体没有交集，未切除任何材料（负厚度沿面内法向切除，正厚度沿面外法向）")
        return out
    nsol = len(shape.solids())
    try:
        out = shape + tool
    except Exception as ex:
        raise ValueError("曲面加厚失败：合并布尔运算失败") from ex
    if len(out.solids()) > nsol:
        raise ValueError("曲面加厚失败：加厚体未与原实体接触（外表面请用正厚度沿外法向加料，孔壁/凹面请用正厚度沿外法向缩孔）")
    if _volume(out) <= _volume(shape) + 1e-6:
        raise ValueError("曲面加厚失败：没有增加材料（厚度方向可能指向实体内部，正值为沿面外法向加厚，负值反向）")
    return out
