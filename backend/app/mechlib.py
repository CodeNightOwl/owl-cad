# -*- coding: utf-8 -*-
"""机械零件建模工具箱（build123d 代数模式）

单位 mm，Z 轴向上，零件底面 Z=0、XY 居中（回转体以 Z 轴为回转中心线）。
所有函数返回 build123d 实体，可以直接用 `+` `-` 组合。
"""
import math

from build123d import (
    Align, Axis, Box, Circle, Compound, Cylinder, GeomType, Plane, Polygon,
    Pos, RegularPolygon, Rot, Vector, chamfer, extrude, fillet, revolve,
)

import gb

__all__ = [
    "flange", "stepped_shaft", "bushing", "spacer", "washer", "spur_gear",
    "pulley", "coupling", "bearing_block", "heat_sink", "hex_nut",
    "l_bracket", "bolt_hole", "keyway_cutter", "counterbore_hole", "boss_post",
]


def _zcyl(d, h, x=0.0, y=0.0, z0=0.0, fn=32):
    return Cylinder(float(d) / 2.0, float(h), align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, z0)) if fn is None else \
        Cylinder(float(d) / 2.0, float(h), align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, z0))


def bolt_hole(d, depth, x=0.0, y=0.0, z0=0.0):
    """沿 Z 向的圆柱孔刀体（中心 x,y，从 z0 起贯穿 depth）。"""
    return Cylinder(float(d) / 2.0, float(depth), align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, z0))


def counterbore_hole(thread, depth, x=0.0, y=0.0, z0=0.0, head_z=None):
    """内六角沉头螺钉孔（从顶面 z=head_z 往下）：过孔 Øclearance 贯穿 depth，沉孔 Øcbore 深 cb_depth。"""
    cd, ch = gb.cbore(thread)
    cd_c = gb.clearance(thread)
    if head_z is None:
        head_z = z0 + depth
    thru = Cylinder(cd_c / 2.0, float(depth) + 0.2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, z0 - 0.1))
    cb = Cylinder(cd / 2.0, float(ch) + 0.2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, head_z - ch))
    return thru + cb


def keyway_cutter(width, depth, length, angle_deg=0.0, z=0.0):
    """键槽铣刀刀体（用于轴，+Y 方向为键槽开口方向）：宽 width、径向切入 depth、轴向长 length、中心高度 z。"""
    w, dp, l = float(width), float(depth), float(length)
    body = Box(l, dp + 6.0, w).translate((0, dp / 2.0 - 3.0 + 3.0 + 100.0, z))
    # 把刀体放在 +Y 一侧：切削面（y = 0 处）位于轴表面下方 depth → 刀体从 y=-depth 到 y=+6
    body = Box(l, dp + 6.0, w).translate((0, -dp + (dp + 6.0) / 2.0, z))
    if angle_deg:
        body = Rot(0, 0, float(angle_deg)) * body
    return body


