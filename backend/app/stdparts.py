# -*- coding: utf-8 -*-
"""标准件库：国标紧固件 / 轴承 / O 形圈 / 圆柱销 / 铝型材 / 步进电机 / 直齿轮 → 参数化 build123d 脚本片段。"""
from __future__ import annotations

from . import gb

# 各规格表：尺寸单位 mm
HEX_BOLT = {  # GB/T 5782 六角头螺栓：d, k(头高), s(对边), b(螺纹长)
    "M3": {"d": 3, "k": 2.0, "s": 5.5, "b": 18, "lengths": [6, 8, 10, 12, 16, 20, 25, 30]},
    "M4": {"d": 4, "k": 2.8, "s": 7.0, "b": 20, "lengths": [8, 10, 12, 16, 20, 25, 30]},
    "M5": {"d": 5, "k": 3.5, "s": 8.0, "b": 25, "lengths": [10, 12, 16, 20, 25, 30, 40]},
    "M6": {"d": 6, "k": 4.0, "s": 10.0, "b": 30, "lengths": [12, 16, 20, 25, 30, 40, 50, 60]},
    "M8": {"d": 8, "k": 5.3, "s": 13.0, "b": 34, "lengths": [16, 20, 25, 30, 40, 50, 60, 80]},
    "M10": {"d": 10, "k": 6.4, "s": 16.0, "b": 40, "lengths": [20, 25, 30, 40, 50, 60, 80, 100]},
    "M12": {"d": 12, "k": 7.5, "s": 18.0, "b": 45, "lengths": [25, 30, 40, 50, 60, 80, 100]},
    "M16": {"d": 16, "k": 10.0, "s": 24.0, "b": 55, "lengths": [40, 50, 60, 80, 100, 120]},
    "M20": {"d": 20, "k": 12.5, "s": 30.0, "b": 65, "lengths": [50, 60, 80, 100, 120, 150]},
}
SOCKET_SCREW = {  # GB/T 70.1 内六角圆柱头螺钉：dk(头径), k(头高), s(内六角对边), b
    "M3": {"d": 3, "dk": 5.5, "k": 3.0, "s": 2.5, "b": 18, "lengths": [6, 8, 10, 12, 16, 20, 25, 30]},
    "M4": {"d": 4, "dk": 7.0, "k": 4.0, "s": 3.0, "b": 20, "lengths": [8, 10, 12, 16, 20, 25, 30, 40]},
    "M5": {"d": 5, "dk": 8.5, "k": 5.0, "s": 4.0, "b": 25, "lengths": [10, 12, 16, 20, 25, 30, 40, 50]},
    "M6": {"d": 6, "dk": 10.0, "k": 6.0, "s": 5.0, "b": 30, "lengths": [12, 16, 20, 25, 30, 40, 50, 60]},
    "M8": {"d": 8, "dk": 13.0, "k": 8.0, "s": 6.0, "b": 35, "lengths": [16, 20, 25, 30, 40, 50, 60, 80]},
    "M10": {"d": 10, "dk": 16.0, "k": 10.0, "s": 8.0, "b": 40, "lengths": [20, 25, 30, 40, 50, 60, 80, 100]},
    "M12": {"d": 12, "dk": 18.0, "k": 12.0, "s": 10.0, "b": 45, "lengths": [25, 30, 40, 50, 60, 80, 100, 120]},
    "M16": {"d": 16, "dk": 24.0, "k": 16.0, "s": 14.0, "b": 55, "lengths": [40, 50, 60, 80, 100, 120]},
    "M20": {"d": 20, "dk": 30.0, "k": 20.0, "s": 17.0, "b": 65, "lengths": [50, 60, 80, 100, 120, 150]},
}
WASHER = {  # GB/T 97.1 平垫圈：d1(内径), d2(外径), h(厚度)
    "M3": {"d1": 3.2, "d2": 7.0, "h": 0.5}, "M4": {"d1": 4.3, "d2": 9.0, "h": 0.8},
    "M5": {"d1": 5.3, "d2": 10.0, "h": 1.0}, "M6": {"d1": 6.4, "d2": 12.0, "h": 1.6},
    "M8": {"d1": 8.4, "d2": 16.0, "h": 1.6}, "M10": {"d1": 10.5, "d2": 20.0, "h": 2.0},
    "M12": {"d1": 13.0, "d2": 24.0, "h": 2.5}, "M16": {"d1": 17.0, "d2": 30.0, "h": 3.0},
    "M20": {"d1": 21.0, "d2": 37.0, "h": 3.0},
}
NUT = {k: {"s": v[0], "m": v[1], "tap": gb.TAP.get(k, v[0] * 0.8)} for k, v in gb.HEX_NUT.items() if k in gb.TAP}
DOWEL = {  # GB/T 119.1 圆柱销：d, c(倒角), lengths
    "d2": {"d": 2.0, "c": 0.25, "lengths": [4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 24, 30]},
    "d3": {"d": 3.0, "c": 0.4, "lengths": [6, 8, 10, 12, 14, 16, 18, 20, 24, 30, 36, 40]},
    "d4": {"d": 4.0, "c": 0.5, "lengths": [8, 10, 12, 14, 16, 18, 20, 24, 30, 36, 40, 45, 50]},
    "d5": {"d": 5.0, "c": 0.6, "lengths": [10, 12, 14, 16, 18, 20, 24, 30, 36, 40, 45, 50, 60]},
    "d6": {"d": 6.0, "c": 0.7, "lengths": [12, 14, 16, 18, 20, 24, 30, 36, 40, 50, 60]},
    "d8": {"d": 8.0, "c": 1.0, "lengths": [16, 20, 24, 30, 36, 40, 50, 60, 70, 80]},
    "d10": {"d": 10.0, "c": 1.2, "lengths": [20, 25, 30, 40, 50, 60, 70, 80, 90, 100]},
    "d12": {"d": 12.0, "c": 1.5, "lengths": [25, 30, 40, 50, 60, 70, 80, 100, 120]},
    "d16": {"d": 16.0, "c": 2.0, "lengths": [40, 50, 60, 70, 80, 100, 120]},
}
ORING = {  # 内径 d1 × 线径 d2（GB/T 3452.1 / ISO 3601 常用）
    "5x1.5": (5.0, 1.5), "6x1.5": (6.0, 1.5), "8x1.5": (8.0, 1.5), "10x1.5": (10.0, 1.5),
    "10x2.0": (10.0, 2.0), "12x2.0": (12.0, 2.0), "15x2.0": (15.0, 2.0), "16x2.0": (16.0, 2.0),
    "20x2.0": (20.0, 2.0), "20x2.5": (20.0, 2.5), "25x2.5": (25.0, 2.5), "30x3.0": (30.0, 3.0),
    "40x3.0": (40.0, 3.0), "50x3.5": (50.0, 3.5), "60x3.5": (60.0, 3.5),
}
PROFILE = {  # 国标工业铝型材（截面 mm）：w, h, slot(槽宽), wall, bore(中心孔), kg_per_m
    "2020": {"w": 20, "h": 20, "slot": 6.0, "wall": 1.8, "bore": 5.0, "kg_per_m": 0.45},
    "2040": {"w": 20, "h": 40, "slot": 6.0, "wall": 1.8, "bore": 5.0, "kg_per_m": 0.90},
    "3030": {"w": 30, "h": 30, "slot": 8.0, "wall": 2.0, "bore": 6.0, "kg_per_m": 1.10},
    "4040": {"w": 40, "h": 40, "slot": 8.0, "wall": 2.0, "bore": 6.5, "kg_per_m": 1.90},
    "4080": {"w": 40, "h": 80, "slot": 8.0, "wall": 2.5, "bore": 6.5, "kg_per_m": 3.60},
}
STEPPER = {  # 两相步进电机（NEMA 标准）
    "NEMA17-34": {"w": 42.3, "len": 34, "shaft_d": 5.0, "shaft_l": 24, "spacing": 31.0, "hole": "M3", "boss_d": 22.0},
    "NEMA17-40": {"w": 42.3, "len": 40, "shaft_d": 5.0, "shaft_l": 24, "spacing": 31.0, "hole": "M3", "boss_d": 22.0},
    "NEMA17-48": {"w": 42.3, "len": 48, "shaft_d": 5.0, "shaft_l": 24, "spacing": 31.0, "hole": "M3", "boss_d": 22.0},
    "NEMA23-56": {"w": 56.4, "len": 56, "shaft_d": 6.35, "shaft_l": 21, "spacing": 47.14, "hole": "M5", "boss_d": 38.1},
    "NEMA23-76": {"w": 56.4, "len": 76, "shaft_d": 8.0, "shaft_l": 21, "spacing": 47.14, "hole": "M5", "boss_d": 38.1},
}
GEAR = {"module": [0.5, 0.8, 1.0, 1.5, 2.0, 2.5, 3.0], "teeth": [12, 14, 16, 18, 20, 24, 25, 28, 30, 32, 36, 40, 45, 48, 50, 60],
        "width": [6, 8, 10, 12, 15, 20, 25, 30], "bore": [3, 4, 5, 6, 8, 10, 12]}