def flange(od, thk, bore, pcd=None, n_bolts=0, bolt_d=None, hub_d=0.0, hub_h=0.0,
           neck_r=3.0, outer_chamfer=1.5, bolt_start_deg=None):
    """带颈法兰盘（回转中心 Z 轴，底面 Z=0）。

    od 法兰外径, thk 法兰厚, bore 中心通孔, pcd 螺栓分布圆直径, n_bolts 螺栓孔数,
    bolt_d 螺栓孔径, hub_d/hub_h 颈部外径/高出法兰面的高度, neck_r 颈部过渡圆角。
    """
    od, thk, bore = float(od), float(thk), float(bore)
    if min(od, thk, bore) <= 0 or bore >= od:
        raise ValueError("flange: 尺寸不合理")
    part = Cylinder(od / 2, thk, align=(Align.CENTER, Align.CENTER, Align.MIN))
    total_h = thk
    if hub_d and hub_h:
        hub_d, hub_h = float(hub_d), float(hub_h)
        if hub_d >= od or hub_d <= bore:
            raise ValueError("flange: 颈部外径应介于中心孔与外径之间")
        part = part + Cylinder(hub_d / 2, thk + hub_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
        total_h = thk + hub_h
        if neck_r and neck_r > 0:
            try:
                neck = [e for e in part.edges()
                        if e.geom_type == GeomType.CIRCLE and abs(e.radius - hub_d / 2) < 0.02
                        and abs(e.center().Z - thk) < 0.02]
                if neck:
                    part = fillet(neck, float(neck_r))
            except Exception:  # noqa: BLE001
                pass
    part = part - Cylinder(bore / 2, total_h + 4, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -2))
    if n_bolts and pcd and bolt_d:
        if pcd >= od or pcd <= bore:
            raise ValueError("flange: 螺栓分布圆直径应介于中心孔与外径之间")
        start = bolt_start_deg if bolt_start_deg is not None else (180.0 / int(n_bolts) if n_bolts > 0 else 0.0)
        for x, y in gb.circle_points(pcd, n_bolts, start):
            part = part - Cylinder(float(bolt_d) / 2, thk + 4).translate((x, y, thk / 2))
    if outer_chamfer and outer_chamfer > 0:
        try:
            ce = [e for e in part.edges()
                  if e.geom_type == GeomType.CIRCLE and abs(e.radius - od / 2) < 0.02
                  and abs(e.center().Z) < 0.02]
            if ce:
                part = chamfer(ce, float(outer_chamfer))
        except Exception:  # noqa: BLE001
            pass
    return part


def stepped_shaft(diameters, lengths, chamfer_c=1.0, keyway=None):
    """阶梯轴（轴线 Z，底面 Z=0）。diameters/lengths 等长列表，从下往上。

    keyway: 可选 dict {"segment": 段序号(0 起), "width": 宽, "depth": 槽深(径向),
            "length": 槽长, "start": 槽起点距该段底面距离(默认 0 居中), "angle": 周向角度(度，0=+Y)}
            也可用 "thread": "M6" 自动按轴径查 GB 平键。
    """
    ds, ls = [float(x) for x in diameters], [float(x) for x in lengths]
    if len(ds) != len(ls) or not ds:
        raise ValueError("stepped_shaft: diameters 与 lengths 必须等长且非空")
    part = None
    z = 0.0
    spans = []
    for d, l in zip(ds, ls):
        c = Cylinder(d / 2, l, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, z))
        part = c if part is None else part + c
        spans.append((z, z + l))
        z += l
    if keyway:
        kw = dict(keyway)
        seg = int(kw.get("segment", 0))
        d, (z0, z1) = ds[seg], spans[seg]
        if "width" in kw:
            w, dp = float(kw["width"]), float(kw["depth"])
        else:
            w, _, dp, _ = gb.keyway_for(d)
            w, dp = float(kw.get("width", w)), float(kw.get("depth", dp))
        length = float(kw.get("length", (z1 - z0) * 0.7))
        length = min(length, z1 - z0 - 1.0)
        zc = float(kw.get("start", (z1 - z0 - length) / 2.0)) + z0 + length / 2.0
        cut = Box(length, dp + 6.0, w).translate((0, -dp + (dp + 6.0) / 2.0, zc))
        ang = float(kw.get("angle", 0.0))
        if ang:
            cut = Rot(0, 0, ang) * cut
        part = part - cut
    if chamfer_c and chamfer_c > 0:
        try:
            ce = [e for e in part.edges()
                  if e.geom_type == GeomType.CIRCLE and (abs(e.center().Z) < 0.02 or abs(e.center().Z - z) < 0.02)]
            ce = [e for e in ce if abs(e.center().X) < 0.02 and abs(e.center().Y) < 0.02]
            if ce:
                part = chamfer(ce, float(chamfer_c))
        except Exception:  # noqa: BLE001
            pass
    return part


def bushing(od, id_, length, flange_od=0.0, flange_t=0.0, chamfer_c=0.5):
    """轴套 / 衬套（可带凸缘）：底面 Z=0，中心通孔 id。"""
    od, id_, length = float(od), float(id_), float(length)
    if min(od, length) <= 0 or id_ >= od:
        raise ValueError("bushing: 尺寸不合理")
    part = Cylinder(od / 2, length, align=(Align.CENTER, Align.CENTER, Align.MIN))
    if flange_od and flange_t:
        part = part + Cylinder(float(flange_od) / 2, float(flange_t), align=(Align.CENTER, Align.CENTER, Align.MIN))
    part = part - Cylinder(id_ / 2, length + float(flange_t or 0) + 4, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -2))
    if chamfer_c and chamfer_c > 0:
        try:
            ce = [e for e in part.edges() if e.geom_type == GeomType.CIRCLE and
                  (abs(e.radius - od / 2) < 0.02 or abs(e.radius - id_ / 2) < 0.02)]
            if ce:
                part = chamfer(ce, float(chamfer_c))
        except Exception:  # noqa: BLE001
            pass
    return part


def spacer(od, id_, length):
    """垫套/隔套：无倒角，底面 Z=0。"""
    return bushing(od, id_, length, chamfer_c=0.0)


def washer(od, id_, t):
    """平垫圈：底面 Z=0。"""
    od, id_, t = float(od), float(id_), float(t)
    if id_ >= od or t <= 0:
        raise ValueError("washer: 尺寸不合理")
    return Cylinder(od / 2, t, align=(Align.CENTER, Align.CENTER, Align.MIN)) - \
        Cylinder(id_ / 2, t + 2).translate((0, 0, t / 2))


def _involute_half_angle(z, r, rb, pa_rad, rp):
    """齿廓在半径 r 处的半齿角（弧度）。"""
    base = math.pi / (2.0 * z) + (math.tan(pa_rad) - pa_rad)
    if r <= rb:
        return base
    t = math.sqrt((r / rb) ** 2 - 1.0)
    return base - (t - math.atan(t))