BORE_SPEC = "过孔与螺纹底孔：gb.CLEARANCE / gb.TAP"


def catalog() -> dict:
    return {
        "ok": True,
        "groups": [
            {"key": "hex_bolt", "name": "外六角头螺栓", "standard": "GB/T 5782", "sizes": list(HEX_BOLT.keys()),
             "lengths": {k: v["lengths"] for k, v in HEX_BOLT.items()}, "dims": {k: {kk: vv for kk, vv in v.items() if kk != "lengths"} for k, v in HEX_BOLT.items()},
             "fields": [{"key": "size", "label": "规格", "type": "select", "options": list(HEX_BOLT.keys()), "default": "M6"},
                        {"key": "length", "label": "公称长度 L", "type": "select_dep", "dep": "size", "options": {k: v["lengths"] for k, v in HEX_BOLT.items()}, "default": 20}]},
            {"key": "socket_screw", "name": "内六角圆柱头螺钉", "standard": "GB/T 70.1", "sizes": list(SOCKET_SCREW.keys()),
             "lengths": {k: v["lengths"] for k, v in SOCKET_SCREW.items()}, "dims": {k: {kk: vv for kk, vv in v.items() if kk != "lengths"} for k, v in SOCKET_SCREW.items()},
             "fields": [{"key": "size", "label": "规格", "type": "select", "options": list(SOCKET_SCREW.keys()), "default": "M4"},
                        {"key": "length", "label": "公称长度 L", "type": "select_dep", "dep": "size", "options": {k: v["lengths"] for k, v in SOCKET_SCREW.items()}, "default": 12}]},
            {"key": "hex_nut", "name": "六角螺母", "standard": "GB/T 6170", "sizes": list(NUT.keys()),
             "lengths": {}, "dims": {k: {"s": v["s"], "m": v["m"], "tap": v["tap"]} for k, v in NUT.items()},
             "fields": [{"key": "size", "label": "规格", "type": "select", "options": list(NUT.keys()), "default": "M6"}]},
            {"key": "washer", "name": "平垫圈", "standard": "GB/T 97.1", "sizes": list(WASHER.keys()),
             "lengths": {}, "dims": {k: {"d1": v["d1"], "d2": v["d2"], "h": v["h"]} for k, v in WASHER.items()},
             "fields": [{"key": "size", "label": "规格", "type": "select", "options": list(WASHER.keys()), "default": "M6"}]},
            {"key": "bearing", "name": "深沟球轴承", "standard": "GB/T 276", "sizes": sorted(gb.BEARINGS.keys()),
             "lengths": {}, "dims": {k: {"d": v[0], "D": v[1], "B": v[2]} for k, v in gb.BEARINGS.items()},
             "fields": [{"key": "size", "label": "型号", "type": "select", "options": sorted(gb.BEARINGS.keys()), "default": "608"}]},
            {"key": "oring", "name": "O 形密封圈", "standard": "GB/T 3452.1", "sizes": list(ORING.keys()),
             "lengths": {}, "dims": {k: {"d1": v[0], "d2": v[1]} for k, v in ORING.items()},
             "fields": [{"key": "size", "label": "规格（内径×线径）", "type": "select", "options": list(ORING.keys()), "default": "20x2.0"}]},
            {"key": "dowel", "name": "圆柱销", "standard": "GB/T 119.1", "sizes": list(DOWEL.keys()),
             "lengths": {k: v["lengths"] for k, v in DOWEL.items()}, "dims": {k: {"d": v["d"], "c": v["c"]} for k, v in DOWEL.items()},
             "fields": [{"key": "size", "label": "规格", "type": "select", "options": list(DOWEL.keys()), "default": "d6"},
                        {"key": "length", "label": "长度 L", "type": "select_dep", "dep": "size", "options": {k: v["lengths"] for k, v in DOWEL.items()}, "default": 20}]},
            {"key": "profile", "name": "工业铝型材", "standard": "GB/T 6892 槽 6/槽 8 系列", "sizes": list(PROFILE.keys()),
             "lengths": {}, "dims": {k: {"w": v["w"], "h": v["h"], "slot": v["slot"], "bore": v["bore"]} for k, v in PROFILE.items()},
             "fields": [{"key": "size", "label": "型号", "type": "select", "options": list(PROFILE.keys()), "default": "2020"},
                        {"key": "length", "label": "长度 L (mm)", "type": "number", "default": 100, "min": 10, "max": 2000, "step": 5}]},
            {"key": "stepper", "name": "步进电机", "standard": "NEMA 17 / 23", "sizes": list(STEPPER.keys()),
             "lengths": {}, "dims": {k: STEPPER[k] for k in STEPPER},
             "fields": [{"key": "size", "label": "型号", "type": "select", "options": list(STEPPER.keys()), "default": "NEMA17-40"}]},
            {"key": "gear", "name": "直齿圆柱齿轮", "standard": "模数制（压力角 20°）", "sizes": [],
             "lengths": {}, "dims": {},
             "fields": [{"key": "module", "label": "模数 m", "type": "select", "options": GEAR["module"], "default": 1.5},
                        {"key": "teeth", "label": "齿数 z", "type": "select", "options": GEAR["teeth"], "default": 20},
                        {"key": "width", "label": "齿宽 b", "type": "select", "options": GEAR["width"], "default": 12},
                        {"key": "bore", "label": "轴孔 d", "type": "select", "options": GEAR["bore"], "default": 6}]},
        ],
    }


def spec_text(group: str, size: str = "", length=None, **params) -> str:
    if group == "hex_bolt":
        v = HEX_BOLT[size]
        return "GB/T 5782 六角头螺栓 %s×%s" % (size, int(length or v["lengths"][0]))
    if group == "socket_screw":
        v = SOCKET_SCREW[size]
        return "GB/T 70.1 内六角螺钉 %s×%s" % (size, int(length or v["lengths"][0]))
    if group == "hex_nut":
        return "GB/T 6170 六角螺母 %s" % size
    if group == "washer":
        return "GB/T 97.1 平垫圈 %s" % size
    if group == "bearing":
        d, D, B = gb.BEARINGS[size]
        return "深沟球轴承 %s（%s×%s×%s）" % (size, d, D, B)
    if group == "oring":
        return "O 形圈 %s" % size.replace("x", "×")
    if group == "dowel":
        v = DOWEL[size]
        return "GB/T 119.1 圆柱销 %s×%s" % (size[1:], int(length or v["lengths"][0]))
    if group == "profile":
        return "铝型材 %s×%s" % (size, int(length or 100))
    if group == "stepper":
        return "步进电机 %s" % size
    if group == "gear":
        return "直齿轮 m%s z%s b%s d%s" % (params.get("module", 1.5), params.get("teeth", 20), params.get("width", 12), params.get("bore", 6))
    return group