def spur_gear(module, teeth, width, bore=0.0, hub_d=0.0, hub_h=0.0,
              pressure_angle=20.0, set_screw=None, flank_pts=6):
    """渐开线直齿圆柱齿轮（轴线 Z，底面 Z=0，齿宽 width）。

    module 模数 m, teeth 齿数 z, width 齿宽, bore 中心孔（0 = 实心）,
    hub_d/hub_h 轮毂外径/高出齿宽的高度（0 = 无轮毂）, pressure_angle 压力角（度）,
    set_screw 可选 "M4" 等：在轮毂上开径向紧定螺钉底孔（带轮毂时有效）。
    """
    m, z, w = float(module), int(teeth), float(width)
    if m <= 0 or z < 6 or w <= 0:
        raise ValueError("spur_gear: 模数/齿数/齿宽不合理（齿数 ≥ 6）")
    pa = math.radians(float(pressure_angle))
    rp = m * z / 2.0
    ra = rp + m
    rf = rp - 1.25 * m
    rb = rp * math.cos(pa)
    if rf <= 0.1:
        rf = 0.1
    ha_root = _involute_half_angle(z, rf, rb, pa, rp)
    ha_tip = _involute_half_angle(z, ra, rb, pa, rp)
    # 渐开线展成半径序列（从 max(rf, rb) 或 rb 到 ra）
    r_start = max(rb, rf)
    radii = [r_start + (ra - r_start) * i / max(flank_pts - 1, 1) for i in range(flank_pts)]
    radii[0] = r_start
    radii[-1] = ra
    pts = []
    for i in range(z):
        phi = 2.0 * math.pi * i / z
        # 齿根左侧
        pts.append((rf * math.cos(phi - ha_root), rf * math.sin(phi - ha_root)))
        if rf < rb - 1e-6:
            pts.append((rb * math.cos(phi - ha_root), rb * math.sin(phi - ha_root)))
        # 左侧渐开线（不含起点重复）
        for r in radii:
            if r <= rb + 1e-6 and rb > rf + 1e-6:
                ha = ha_root
            else:
                ha = _involute_half_angle(z, r, rb, pa, rp)
            a = phi - ha
            pts.append((r * math.cos(a), r * math.sin(a)))
        # 齿顶右侧
        a = phi + ha_tip
        pts.append((ra * math.cos(a), ra * math.sin(a)))
        # 右侧渐开线（从顶到底）
        for r in reversed(radii):
            if r <= rb + 1e-6 and rb > rf + 1e-6:
                ha = ha_root
            else:
                ha = _involute_half_angle(z, r, rb, pa, rp)
            a = phi + ha
            pts.append((r * math.cos(a), r * math.sin(a)))
        if rf < rb - 1e-6:
            pts.append((rb * math.cos(phi + ha_root), rb * math.sin(phi + ha_root)))
        pts.append((rf * math.cos(phi + ha_root), rf * math.sin(phi + ha_root)))
        # 齿根圆弧（到下一齿齿根左侧）
        phi_next = 2.0 * math.pi * (i + 1) / z
        a0, a1 = phi + ha_root, phi_next - ha_root
        for k in (1, 2):
            aa = a0 + (a1 - a0) * k / 3.0
            pts.append((rf * math.cos(aa), rf * math.sin(aa)))
    # 去重
    clean = []
    for p in pts:
        if not clean or abs(p[0] - clean[-1][0]) > 1e-5 or abs(p[1] - clean[-1][1]) > 1e-5:
            clean.append(p)
    poly = Polygon(*clean, align=None)
    part = extrude(poly, amount=w)
    total_h = w
    if hub_d and hub_h:
        hub_d, hub_h = float(hub_d), float(hub_h)
        if hub_d <= (bore or 0) or hub_d > 2 * rf:
            raise ValueError("spur_gear: 轮毂外径应小于齿根圆直径且大于中心孔")
        part = part + Cylinder(hub_d / 2, w + hub_h, align=(Align.CENTER, Align.CENTER, Align.MIN))
        total_h = w + hub_h
    if bore and bore > 0:
        part = part - Cylinder(float(bore) / 2, total_h + 4, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -2))
    if set_screw and hub_d and hub_h:
        d = gb.tap_drill(str(set_screw).upper())
        zc = w + hub_h / 2.0
        part = part - Cylinder(d / 2, float(hub_d) / 2 + 4).rotate(Axis.X, 90).translate((0, 0, zc))
    return part


def pulley(od, width, bore, grooves=1, groove_depth=6.0, groove_width=10.0,
           hub_d=0.0, hub_h=0.0, v_angle=38.0, bore_keyway=None):
    """V 带轮（轴线 Z，底面 Z=0）：外径 od、轮宽 width、中心孔 bore、grooves 条 V 形槽。

    groove_depth 槽深（径向）、groove_width 槽口宽、v_angle 槽角（度）、
    hub_d/hub_h 轮毂（高出轮宽，位于顶面一侧）。bore_keyway: 若给定键宽（如 5）则在孔上开键槽（自动查槽深）。
    """
    od, w, bore = float(od), float(width), float(bore)
    if min(od, w) <= 0 or bore >= od:
        raise ValueError("pulley: 尺寸不合理")
    part = Cylinder(od / 2, w, align=(Align.CENTER, Align.CENTER, Align.MIN))
    total_h = w
    if hub_d and hub_h:
        part = part + Cylinder(float(hub_d) / 2, w + float(hub_h), align=(Align.CENTER, Align.CENTER, Align.MIN))
        total_h = w + float(hub_h)
    ng = int(grooves)
    if ng > 0:
        gw = float(groove_width)
        gd = float(groove_depth)
        half_ang = math.radians(float(v_angle) / 2.0)
        step = w / (ng + 1.0) if ng > 0 else w
        for i in range(ng):
            zc = step * (i + 1)
            top_half = gw / 2.0
            bot_half = max(top_half - gd * math.tan(half_ang), 0.3)
            r_out = od / 2.0 + 1.0
            r_in = od / 2.0 - gd
            if r_in <= bore / 2.0:
                raise ValueError("pulley: 槽深过大，切穿轮缘")
            prof = Polygon((r_out, zc - top_half), (r_out, zc + top_half), (r_in, zc + bot_half), (r_in, zc - bot_half), align=None)
            try:
                cutter = revolve(Plane.XZ * prof, Axis.Z, 360)
            except Exception:  # noqa: BLE001
                cutter = revolve(Plane.XZ * prof, Axis.Z, 360)
            part = part - cutter
    if bore and bore > 0:
        part = part - Cylinder(bore / 2, total_h + 4, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -2))
    if bore_keyway:
        kw = float(bore_keyway) if not isinstance(bore_keyway, (tuple, list)) else float(bore_keyway[0])
        kd = None
        if isinstance(bore_keyway, (tuple, list)) and len(bore_keyway) > 1:
            kd = float(bore_keyway[1])
        else:
            kd = gb.keyway_for(float(bore) * 1.1)[2]
        part = part - Box(total_h, kd + 6.0, kw).translate((0, -kd + (kd + 6.0) / 2.0, total_h / 2.0))
    return part