def build_code(group: str, size: str = "", length=None, **params) -> tuple[str, str]:
    """返回 (build123d 脚本, 规格说明)。脚本定义 result 实体。"""
    head = "from build123d import *\nimport math\n"
    if group == "hex_bolt":
        v = HEX_BOLT[size]
        L = float(length or v["lengths"][0])
        code = head + """
d, k, s, b = %(d)s, %(k)s, %(s)s, %(b)s
L = %(L)s
r_hex = s / math.sqrt(3.0)          # 六角外接圆半径（对边 s）
head = extrude(RegularPolygon(r_hex, 6), amount=k)
shank_len = max(0.5, L - k)
shank = Pos(0, 0, k) * Cylinder(d / 2.0, shank_len, align=(Align.CENTER, Align.CENTER, Align.MIN))
result = head + shank
tip = min(0.1 * d, 0.8)
result = chamfer(result.faces().sort_by(Axis.Z)[-1].edges(), tip)
""" % {"d": v["d"], "k": v["k"], "s": v["s"], "b": v["b"], "L": L}
        return code, spec_text(group, size, L)
    if group == "socket_screw":
        v = SOCKET_SCREW[size]
        L = float(length or v["lengths"][0])
        code = head + """
d, dk, k, s = %(d)s, %(dk)s, %(k)s, %(s)s
L = %(L)s
hd = Cylinder(dk / 2.0, k, align=(Align.CENTER, Align.CENTER, Align.MIN))
shank = Pos(0, 0, k) * Cylinder(d / 2.0, max(0.5, L - k), align=(Align.CENTER, Align.CENTER, Align.MIN))
result = hd + shank
key = s / math.sqrt(3.0)
depth = 0.6 * k
sock = Pos(0, 0, k - depth) * extrude(RegularPolygon(key, 6), amount=depth + 0.2)
result = result - sock
result = chamfer(result.faces().sort_by(Axis.Z)[-1].edges(), min(0.1 * d, 0.8))
""" % {"d": v["d"], "dk": v["dk"], "k": v["k"], "s": v["s"], "L": L}
        return code, spec_text(group, size, L)
    if group == "hex_nut":
        v = NUT[size]
        code = head + """
s, m, tap = %(s)s, %(m)s, %(tap)s
r_hex = s / math.sqrt(3.0)
body = extrude(RegularPolygon(r_hex, 6), amount=m)
bore = Pos(0, 0, -0.5) * Cylinder(tap / 2.0, m + 1.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
result = body - bore
ch = min(0.12 * s, 0.6)
result = chamfer(result.faces().sort_by(Axis.Z)[0].edges(), ch)
result = chamfer(result.faces().sort_by(Axis.Z)[-1].edges(), ch)
""" % v
        return code, spec_text(group, size)
    if group == "washer":
        v = WASHER[size]
        code = head + """
d1, d2, h = %(d1)s, %(d2)s, %(h)s
result = Cylinder(d2 / 2.0, h, align=(Align.CENTER, Align.CENTER, Align.MIN)) - Pos(0, 0, -0.5) * Cylinder(d1 / 2.0, h + 1.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
""" % v
        return code, spec_text(group, size)
    if group == "bearing":
        d, D, B = gb.BEARINGS[size]
        code = head + """
d, D, B = %(d)s, %(D)s, %(B)s
ro, ri = D / 2.0, d / 2.0
t = (ro - ri) * 0.22
outer = Cylinder(ro, B) - Cylinder(ro - t, B + 1.0)
inner = Cylinder(ri + t, B) - Cylinder(ri, B + 1.0)
result = outer + inner
""" % {"d": d, "D": D, "B": B}
        return code, spec_text(group, size)
    if group == "oring":
        d1, d2 = ORING[size]
        code = head + """
d1, d2 = %(d1)s, %(d2)s
result = Torus(major_radius=(d1 + d2) / 2.0, minor_radius=d2 / 2.0)
""" % {"d1": d1, "d2": d2}
        return code, spec_text(group, size)
    if group == "dowel":
        v = DOWEL[size]
        L = float(length or v["lengths"][0])
        code = head + """
d, c, L = %(d)s, %(c)s, %(L)s
result = Cylinder(d / 2.0, L)
ch = min(c, L * 0.2)
result = chamfer(result.faces().sort_by(Axis.Z)[0].edges(), ch)
result = chamfer(result.faces().sort_by(Axis.Z)[-1].edges(), ch)
""" % {"d": v["d"], "c": v["c"], "L": L}
        return code, spec_text(group, size, L)
    if group == "profile":
        v = PROFILE[size]
        L = float(length or 100)
        code = head + """
w, h, slot, wall, bore = %(w)s, %(h)s, %(slot)s, %(wall)s, %(bore)s
L = %(L)s
body = Box(w, h, L, align=(Align.CENTER, Align.CENTER, Align.MIN))
depth = slot * 0.75
for sx in (-1, 1):
    body = body - Pos(sx * (w / 2.0 - depth / 2.0 + 0.01), 0, L / 2.0) * Box(depth, slot, L + 2.0)
for sy in (-1, 1):
    body = body - Pos(0, sy * (h / 2.0 - depth / 2.0 + 0.01), L / 2.0) * Box(slot, depth, L + 2.0)
body = body - Pos(0, 0, L / 2.0) * Cylinder(bore / 2.0, L + 2.0)
# 中心孔内壁圆角
result = body
""" % {"w": v["w"], "h": v["h"], "slot": v["slot"], "wall": v["wall"], "bore": v["bore"], "L": L}
        return code, spec_text(group, size, L)
    if group == "stepper":
        v = STEPPER[size]
        code = head + """
w, ln, sd, sl, sp, bd = %(w)s, %(ln)s, %(sd)s, %(sl)s, %(sp)s, %(bd)s
hole = %(hole)r
body = Box(w, w, ln, align=(Align.CENTER, Align.CENTER, Align.MIN))
boss = Pos(0, 0, ln) * Cylinder(bd / 2.0, 2.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
shaft = Pos(0, 0, ln + 2.0) * Cylinder(sd / 2.0, sl, align=(Align.CENTER, Align.CENTER, Align.MIN))
result = body + boss + shaft
tap = gb.TAP[hole]
for sx in (-1, 1):
    for sy in (-1, 1):
        result = result - Pos(sx * sp / 2.0, sy * sp / 2.0, ln - 4.5) * Cylinder(tap / 2.0, 5.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
""" % {"w": v["w"], "ln": v["len"], "sd": v["shaft_d"], "sl": v["shaft_l"], "sp": v["spacing"], "bd": v["boss_d"], "hole": v["hole"]}
        code = code.replace("from build123d import *\nimport math\n", "from build123d import *\nimport math\nimport gb\n")
        return code, spec_text(group, size)
    if group == "gear":
        m = float(params.get("module", 1.5))
        z = int(params.get("teeth", 20))
        b = float(params.get("width", 12))
        bore = float(params.get("bore", 6))
        code = """from build123d import *
import mechlib
result = mechlib.spur_gear(%(m)s, %(z)s, %(b)s, bore=%(bore)s)
""" % {"m": m, "z": z, "b": b, "bore": bore}
        return code, spec_text(group, "", module=m, teeth=z, width=b, bore=bore)
    raise KeyError("未知标准件类别：%s" % group)