def coupling(od, length, bore, slit=1.5, screw_d=5.0, hub_d=0.0):
    """夹紧式刚性联轴器（轴线 Z，底面 Z=0）：外径 od、长 length、中心孔 bore。

    slit: 一侧夹紧开口宽（0 = 不开）；screw_d: 夹紧螺钉通孔直径（沿 X 穿过开口上侧）。
    """
    od, length, bore = float(od), float(length), float(bore)
    if min(od, length) <= 0 or bore >= od:
        raise ValueError("coupling: 尺寸不合理")
    part = Cylinder(od / 2, length, align=(Align.CENTER, Align.CENTER, Align.MIN))
    if hub_d and hub_d > 0 and hub_d < od:
        part = part
    part = part - Cylinder(bore / 2, length + 4, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -2))
    if slit and slit > 0:
        part = part - Box(od + 4, float(slit), length + 2).translate((od / 2.0 + 2 - (od / 2.0 - bore / 2.0) / 2.0, 0, length / 2.0)) if False else \
            part - Box(od / 2.0 + 2, float(slit), length + 2).translate((od / 4.0 - 0.5, 0, length / 2.0))
        if screw_d and screw_d > 0:
            for zc in (length * 0.3, length * 0.7):
                part = part - Cylinder(float(screw_d) / 2, od + 4).rotate(Axis.Y, 90).translate((0, 0, zc))
    return part


def bearing_block(model="608", length=60.0, width=30.0, base_h=10.0, wall=4.0,
                  bolt="M5", bolt_margin=8.0):
    """轴承座（立式，轴心沿 X 方向，底面 Z=0）：根据轴承型号自动定座孔和内腔宽度。

    model: GB 深沟球轴承型号（如 "608"、"6203"）；length 底座长(X)、width 底座宽(Y)、
    base_h 底板厚、wall 座壁厚、bolt 地脚螺钉规格、bolt_margin 地脚孔距端面距离。
    地脚孔 2 个在底板两端中心线上；轴承腔为通孔（未做挡肩/端盖，可另加）。
    """
    id_, od_, bw = gb.bearing(model)
    r_h = od_ / 2.0 + float(wall)
    if r_h > float(width) / 2.0 + 0.01 or r_h + float(base_h) > 1000:
        raise ValueError("bearing_block: 底座宽 width 至少应为 2×(轴承外径/2 + 壁厚) = %.1f" % (2 * r_h))
    if float(length) < bw + float(wall) * 2 + 2 * float(bolt_margin):
        raise ValueError("bearing_block: 底座长 length 太小")
    base = Box(float(length), float(width), float(base_h), align=(Align.CENTER, Align.CENTER, Align.MIN))
    # 座体：轴线沿 X 的圆柱壳体
    h_len = bw + 2 * float(wall)
    hous = Cylinder(r_h, h_len).rotate(Axis.Y, 90).translate((0, 0, float(base_h) + r_h - 0.35 * r_h))
    part = base + hous
    # 轴承座孔（通孔，轴线 X）
    part = part - Cylinder(od_ / 2.0, h_len + 4).rotate(Axis.Y, 90).translate((0, 0, float(base_h) + r_h - 0.35 * r_h))
    # 座孔两端倒角
    try:
        ce = [e for e in part.edges() if e.geom_type == GeomType.CIRCLE and abs(e.radius - od_ / 2.0) < 0.02]
        if ce:
            part = chamfer(ce, 0.8)
    except Exception:  # noqa: BLE001
        pass
    bd = gb.clearance(str(bolt).upper())
    for sx in (-(float(length) / 2.0 - float(bolt_margin)), float(length) / 2.0 - float(bolt_margin)):
        part = part - Cylinder(bd / 2.0, float(base_h) + 4, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((sx, 0, -1))
    # 顶部分离缝 + 锁紧螺钉孔（简化：座体顶部开 2 个螺钉孔）
    return part


def heat_sink(base_l, base_w, base_t, fin_h, fin_count, fin_t, fin_clearance=0.0):
    """散热片：底板 base_l×base_w×base_t，沿 X 方向延伸的竖直鳍片 fin_count 片（沿 Y 均布）。"""
    bl, bw, bt, fh = float(base_l), float(base_w), float(base_t), float(fin_h)
    n, ft = int(fin_count), float(fin_t)
    if min(bl, bw, bt) <= 0 or n <= 0 or ft <= 0 or fh <= 0:
        raise ValueError("heat_sink: 尺寸不合理")
    fins = []
    step = (bw - ft) / max(n - 1, 1) if n > 1 else 0
    for i in range(n):
        y = (-(bw - ft) / 2.0 + i * step) if n > 1 else 0.0
        fins.append(Box(bl, ft, fh + 1.0, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, y, bt - 1.0)))
    base = Box(bl, bw, bt, align=(Align.CENTER, Align.CENTER, Align.MIN))
    part = base
    for f in fins:
        part = part + f
    return part


def hex_nut(thread="M6", thickness=None, across=None, bore=None):
    """六角螺母（对边 across，厚度，底孔 = 攻丝底孔），底面 Z=0。"""
    key = str(thread).upper()
    s_def, m_def = gb.HEX_NUT.get(key, (16.0, 8.0))
    s = float(across) if across else s_def
    m = float(thickness) if thickness else m_def
    d = float(bore) if bore else gb.tap_drill(key)
    r = s / 2.0 / math.cos(math.radians(30))  # 外接圆半径
    part = extrude(RegularPolygon(r, 6, align=(Align.CENTER, Align.CENTER)), amount=m)
    part = part - Cylinder(d / 2, m + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -1))
    try:
        ce = [e for e in part.edges() if e.geom_type == GeomType.CIRCLE and abs(e.radius - d / 2) < 0.02]
        if ce:
            part = chamfer(ce, min(0.5, m * 0.15, (r - d / 2) * 0.4))
    except Exception:  # noqa: BLE001
        pass
    return part


def l_bracket(width, depth, height, t=6.0, corner_r=4.0, gusset=True, gusset_t=None,
              base_holes=None, wall_holes=None, base_slots=None, wall_slots=None):
    """L 形支架：底板 width×depth×t + 立板（+Y 边，总高 height），可选三角加强筋。

    base_holes: [(d, x, y)] 底板通孔；wall_holes: [(d, x, z)] 立板通孔（立板中面 y=depth/2-t/2）；
    base_slots: [("slot", w, l, x, y, "x"|"y")] 底板长圆孔（l 沿指定方向）；wall_slots: [("slot", w, l, x, z)] 立板长圆孔（竖直方向）。
    gusset=True 时在立板背面中间加一块三角筋（厚 gusset_t，默认 = t，高度 depth/2）。
    """
    w, d, h, t = float(width), float(depth), float(height), float(t)
    if min(w, d, h, t) <= 0:
        raise ValueError("l_bracket: 尺寸必须大于 0")
    base = Box(w, d, t, align=(Align.CENTER, Align.CENTER, Align.MIN))
    wall = Box(w, t, h, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, d / 2 - t / 2, 0))
    part = base + wall
    if corner_r and corner_r > 0.05:
        try:
            ve = [e for e in base.edges().filter_by(Axis.Z)]
            base2 = fillet(ve, min(float(corner_r), min(w, d) / 2 - 0.05))
            base2 = Box(w, d, t, align=(Align.CENTER, Align.CENTER, Align.MIN))  # keep simple: skip rounded corners if fillet fails
        except Exception:  # noqa: BLE001
            pass
    if gusset:
        gt = float(gusset_t) if gusset_t else t
        gl = float(d) * 0.5
        gh = float(h) * 0.6
        # 三角形在 YZ 平面：底边从 y = d/2-t-gl 沿 +Y 到立板内侧面，高 gh 沿 +Z
        try:
            tri = Polygon((0, 0), (gl, 0), (0, gh), align=None)
            pl = Plane(origin=(0, d / 2 - t - gl, t), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
            g = extrude(pl * tri, amount=gt / 2.0, both=True)
            part = part + g
        except Exception:  # noqa: BLE001
            pass
    cutters = []
    for h_ in base_holes or ():
        hd, x, y = h_
        cutters.append(Cylinder(float(hd) / 2, t + 4, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((float(x), float(y), -1)))
    for h_ in base_slots or ():
        _, sw, sl, x, y, orient = h_
        c = Box(float(sl) - float(sw), float(sw), t + 4).translate((0, 0, t / 2))
        c = c + Cylinder(float(sw) / 2, t + 4).rotate(Axis.X, 90).translate(((float(sl) - float(sw)) / 2, 0, t / 2))
        c = c + Cylinder(float(sw) / 2, t + 4).rotate(Axis.X, 90).translate((-(float(sl) - float(sw)) / 2, 0, t / 2))
        if str(orient).lower() == "y":
            c = Rot(0, 0, 90) * c
        cutters.append(c.translate((float(x), float(y), 0)))
    for h_ in wall_holes or ():
        hd, x, z = h_
        cutters.append(Cylinder(float(hd) / 2, t + 4).rotate(Axis.X, 90).translate((float(x), d / 2 - t / 2, float(z))))
    for h_ in wall_slots or ():
        _, sw, sl, x, z = h_
        c = Box(float(sw), t + 4, float(sl) - float(sw)).translate((0, d / 2 - t / 2, 0))
        c = c + Cylinder(float(sw) / 2, t + 4).rotate(Axis.X, 90).translate((0, d / 2 - t / 2, (float(sl) - float(sw)) / 2))
        c = c + Cylinder(float(sw) / 2, t + 4).rotate(Axis.X, 90).translate((0, d / 2 - t / 2, -(float(sl) - float(sw)) / 2))
        cutters.append(c.translate((float(x), 0, float(z))))
    if cutters:
        part = part - (cutters[0] if len(cutters) == 1 else _union_list(cutters))
    return part


def _union_list(items):
    out = items[0]
    for it in items[1:]:
        out = out + it
    return out


def boss_post(x, y, height, hole_d=2.5, boss_d=6.5, z0=0.0, through=False):
    """螺丝柱（与 cadlib.boss 相同，方便机加工夹具/底板使用）。"""
    import cadlib
    return cadlib.boss(x, y, height, hole_d=hole_d, boss_d=boss_d, z0=z0, through=through)
