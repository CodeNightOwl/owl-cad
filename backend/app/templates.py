# -*- coding: utf-8 -*-
"""参数化模板库：把一组尺寸参数拼成标准的 build123d 脚本（无需 AI，毫秒级生成）。"""
import math

from . import gb


def _g(v):
    """数字转脚本字面量。"""
    f = float(v)
    if abs(f - round(f)) < 1e-9:
        return "%.1f" % f
    return ("%.4f" % f).rstrip("0").rstrip(".")


def N(name, label, default, mn=0.0, mx=2000.0, step=0.5, unit="mm"):
    return {"name": name, "label": label, "default": default, "min": mn, "max": mx, "step": step,
            "unit": unit, "type": "number"}


def I(name, label, default, mn=0, mx=60, step=1, unit=""):
    return {"name": name, "label": label, "default": default, "min": mn, "max": mx, "step": step,
            "unit": unit, "type": "int"}


def S(name, label, default, options):
    opts = [{"value": o, "label": o} if isinstance(o, str) else o for o in options]
    return {"name": name, "label": label, "default": default, "options": opts, "type": "select"}


def B(name, label, default=True):
    return {"name": name, "label": label, "default": bool(default), "type": "bool"}


def _clean(tpl, params):
    params = params if isinstance(params, dict) else {}
    out = {}
    for spec in tpl["params"]:
        name, typ = spec["name"], spec["type"]
        raw = params.get(name, spec.get("default"))
        try:
            if typ == "number":
                v = float(raw)
                if not math.isfinite(v) or v < spec["min"] or v > spec["max"]:
                    v = float(spec["default"])
            elif typ == "int":
                v = int(round(float(raw)))
                if v < spec["min"] or v > spec["max"]:
                    v = int(spec["default"])
            elif typ == "bool":
                v = raw if isinstance(raw, bool) else str(raw).lower() in ("1", "true", "yes", "on")
            elif typ == "select":
                allowed = [o["value"] for o in spec["options"]]
                v = str(raw) if str(raw) in allowed else spec["default"]
            else:
                v = str(raw)[:120]
        except (TypeError, ValueError):
            v = spec.get("default")
        out[name] = v
    return out


# ─────────────────────────────── 塑胶外壳 ───────────────────────────────

def _pe_box(p):
    L, W, H, wall, r = p["L"], p["W"], p["H"], p["wall"], p["corner_r"]
    margin, od, hole = p["boss_margin"], p["boss_od"], p["boss_hole"]
    boss_h = max(H - p["boss_top_gap"], 2.0)
    lines = [
        "from build123d import *",
        "from cadlib import *",
        "",
        "# ── 塑胶外壳尺寸参数（mm）──",
        f"L = {_g(L)}          # 长（X）",
        f"W = {_g(W)}          # 宽（Y）",
        f"H = {_g(H)}          # 高（Z）",
        f"WALL = {_g(wall)}       # 壁厚/底厚",
        f"FLOOR = {_g(p['floor'])}     # 底厚",
        f"CORNER_R = {_g(r)}   # 外侧竖直圆角",
        f"BOSS_MARGIN = {_g(margin)}   # 螺丝柱中心到外形边",
        f"BOSS_OD = {_g(od)}    # 螺丝柱外径",
        f"BOSS_HOLE = {_g(hole)}   # 螺丝底孔",
        f"BOSS_H = {_g(boss_h)}   # 螺丝柱高度",
        "",
        "result = shell(L, W, H, wall=WALL, corner_r=CORNER_R, floor=FLOOR)",
        "result = result + corner_bosses(L, W, BOSS_H, margin=BOSS_MARGIN, hole_d=BOSS_HOLE, boss_d=BOSS_OD)",
    ]
    if p["usb"]:
        uz = min(max(p["usb_z"], wall + 8.0), H - 10.0)
        lines += [
            "",
            "# X=+L/2 端面：USB-C 开口（9.2×3.6mm）",
            f"usb = panel_cutouts(24, 12, WALL * 5, [(\"rect\", 9.2, 3.6, 0, 0)], x=L / 2, y=0, z={_g(uz)}, rotate_z=90)",
            "result = result - usb",
        ]
    if p["vent"]:
        vw = max(min(L * 0.5, L - 2 * margin - od - 10.0), 12.0)
        vh = max(min(H * 0.45, H - 2 * wall - 12.0), 6.0)
        cols = max(int(vw / 6.5), 2)
        vz = min(max(p["vent_z"], wall + vh / 2 + 4.0), H - vh / 2 - 5.0)
        lines += [
            "",
            "# Y=-W/2 侧面：散热格栅",
            f"vent = vent_grille({_g(vw)}, {_g(vh)}, cols={cols}, rows=1, slot_w=2.5, gap=3.5, depth=WALL * 5)",
            f"vent = vent.translate((0, -W / 2, {_g(vz)}))",
            "result = result - vent",
        ]
    return "\n".join(lines) + "\n"


def _pe_plain(p):
    return "\n".join([
        "from build123d import *",
        "from cadlib import *",
        "",
        "# ── 圆角空心外壳（mm）──",
        f"L = {_g(p['L'])}",
        f"W = {_g(p['W'])}",
        f"H = {_g(p['H'])}",
        f"WALL = {_g(p['wall'])}",
        f"FLOOR = {_g(p['floor'])}",
        f"CORNER_R = {_g(p['corner_r'])}",
        "",
        "result = shell(L, W, H, wall=WALL, corner_r=CORNER_R, floor=FLOOR)",
        "",
    ])


def _pe_closed(p):
    return "\n".join([
        "from build123d import *",
        "from cadlib import *",
        "",
        "# ── 闭合外壳（外壳 + 带止口顶盖，mm）──",
        f"L = {_g(p['L'])}",
        f"W = {_g(p['W'])}",
        f"H = {_g(p['H'])}",
        f"WALL = {_g(p['wall'])}",
        f"CORNER_R = {_g(p['corner_r'])}",
        f"LIP = {_g(p['lip'])}          # 止口厚",
        f"LIP_H = {_g(p['lip_height'])}       # 止口高",
        f"CLEARANCE = {_g(p['clearance'])}    # 止口单边间隙",
        "",
        "result = closed_enclosure(L, W, H, wall=WALL, corner_r=CORNER_R, lip=LIP, lip_height=LIP_H, clearance=CLEARANCE)",
        "",
    ])


# ─────────────────────────────── 钣金 ───────────────────────────────

def _sm_box(p):
    L, W, H, t, R = p["L"], p["W"], p["H"], p["t"], p["bend_r"]
    margin = max(p["margin"], 2 * t + R + 4.0)
    pts = []
    if p["holes"] == "2":
        pts = [(L / 2 - margin, 0.0), (-(L / 2 - margin), 0.0)]
    elif p["holes"] == "4":
        pts = [(L / 2 - margin, W / 2 - margin), (-(L / 2 - margin), W / 2 - margin),
               (L / 2 - margin, -(W / 2 - margin)), (-(L / 2 - margin), -(W / 2 - margin))]
    # 保证底板区有足够位置放孔：折弯半宽 R+t 以内的孔会被折弯区吃掉
    half = R + t
    pts = [(x, y) for x, y in pts if abs(x) <= L / 2 - half - 2 and abs(y) <= W / 2 - half - 2]
    lines = [
        "from build123d import *",
        "from sheetlib import *",
        "",
        "# ── 钣金盒体（mm）──",
        f"L = {_g(L)}          # 长（X，外轮廓）",
        f"W = {_g(W)}          # 宽（Y，外轮廓）",
        f"H = {_g(H)}          # 高（Z，含底板厚度）",
        f"T = {_g(t)}           # 板厚",
        f"BEND_R = {_g(R)}      # 内折弯半径",
        f"K_FACTOR = {_g(p['k_factor'])}   # 折弯系数（钢 0.40 / 铝 0.42 / 铜 0.44）",
        f"HOLE_D = {_g(p['hole_d'])}",
        "",
        "result = sheet_box(L, W, H, t=T, bend_r=BEND_R)",
    ]
    if pts:
        lines += ["", "# 底板安装孔", f"BOT_XY = {[(round(x, 2), round(y, 2)) for x, y in pts]}"]
        lines += ["for x, y in BOT_XY:", "    result = result - Cylinder(HOLE_D / 2, T + 4, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, -1))"]
    lines += [
        "",
        "# 钣金展开图（供导出 DXF / SVG 下料）",
        f"BOT_HOLES = {{\"round\": [(HOLE_D, x, y) for x, y in {[(round(x, 2), round(y, 2)) for x, y in pts]}]}}",
        "flat, FLAT_INFO = sheet_box_flat(L, W, H, t=T, bend_r=BEND_R, k_factor=K_FACTOR, holes=BOT_HOLES, return_dict=True)",
        "",
    ]
    return "\n".join(lines)


def _sm_lid(p):
    L, W, t, r = p["L"], p["W"], p["t"], p["corner_r"]
    margin = max(p["margin"], 2 * t + r + 2.0)
    pts = []
    if p["holes"] in ("2", "4"):
        ys = [0.0] if p["holes"] == "2" else [W / 2 - margin, -(W / 2 - margin)]
        pts = [(L / 2 - margin, y) for y in ys] + [(-(L / 2 - margin), y) for y in ys]
    return "\n".join([
        "from build123d import *",
        "from sheetlib import *",
        "",
        "# ── 钣金盖板（mm）──",
        f"L = {_g(L)}",
        f"W = {_g(W)}",
        f"T = {_g(t)}",
        f"CORNER_R = {_g(r)}",
        f"HOLE_D = {_g(p['hole_d'])}",
        f"HOLE_XY = {[(round(x, 2), round(y, 2)) for x, y in pts]}",
        "",
        "result = sheet_lid(L, W, t=T, corner_r=CORNER_R, holes=[(HOLE_D, x, y) for x, y in HOLE_XY])",
        "",
    ])


def _bend_common(kind, p):
    L, D, H, t, R = p["L"], p["D"], p["H"], p["t"], p["bend_r"]
    m = max(p["margin"], 2 * t + R + 4.0)
    bx = L / 2 - m
    base_holes = []
    wall_holes = []
    if p["holes"] in ("2", "4"):
        base_holes.append((bx, -(D / 2 - m)))
        base_holes.append((-bx, -(D / 2 - m)))
        if p["holes"] == "4" and D - 2 * m > 2 * t + R + 20:
            base_holes.append((bx, -(D / 2 - m) + 12.0))
            base_holes.append((-bx, -(D / 2 - m) + 12.0))
        if H - m - 8 > t + R:
            wall_holes.append((bx, H - m))
            wall_holes.append((-bx, H - m))
    fn = "bend_bracket" if kind == "l" else "u_bracket"
    title = "L 形折弯钣金件" if kind == "l" else "U 形折弯钣金件"
    return "\n".join([
        "from build123d import *",
        "from sheetlib import *",
        "import gb",
        "",
        f"# ── {title}（mm）──",
        f"L = {_g(L)}          # 长（X）",
        f"D = {_g(D)}          # 深（Y，总宽）",
        f"H = {_g(H)}          # 高（Z）",
        f"T = {_g(t)}           # 板厚",
        f"BEND_R = {_g(R)}      # 内折弯半径",
        f"BOLT = \"{p['bolt']}\"",
        "HOLE = gb.clearance(BOLT)",
        "",
        f"result = {fn}(L, D, H, t=T, bend_r=BEND_R,",
        f"    base_holes=[(HOLE, x, y) for x, y in {[(round(x, 2), round(y, 2)) for x, y in base_holes]}],",
        f"    wall_holes=[(HOLE, x, z) for x, z in {[(round(x, 2), round(z, 2)) for x, z in wall_holes]}])",
        "",
    ])


def _sm_lbracket(p):
    return _bend_common("l", p)


def _sm_ubracket(p):
    return _bend_common("u", p)


# ─────────────────────────────── 机械零件 ───────────────────────────────

def _mech_flange(p):
    return "\n".join([
        "from build123d import *",
        "from mechlib import *",
        "import gb",
        "",
        "# ── 带颈法兰盘（mm）──",
        f"OD = {_g(p['od'])}          # 法兰外径",
        f"THK = {_g(p['thk'])}        # 法兰厚度",
        f"BORE = {_g(p['bore'])}      # 中心通孔",
        f"HUB_D = {_g(p['hub_d'])}     # 颈部外径（0=无颈部）",
        f"HUB_H = {_g(p['hub_h'])}     # 颈部高出法兰面的高度",
        f"PCD = {_g(p['pcd'])}       # 螺栓孔分布圆直径",
        f"NBOLT = {int(p['n_bolts'])}",
        f"BOLT = \"{p['bolt']}\"",
        f"NECK_R = {_g(p['neck_r'])}",
        f"CHAMFER = {_g(p['chamfer'])}",
        "",
        "result = flange(OD, THK, BORE, pcd=PCD, n_bolts=NBOLT, bolt_d=gb.clearance(BOLT),",
        "                hub_d=HUB_D, hub_h=HUB_H, neck_r=NECK_R, outer_chamfer=CHAMFER)",
        "",
    ])


def _mech_shaft(p):
    return "\n".join([
        "from build123d import *",
        "from mechlib import *",
        "import gb",
        "",
        "# ── 阶梯轴（mm，从下往上）──",
        f"D1 = {_g(p['d1'])};  L1 = {_g(p['l1'])}",
        f"D2 = {_g(p['d2'])};  L2 = {_g(p['l2'])}",
        f"D3 = {_g(p['d3'])};  L3 = {_g(p['l3'])}     # D3=0 表示两段",
        f"CHAMFER = {_g(p['chamfer'])}",
        f"KEYWAY = {bool(p['keyway'])}",
        f"KEYWAY_LEN = {_g(p['keyway_len'])}",
        "",
        "DIAS = [D1, D2]",
        "LENS = [L1, L2]",
        "if D3 > 0 and L3 > 0:",
        "    DIAS.append(D3)",
        "    LENS.append(L3)",
        "",
        "KW = None",
        "if KEYWAY:",
        "    w, h, t1, t2 = gb.keyway_for(D1)",
        "    KW = {\"segment\": 0, \"width\": w, \"depth\": t1, \"length\": min(KEYWAY_LEN, L1 - 4.0)}",
        "",
        "result = stepped_shaft(DIAS, LENS, chamfer_c=CHAMFER, keyway=KW)",
        "",
    ])


def _mech_gear(p):
    return "\n".join([
        "from build123d import *",
        "from mechlib import *",
        "",
        "# ── 渐开线直齿圆柱齿轮（mm）──",
        f"MODULE = {_g(p['module'])}      # 模数",
        f"TEETH = {int(p['teeth'])}        # 齿数",
        f"WIDTH = {_g(p['width'])}       # 齿宽",
        f"BORE = {_g(p['bore'])}        # 中心孔（0=实心）",
        f"HUB_D = {_g(p['hub_d'])}       # 轮毂外径（0=无轮毂）",
        f"HUB_H = {_g(p['hub_h'])}       # 轮毂高出齿宽",
        f"PA = {_g(p['pressure_angle'])}         # 压力角（度）",
        "",
        "result = spur_gear(MODULE, TEETH, WIDTH, bore=BORE, hub_d=HUB_D, hub_h=HUB_H, pressure_angle=PA)",
        "",
    ])


def _mech_pulley(p):
    return "\n".join([
        "from build123d import *",
        "from mechlib import *",
        "import gb",
        "",
        "# ── V 带轮（mm）──",
        f"OD = {_g(p['od'])}",
        f"WIDTH = {_g(p['width'])}",
        f"BORE = {_g(p['bore'])}",
        f"GROOVES = {int(p['grooves'])}",
        f"G_DEPTH = {_g(p['groove_depth'])}",
        f"G_WIDTH = {_g(p['groove_width'])}",
        f"HUB_D = {_g(p['hub_d'])}",
        f"HUB_H = {_g(p['hub_h'])}",
        f"V_ANGLE = {_g(p['v_angle'])}",
        f"KEYWAY = {bool(p['keyway'])}",
        "",
        "kw = (gb.keyway_for(BORE)[0] if KEYWAY else None)",
        "result = pulley(OD, WIDTH, BORE, grooves=GROOVES, groove_depth=G_DEPTH, groove_width=G_WIDTH,",
        "                hub_d=HUB_D, hub_h=HUB_H, v_angle=V_ANGLE, bore_keyway=kw)",
        "",
    ])


def _mech_coupling(p):
    return "\n".join([
        "from build123d import *",
        "from mechlib import *",
        "",
        "# ── 夹紧式联轴器（mm）──",
        f"OD = {_g(p['od'])}",
        f"LENGTH = {_g(p['length'])}",
        f"BORE = {_g(p['bore'])}",
        f"SLIT = {_g(p['slit'])}",
        f"SCREW_D = {_g(p['screw_d'])}",
        "",
        "result = coupling(OD, LENGTH, BORE, slit=SLIT, screw_d=SCREW_D)",
        "",
    ])


def _mech_bushing(p):
    return "\n".join([
        "from build123d import *",
        "from mechlib import *",
        "",
        "# ── 轴套 / 衬套（mm）──",
        f"OD = {_g(p['od'])}",
        f"ID = {_g(p['id'])}",
        f"LENGTH = {_g(p['length'])}",
        f"FLANGE_OD = {_g(p['flange_od'])}    # 0=无凸缘",
        f"FLANGE_T = {_g(p['flange_t'])}",
        f"CHAMFER = {_g(p['chamfer'])}",
        "",
        "result = bushing(OD, ID, LENGTH, flange_od=FLANGE_OD, flange_t=FLANGE_T, chamfer_c=CHAMFER)",
        "",
    ])


def _mech_bearing_block(p):
    return "\n".join([
        "from build123d import *",
        "from mechlib import *",
        "",
        "# ── 立式轴承座（mm）──",
        f"MODEL = \"{p['bearing']}\"     # 轴承型号",
        f"LENGTH = {_g(p['length'])}",
        f"WIDTH = {_g(p['width'])}",
        f"BASE_H = {_g(p['base_h'])}",
        f"WALL = {_g(p['wall'])}",
        f"BOLT = \"{p['bolt']}\"",
        f"BOLT_MARGIN = {_g(p['margin'])}",
        "",
        "result = bearing_block(MODEL, length=LENGTH, width=WIDTH, base_h=BASE_H, wall=WALL, bolt=BOLT, bolt_margin=BOLT_MARGIN)",
        "",
    ])


def _mech_heat_sink(p):
    return "\n".join([
        "from build123d import *",
        "from mechlib import *",
        "",
        "# ── 散热片（mm）──",
        f"BASE_L = {_g(p['base_l'])}",
        f"BASE_W = {_g(p['base_w'])}",
        f"BASE_T = {_g(p['base_t'])}",
        f"FIN_H = {_g(p['fin_h'])}",
        f"FIN_COUNT = {int(p['fin_count'])}",
        f"FIN_T = {_g(p['fin_t'])}",
        "",
        "result = heat_sink(BASE_L, BASE_W, BASE_T, FIN_H, FIN_COUNT, FIN_T)",
        "",
    ])


def _mech_nut(p):
    return "\n".join([
        "from build123d import *",
        "from mechlib import *",
        "import gb",
        "",
        "# ── 六角螺母（mm）──",
        f"THREAD = \"{p['thread']}\"",
        f"THICKNESS = {_g(p['thickness'])}   # 0 = 按 GB 标准",
        f"ACROSS = {_g(p['across'])}        # 0 = 按 GB 标准",
        "",
        "result = hex_nut(THREAD, thickness=(THICKNESS or None), across=(ACROSS or None))",
        "",
    ])


def _mech_washer(p):
    return "\n".join([
        "from build123d import *",
        "from mechlib import *",
        "",
        "# ── 平垫圈（mm）──",
        f"OD = {_g(p['od'])}",
        f"ID = {_g(p['id'])}",
        f"T = {_g(p['t'])}",
        "",
        "result = washer(OD, ID, T)",
        "",
    ])


def _mech_spacer(p):
    return "\n".join([
        "from build123d import *",
        "from mechlib import *",
        "",
        "# ── 隔套（mm）──",
        f"OD = {_g(p['od'])}",
        f"ID = {_g(p['id'])}",
        f"LENGTH = {_g(p['length'])}",
        "",
        "result = spacer(OD, ID, LENGTH)",
        "",
    ])


# ─────────────────────────────── 支架 ───────────────────────────────

def _br_l(p):
    W, D, H, t = p["W"], p["D"], p["H"], p["t"]
    m = max(p["margin"], 2 * t + p["corner_r"] + 4.0)
    bx = W / 2 - m
    lines = [
        "from build123d import *",
        "from mechlib import *",
        "import gb",
        "",
        "# ── L 形安装支架（mm）──",
        f"W = {_g(W)}            # 宽度（X）",
        f"D = {_g(D)}            # 底板深度（Y）",
        f"H = {_g(H)}            # 总高（Z，含底板厚度）",
        f"T = {_g(t)}             # 板厚",
        f"CORNER_R = {_g(p['corner_r'])}",
        f"GUSSET = {bool(p['gusset'])}",
        f"BOLT = \"{p['bolt']}\"",
        "HOLE = gb.clearance(BOLT)",
        f"BX = {_g(bx)}",
        f"BY = {_g(-(D / 2 - m))}",
        f"WZ = {_g(H - m)}",
    ]
    if p["slots"]:
        sl = round({"M3": 7.0, "M4": 8.0, "M5": 10.0, "M6": 13.0, "M8": 16.0, "M10": 20.0}.get(p["bolt"], 12.0), 1)
        lines += [
            f"SLOT_L = {_g(sl)}",
            "base_holes = []",
            "base_slots = [(\"slot\", HOLE, SLOT_L, -BX, BY, \"y\"), (\"slot\", HOLE, SLOT_L, BX, BY, \"y\")]",
        ]
    elif p["base_holes"]:
        lines += ["base_holes = [(HOLE, -BX, BY), (HOLE, BX, BY)]", "base_slots = []"]
    else:
        lines += ["base_holes = []", "base_slots = []"]
    if p["wall_holes"]:
        lines += ["wall_holes = [(HOLE, -BX, WZ), (HOLE, BX, WZ)]"]
    else:
        lines += ["wall_holes = []"]
    lines += [
        "",
        "result = l_bracket(W, D, H, t=T, corner_r=CORNER_R, gusset=GUSSET,",
        "                   base_holes=base_holes, base_slots=base_slots, wall_holes=wall_holes)",
        "",
    ]
    return "\n".join(lines)


def _br_plate(p):
    L, W, T, r, m = p["L"], p["W"], p["T"], p["corner_r"], max(p["margin"], 8.0)
    if p["holes"] == "4":
        pts = [(L / 2 - m, W / 2 - m), (-(L / 2 - m), W / 2 - m), (L / 2 - m, -(W / 2 - m)), (-(L / 2 - m), -(W / 2 - m))]
        pcd = 0.0
    else:
        n = int(p["holes"])
        pcd = min(L, W) - 2 * m
        pts = [(round(pcd / 2 * math.cos(2 * math.pi * i / n), 2), round(pcd / 2 * math.sin(2 * math.pi * i / n), 2)) for i in range(n)]
    return "\n".join([
        "from build123d import *",
        "from cadlib import rounded_box",
        "import gb",
        "",
        "# ── 安装底板（mm）──",
        f"L = {_g(L)}",
        f"W = {_g(W)}",
        f"T = {_g(T)}",
        f"CORNER_R = {_g(r)}",
        f"BOLT = \"{p['bolt']}\"",
        "HOLE = gb.clearance(BOLT)",
        f"HOLE_XY = {pts}",
        f"CENTER_D = {_g(p['center_d'])}",
        "",
        "result = rounded_box(L, W, T, corner_r=CORNER_R, z0=0)",
        "for x, y in HOLE_XY:",
        "    result = result - Cylinder(HOLE / 2, T + 4, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, -1))",
        "if CENTER_D > 0:",
        "    result = result - Cylinder(CENTER_D / 2, T + 4, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -1))",
        "",
    ])


# ─────────────────────────────── 通用 ───────────────────────────────

def _gen_phone_stand(p):
    return "\n".join([
        "from build123d import *",
        "from cadlib import *",
        "",
        "# ── 桌面手机支架（mm）──",
        f"W = {_g(p['W'])}          # 宽度（X）",
        f"D = {_g(p['D'])}          # 底座深度（Y）",
        f"T = {_g(p['T'])}           # 底座厚度",
        f"CORNER_R = {_g(p['corner_r'])}    # 底座圆角",
        f"LIP_H = {_g(p['lip_h'])}      # 前挡边高度",
        f"LIP_T = {_g(p['lip_t'])}       # 前挡边厚度",
        f"BACK_H = {_g(p['back_h'])}     # 靠背长度",
        f"BACK_T = {_g(p['back_t'])}      # 靠背厚度",
        f"TILT = {_g(p['tilt'])}       # 靠背后仰角度（度）",
        "",
        "base = rounded_box(W, D, T, corner_r=CORNER_R, z0=0)",
        "lip = rounded_box(W, LIP_T, LIP_H, corner_r=4.0, z0=0).translate((0, -D / 2 + LIP_T / 2, T - 1))",
        "back = rounded_box(W, BACK_T, BACK_H, corner_r=4.0, z0=0)",
        "back = back.rotate(Axis.X, -TILT).translate((0, 14.0, T - 2))",
        "result = base + lip + back",
        "",
        "# 底部两个充电线过线缺口",
        "for sx in (-22.0, 22.0):",
        "    result = result - Box(14, LIP_T + 2, 10).translate((sx, -D / 2 + LIP_T / 2, T + 2))",
        "",
    ])


def _gen_tray(p):
    L, W, H, wall, r = p["L"], p["W"], p["H"], p["wall"], p["corner_r"]
    nx, ny = int(p["nx"]), int(p["ny"])
    return "\n".join([
        "from build123d import *",
        "from cadlib import *",
        "",
        "# ── 多格收纳托盘（mm）──",
        f"L = {_g(L)}",
        f"W = {_g(W)}",
        f"H = {_g(H)}",
        f"WALL = {_g(wall)}",
        f"CORNER_R = {_g(r)}",
        f"NX = {nx}      # X 方向格数",
        f"NY = {ny}      # Y 方向格数",
        "",
        "outer = rounded_box(L, W, H, corner_r=CORNER_R, z0=0)",
        "inner = rounded_box(L - 2 * WALL, W - 2 * WALL, H - WALL + 0.5,",
        "                    corner_r=max(CORNER_R - WALL, 0.5), z0=WALL)",
        "result = outer - inner",
        "for i in range(1, NX):",
        "    x = -L / 2 + i * L / NX",
        "    result = result + Box(WALL, W - 2 * WALL + 1.0, H - WALL, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, 0, WALL))",
        "for j in range(1, NY):",
        "    y = -W / 2 + j * W / NY",
        "    result = result + Box(L - 2 * WALL + 1.0, WALL, H - WALL, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, y, WALL))",
        "",
    ])



# ─────────────────────────────── 标准件（紧固件 / 传动 / 密封） ───────────────────────────────

_SHCS = {"M3": (5.5, 3.0, 2.5), "M4": (7.0, 4.0, 3.0), "M5": (8.5, 5.0, 4.0), "M6": (10.0, 6.0, 5.0),
         "M8": (13.0, 8.0, 6.0), "M10": (16.0, 10.0, 8.0), "M12": (18.0, 12.0, 10.0)}
_HEXB = {"M3": (5.5, 2.0), "M4": (7.0, 2.8), "M5": (8.0, 3.5), "M6": (10.0, 4.0), "M8": (13.0, 5.3),
         "M10": (16.0, 6.4), "M12": (18.0, 7.5), "M16": (24.0, 10.0), "M20": (30.0, 12.5)}
_BEARING_MODELS = ["608", "607", "606", "609", "625", "626", "627", "628", "688", "6000", "6001", "6002", "6003",
                   "6200", "6201", "6202", "6203", "6204", "6205", "6206", "6300", "6800", "6900"]


def _mech_shcs(p):
    thread = p["thread"].upper()
    hd, hk, hexs = _SHCS.get(thread, _SHCS["M6"])
    d = float(thread[1:])
    return "\n".join([
        "from build123d import *",
        "import math",
        "",
        "# ── 内六角圆柱头螺钉 %s×%s（GB/T 70.1，简化：头部倒角省略）──" % (thread, _g(p["length"])),
        f"D = {_g(d)}          # 螺纹公称直径",
        f"LENGTH = {_g(p['length'])}     # 螺杆长度（不含头）",
        f"HEAD_D = {_g(hd)}    # 头部直径",
        f"HEAD_K = {_g(hk)}     # 头部高度",
        f"SOCKET_S = {_g(hexs)}    # 内六角对边宽",
        "",
        "head = Cylinder(HEAD_D / 2, HEAD_K, align=(Align.CENTER, Align.CENTER, Align.MIN))",
        "shank = Cylinder(D / 2, LENGTH, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, HEAD_K))",
        "socket = extrude(RegularPolygon(SOCKET_S / math.sqrt(3.0), 6), amount=HEAD_K * 0.62 + 0.5).translate((0, 0, HEAD_K - HEAD_K * 0.62))",
        "result = head + shank - socket",
        "",
    ])


def _mech_hex_bolt(p):
    thread = p["thread"].upper()
    hs, hk = _HEXB.get(thread, _HEXB["M6"])
    d = float(thread[1:])
    return "\n".join([
        "from build123d import *",
        "import math",
        "",
        "# ── 六角头螺栓 %s×%s（GB/T 5782，简化：螺纹省略）──" % (thread, _g(p["length"])),
        f"D = {_g(d)}          # 螺纹公称直径",
        f"LENGTH = {_g(p['length'])}     # 螺杆长度（不含头）",
        f"HEAD_S = {_g(hs)}    # 六角对边宽",
        f"HEAD_K = {_g(hk)}     # 头部高度",
        "",
        "head = extrude(RegularPolygon(HEAD_S / math.sqrt(3.0), 6), amount=HEAD_K)",
        "shank = Cylinder(D / 2, LENGTH, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, HEAD_K))",
        "result = head + shank",
        "",
    ])


def _mech_pin(p):
    return "\n".join([
        "from build123d import *",
        "",
        "# ── 圆柱销（GB/T 119.1）──",
        f"D = {_g(p['d'])}      # 直径",
        f"LENGTH = {_g(p['length'])}    # 长度",
        f"CHAMFER_C = {_g(p['chamfer'])}   # 端部倒角",
        "",
        "result = Cylinder(D / 2, LENGTH, align=(Align.CENTER, Align.CENTER, Align.MIN))",
        "if CHAMFER_C > 0:",
        "    result = chamfer(result.edges().group_by(Axis.Z)[0], CHAMFER_C)",
        "    result = chamfer(result.edges().group_by(Axis.Z)[-1], CHAMFER_C)",
        "",
    ])


def _mech_key(p):
    return "\n".join([
        "from build123d import *",
        "",
        "# ── 普通平键 A 型（GB/T 1096，双圆头）──",
        f"WIDTH = {_g(p['b'])}    # 键宽 b",
        f"HEIGHT = {_g(p['h'])}   # 键高 h",
        f"LENGTH = {_g(p['length'])}   # 键长 L",
        "",
        "result = extrude(SlotOverall(LENGTH, WIDTH), amount=HEIGHT)",
        "",
    ])


def _mech_oring(p):
    return "\n".join([
        "from build123d import *",
        "",
        "# ── O 形密封圈（GB/T 3452.1）──",
        f"ID = {_g(p['id'])}       # 内径",
        f"CS = {_g(p['cs'])}      # 线径（截面直径）",
        "",
        "result = Torus(ID / 2 + CS / 2, CS / 2)",
        "",
    ])


def _mech_spring(p):
    turns = int(p["turns"])
    return "\n".join([
        "from build123d import *",
        "",
        "# ── 圆柱螺旋压缩弹簧（等节距，两端并紧磨平省略）──",
        f"OD = {_g(p['od'])}      # 外径",
        f"WIRE = {_g(p['wire'])}    # 线径",
        f"PITCH = {_g(p['pitch'])}   # 节距",
        f"TURNS = {turns}      # 圈数",
        "",
        "R = (OD - WIRE) / 2",
        "helix = Helix(pitch=PITCH, height=PITCH * TURNS, radius=R)",
        "section = Plane(origin=helix @ 0, x_dir=(1, 0, 0), z_dir=helix % 0) * Circle(WIRE / 2)",
        "result = sweep(section, path=helix)",
        "",
    ])


def _mech_bearing(p):
    model = p["model"]
    return "\n".join([
        "from build123d import *",
        "import math",
        "import gb",
        "",
        "# ── 深沟球轴承（GB/T 276 简化外形：内外圈 + 钢球）──",
        f'MODEL = "{model}"',
        "D_IN, D_OUT, WIDTH = gb.bearing(MODEL)",
        "BALL_D = (D_OUT - D_IN) * 0.28    # 钢球直径估算",
        "PITCH_R = (D_IN + D_OUT) / 4.0    # 钢球分布圆半径",
        "IN_OD = 2.0 * (PITCH_R - BALL_D * 0.30)",
        "OUT_ID = 2.0 * (PITCH_R + BALL_D * 0.30)",
        "",
        "inner = Cylinder(IN_OD / 2, WIDTH, align=(Align.CENTER, Align.CENTER, Align.MIN)) - Cylinder(D_IN / 2, WIDTH + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -1))",
        "outer = Cylinder(D_OUT / 2, WIDTH, align=(Align.CENTER, Align.CENTER, Align.MIN)) - Cylinder(OUT_ID / 2, WIDTH + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -1))",
        "result = inner + outer",
        "n_balls = max(6, int(math.pi * PITCH_R / (BALL_D * 1.18)))",
        "for i in range(n_balls):",
        "    a = 2 * math.pi * i / n_balls",
        "    result = result + Sphere(BALL_D / 2).translate((PITCH_R * math.cos(a), PITCH_R * math.sin(a), WIDTH / 2))",
        "",
    ])


def _mech_collar_tpl(p):
    return _mech_collar({**p, "screw_d": gb.tap_drill(p["screw"])})


def _mech_collar(p):
    return "\n".join([
        "from build123d import *",
        "",
        "# ── 轴环 / 固定环（带径向紧定螺钉孔）──",
        f"BORE = {_g(p['bore'])}    # 轴孔直径",
        f"OD = {_g(p['od'])}      # 外径",
        f"LENGTH = {_g(p['length'])}    # 轴向长度",
        f"SCREW_D = {_g(p['screw_d'])}   # 紧定螺钉底孔直径",
        "",
        "result = Cylinder(OD / 2, LENGTH, align=(Align.CENTER, Align.CENTER, Align.MIN))",
        "result = result - Cylinder(BORE / 2, LENGTH + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -1))",
        "result = result - Cylinder(SCREW_D / 2, OD + 4, rotation=(0, 90, 0)).translate((0, 0, LENGTH / 2))",
        "",
    ])


def _mech_hinge(p):
    return "\n".join([
        "from build123d import *",
        "",
        "# ── 合页铰链（两片合页 + 卷筒 + 销轴，简化）──",
        f"LENGTH = {_g(p['length'])}   # 合页长度（Y 向，铰链轴向）",
        f"LEAF_W = {_g(p['leaf_w'])}   # 单片合页宽度（X 向）",
        f"THICK = {_g(p['thick'])}    # 合页片厚度",
        f"KNUCKLE_OD = {_g(p['knuckle_od'])}   # 卷筒外径",
        f"PIN_D = {_g(p['pin_d'])}    # 销轴直径",
        f"HOLE_D = {_g(p['hole_d'])}    # 安装孔径",
        f"HOLES = {bool(p['holes'])}",
        "",
        "R = KNUCKLE_OD / 2",
        "leaf1 = Box(LEAF_W, LENGTH, THICK, align=(Align.MIN, Align.CENTER, Align.MIN))",
        "leaf2 = Box(LEAF_W, LENGTH, THICK, align=(Align.MAX, Align.CENTER, Align.MIN))",
        "b1 = Cylinder(R, LENGTH / 2, rotation=(-90, 0, 0)).translate((0, LENGTH / 4, THICK / 2))",
        "b2 = Cylinder(R, LENGTH / 2, rotation=(-90, 0, 0)).translate((0, -LENGTH / 4, THICK / 2))",
        "body = leaf1 + leaf2 + b1 + b2",
        "if HOLES:",
        "    for sx in (1, -1):",
        "        for sy in (1, -1):",
        "            body = body - Cylinder(HOLE_D / 2, THICK + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((sx * LEAF_W * 0.6, sy * LENGTH * 0.28, -1))",
        "pin = Cylinder(PIN_D / 2, LENGTH + 2, rotation=(-90, 0, 0)).translate((0, 0, THICK / 2))",
        "head = Cylinder(PIN_D * 0.9, PIN_D * 0.8, rotation=(-90, 0, 0)).translate((0, -LENGTH / 2 - PIN_D * 0.4, THICK / 2))",
        "result = body + pin + head",
        "",
    ])


def _mech_leveling_foot(p):
    thread = p["thread"].upper()
    return "\n".join([
        "from build123d import *",
        "import math",
        "import gb",
        "",
        "# ── 调节脚杯（底座 + 螺杆 + 六角锁紧螺母，简化）──",
        f'THREAD = "{thread}"',
        "D = float(THREAD[1:])",
        f"BASE_D = {_g(p['base_d'])}   # 底座直径",
        f"BASE_H = {_g(p['base_h'])}   # 底座高度",
        f"STUD_LEN = {_g(p['stud_len'])}  # 螺杆长度",
        "NUT_S, NUT_M = gb.HEX_NUT[THREAD]",
        "",
        "base = Cylinder(BASE_D / 2, BASE_H, align=(Align.CENTER, Align.CENTER, Align.MIN))",
        "stud = Cylinder(D / 2, STUD_LEN, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, BASE_H))",
        "nut = extrude(RegularPolygon(NUT_S / math.sqrt(3.0), 6), amount=NUT_M).translate((0, 0, BASE_H + STUD_LEN * 0.3))",
        "nut = nut - Cylinder(D / 2 + 0.05, NUT_M + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, BASE_H + STUD_LEN * 0.3 - 1))",
        "result = base + stud + nut",
        "",
    ])


def _mech_handle_u(p):
    return "\n".join([
        "from build123d import *",
        "",
        "# ── U 型拉手（圆棒弯折，直角简化）──",
        f"SPAN = {_g(p['span'])}    # 两立柱中心距",
        f"HEIGHT = {_g(p['height'])}   # 拉手高度",
        f"BAR_D = {_g(p['bar_d'])}    # 圆棒直径",
        "",
        "post1 = Cylinder(BAR_D / 2, HEIGHT, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((SPAN / 2, 0, 0))",
        "post2 = Cylinder(BAR_D / 2, HEIGHT, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((-SPAN / 2, 0, 0))",
        "bar = Cylinder(BAR_D / 2, SPAN + BAR_D, rotation=(0, 90, 0)).translate((0, 0, HEIGHT))",
        "pad1 = Cylinder(BAR_D * 0.9, 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((SPAN / 2, 0, 0))",
        "pad2 = Cylinder(BAR_D * 0.9, 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((-SPAN / 2, 0, 0))",
        "result = post1 + post2 + bar + pad1 + pad2",
        "",
    ])


def _mech_timing_pulley(p):
    return "\n".join([
        "from build123d import *",
        "",
        "# ── 同步带轮（简化直齿形，圆弧齿省略为矩形齿）──",
        f"OD = {_g(p['od'])}       # 齿顶圆直径",
        f"WIDTH = {_g(p['width'])}    # 轮宽",
        f"TEETH = {int(p['teeth'])}     # 齿数",
        f"TOOTH_W = {_g(p['tooth_w'])}   # 齿宽（周向）",
        f"TOOTH_H = {_g(p['tooth_h'])}   # 齿高",
        f"BORE = {_g(p['bore'])}     # 轴孔直径",
        f"HUB_D = {_g(p['hub_d'])}    # 轮毂直径（0=无）",
        f"HUB_H = {_g(p['hub_h'])}    # 轮毂每侧凸出",
        "",
        "ROOT_R = max(OD / 2 - TOOTH_H, BORE / 2 + 2.0)",
        "body = Cylinder(ROOT_R, WIDTH, align=(Align.CENTER, Align.CENTER, Align.MIN))",
        "for i in range(TEETH):",
        "    a = 360.0 * i / TEETH",
        "    tooth = Box(TOOTH_W, TOOTH_H + 2.0, WIDTH, align=(Align.CENTER, Align.MIN, Align.MIN)).translate((ROOT_R - 1.0, 0, 0)).rotate(Axis.Z, a)",
        "    body = body + tooth",
        "body = body - Cylinder(BORE / 2, WIDTH + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -1))",
        "if HUB_D > 0 and HUB_H > 0:",
        "    HUB_D = min(HUB_D, 2 * ROOT_R - 2.0)",
        "    hub = Cylinder(HUB_D / 2, WIDTH + 2 * HUB_H, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -HUB_H))",
        "    hub = hub - Cylinder(BORE / 2, WIDTH + 2 * HUB_H + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -HUB_H - 1))",
        "    body = body + hub",
        "result = body",
        "",
    ])


def _mech_circlip(p):
    return "\n".join([
        "from build123d import *",
        "",
        "# ── 轴用弹性挡圈（GB/T 894 简化：开口圆环）──",
        f"ID = {_g(p['id'])}      # 内径（轴径 + 约 0.2）",
        f"OD = {_g(p['od'])}      # 外径",
        f"THICK = {_g(p['thick'])}   # 厚度",
        f"GAP = {_g(p['gap'])}     # 开口宽度",
        "",
        "ring = Cylinder(OD / 2, THICK, align=(Align.CENTER, Align.CENTER, Align.MIN))",
        "ring = ring - Cylinder(ID / 2, THICK + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -1))",
        "gap_len = (OD - ID) / 2.0 + 4.0",
        "cut = Box(gap_len, GAP, THICK + 2).translate((ID / 2.0 + gap_len / 2.0 - 2.0, 0, THICK / 2))",
        "result = ring - cut",
        "",
    ])


def _mech_tnut(p):
    thread = p["thread"].upper()
    return "\n".join([
        "from build123d import *",
        "import gb",
        "",
        "# ── T 型螺母（铝型材/3D 打印用锤子螺母，简化）──",
        f'THREAD = "{thread}"',
        "HOLE = gb.tap_drill(THREAD)",
        f"LENGTH = {_g(p['length'])}   # 长（沿型材槽方向）",
        f"WIDTH = {_g(p['width'])}    # 宽（槽宽）",
        f"FLANGE_T = {_g(p['flange_t'])}  # 法兰厚",
        f"BOSS_H = {_g(p['boss_h'])}   # 凸台高",
        "",
        "flange = Box(LENGTH, WIDTH, FLANGE_T, align=(Align.CENTER, Align.CENTER, Align.MIN))",
        "boss = Box(LENGTH * 0.55, WIDTH * 0.55, BOSS_H, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, FLANGE_T))",
        "body = flange + boss",
        "body = body - Cylinder(HOLE / 2, FLANGE_T + BOSS_H + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -1))",
        "result = body",
        "",
    ])


def _mech_standoff(p):
    thread = p["thread"].upper()
    return "\n".join([
        "from build123d import *",
        "import math",
        "import gb",
        "",
        "# ── 六角隔离柱（外六角 + 通孔/攻丝底孔，简化无螺纹）──",
        f'THREAD = "{thread}"',
        f'STYLE = "{p["style"]}"',
        "D = float(THREAD[1:])",
        f"ACROSS = {_g(p['across'])}",
        f"LENGTH = {_g(p['length'])}",
        "if ACROSS <= 0 or ACROSS < D * 1.4:",
        "    ACROSS = D * 1.75 + 0.5",
        'HOLE_D = gb.tap_drill(THREAD) if STYLE == "tap" else gb.clearance(THREAD)',
        "",
        "body = extrude(RegularPolygon(ACROSS / math.sqrt(3.0), 6), amount=LENGTH)",
        "body = body - Cylinder(HOLE_D / 2, LENGTH + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -1))",
        "result = body",
        "",
    ])


def _mech_rack(p):
    return "\n".join([
        "from build123d import *",
        "import math",
        "",
        "# ── 齿条（GB/T 1356 齿形矩形简化）──",
        f"MODULE = {_g(p['module'])}   # 模数 m",
        f"TEETH = {int(p['teeth'])}     # 齿数",
        f"WIDTH = {_g(p['width'])}    # 齿宽（Y 向）",
        f"HEIGHT = {_g(p['height'])}   # 总高",
        "",
        "PITCH = math.pi * MODULE",
        "TOOTH_H = min(2.25 * MODULE, HEIGHT * 0.55)",
        "BASE_H = HEIGHT - TOOTH_H",
        "L = PITCH * TEETH",
        "body = Box(L, WIDTH, BASE_H, align=(Align.MIN, Align.CENTER, Align.MIN))",
        "for i in range(TEETH):",
        "    tooth = Box(PITCH * 0.5, WIDTH, TOOTH_H, align=(Align.MIN, Align.CENTER, Align.MIN)).translate((PITCH * i + PITCH * 0.25, 0, BASE_H))",
        "    body = body + tooth",
        "result = body",
        "",
    ])


def _mech_knob(p):
    return "\n".join([
        "from build123d import *",
        "",
        "# ── 滚花手拧旋钮（多棱柱近似直纹滚花）──",
        f"OD = {_g(p['od'])}       # 外径（滚花齿顶圆）",
        f"HEIGHT = {_g(p['height'])}   # 高度",
        f"BORE = {_g(p['bore'])}     # 安装孔直径",
        f"FLUTES = {int(p['flutes'])}     # 滚花棱数",
        "",
        "body = extrude(RegularPolygon(OD / 2.0, FLUTES), amount=HEIGHT)",
        "if BORE > 0:",
        "    body = body - Cylinder(BORE / 2, HEIGHT + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, -1))",
        "result = body",
        "",
    ])


def _mech_taper_pin(p):
    return "\n".join([
        "from build123d import *",
        "",
        "# ── 圆锥销（GB/T 117，锥度 1:50）──",
        f"D = {_g(p['d'])}       # 小端直径",
        f"LENGTH = {_g(p['length'])}   # 长度",
        "",
        "D2 = D + LENGTH / 50.0",
        "result = Cone(D / 2.0, D2 / 2.0, LENGTH, align=(Align.CENTER, Align.CENTER, Align.MIN))",
        "",
    ])


BOLTS = ["M3", "M4", "M5", "M6", "M8", "M10"]


TEMPLATES = [
    # 塑胶外壳
    {"id": "pe_box", "name": "塑胶外壳（开口+螺丝柱）", "category": "plastic_enclosure", "group": "塑胶外壳",
     "desc": "圆角空心外壳，四角 M3 螺丝柱，可带 USB-C 开口与侧面散热格栅",
     "params": [N("L", "长度 X", 120, 30, 400), N("W", "宽度 Y", 80, 30, 400), N("H", "高度 Z", 45, 15, 300),
                N("wall", "壁厚", 2.0, 0.8, 6), N("floor", "底厚", 2.0, 0.8, 6), N("corner_r", "外圆角 R", 6, 1, 40),
                N("boss_margin", "螺丝柱边距", 8.5, 4, 40), N("boss_od", "螺丝柱外径", 6.5, 3, 20),
                N("boss_hole", "螺丝底孔", 2.5, 1, 8), N("boss_top_gap", "柱顶低于口沿", 1.5, 0.5, 20),
                B("usb", "USB-C 开口（+X 端面）", True), N("usb_z", "开口中心高", 18, 8, 300),
                B("vent", "侧面散热格栅（-Y）", True), N("vent_z", "格栅中心高", 24, 8, 300)],
     "build": _pe_box},
    {"id": "pe_plain", "name": "圆角空心外壳", "category": "plastic_enclosure", "group": "塑胶外壳",
     "desc": "纯圆角空心壳体（无内部结构），适合快速改造成任意外壳",
     "params": [N("L", "长度 X", 100, 20, 400), N("W", "宽度 Y", 70, 20, 400), N("H", "高度 Z", 35, 10, 300),
                N("wall", "壁厚", 2.0, 0.8, 8), N("floor", "底厚", 2.0, 0.8, 8), N("corner_r", "外圆角 R", 5, 1, 40)],
     "build": _pe_plain},
    {"id": "pe_closed", "name": "闭合外壳（带止口顶盖）", "category": "plastic_enclosure", "group": "塑胶外壳",
     "desc": "外壳 + 带止口顶盖合为一体的闭合外壳",
     "params": [N("L", "长度 X", 100, 30, 400), N("W", "宽度 Y", 70, 30, 400), N("H", "高度 Z", 35, 15, 300),
                N("wall", "壁厚", 2.0, 0.8, 6), N("corner_r", "外圆角 R", 5, 1, 40), N("lip", "止口厚", 1.5, 0.8, 5),
                N("lip_height", "止口高", 1.5, 0.8, 10), N("clearance", "止口单边间隙", 0.25, 0.05, 1, 0.05)],
     "build": _pe_closed},
    # 钣金
    {"id": "sm_box", "name": "钣金盒体（含展开图）", "category": "sheet_metal", "group": "钣金",
     "desc": "开口折弯盒体，自动生成十字形展开图 DXF/SVG，底板可开安装孔",
     "params": [N("L", "长度 X", 200, 40, 1200), N("W", "宽度 Y", 150, 40, 1200), N("H", "高度 Z", 80, 20, 800),
                N("t", "板厚", 2.0, 0.5, 6), N("bend_r", "内折弯半径 R", 2.0, 0.5, 20),
                N("k_factor", "K 系数（钢0.40/铝0.42）", 0.40, 0.3, 0.5, 0.01, unit=""),
                S("holes", "底板安装孔", "4", [{"value": "none", "label": "无"}, {"value": "2", "label": "2 个（左右）"}, {"value": "4", "label": "4 个（四角）"}]),
                N("hole_d", "孔径", 5.0, 2, 30), N("margin", "孔中心到板边", 18, 8, 120)],
     "build": _sm_box},
    {"id": "sm_lid", "name": "钣金盖板", "category": "sheet_metal", "group": "钣金",
     "desc": "圆角矩形平板，带安装孔（可当盒盖/顶板/安装板）",
     "params": [N("L", "长度 X", 200, 20, 1200), N("W", "宽度 Y", 150, 20, 1200), N("t", "板厚", 2.0, 0.5, 8),
                N("corner_r", "圆角 R", 3, 0, 60),
                S("holes", "安装孔", "4", [{"value": "none", "label": "无"}, {"value": "2", "label": "2 个"}, {"value": "4", "label": "4 个"}]),
                N("hole_d", "孔径", 5.0, 2, 30), N("margin", "孔中心到板边", 15, 6, 120)],
     "build": _sm_lid},
    {"id": "sm_lbracket", "name": "L 形折弯件", "category": "sheet_metal", "group": "钣金",
     "desc": "底板 + 立壁的 L 形折弯钣金件，带折弯圆角与安装孔",
     "params": [N("L", "长度 X", 100, 20, 800), N("D", "深度 Y", 60, 20, 600), N("H", "高度 Z", 60, 20, 600),
                N("t", "板厚", 2.0, 0.5, 6), N("bend_r", "内折弯半径 R", 2.0, 0.5, 20),
                S("bolt", "螺栓规格", "M5", BOLTS),
                S("holes", "安装孔", "2", [{"value": "none", "label": "无"}, {"value": "2", "label": "2+2 孔"}, {"value": "4", "label": "4+2 孔"}]),
                N("margin", "孔中心到板边", 12, 5, 80)],
     "build": _sm_lbracket},
    {"id": "sm_ubracket", "name": "U 形折弯件", "category": "sheet_metal", "group": "钣金",
     "desc": "底板 + 两侧立壁的 U 形折弯钣金件",
     "params": [N("L", "长度 X", 120, 20, 800), N("D", "深度 Y（总宽）", 80, 20, 600), N("H", "高度 Z", 50, 20, 600),
                N("t", "板厚", 2.0, 0.5, 6), N("bend_r", "内折弯半径 R", 2.0, 0.5, 20),
                S("bolt", "螺栓规格", "M5", BOLTS),
                S("holes", "安装孔", "4", [{"value": "none", "label": "无"}, {"value": "2", "label": "2 底+2 侧"}, {"value": "4", "label": "4 底+2 侧"}]),
                N("margin", "孔中心到板边", 12, 5, 80)],
     "build": _sm_ubracket},
    # 机械零件
    {"id": "mech_flange", "name": "带颈法兰盘", "category": "mechanical", "group": "回转体",
     "desc": "中心通孔 + 颈部 + 分布圆螺栓通孔的法兰盘",
     "params": [N("od", "法兰外径", 100, 30, 1200), N("thk", "法兰厚度", 12, 4, 200), N("bore", "中心通孔", 32, 5, 900),
                N("hub_d", "颈部外径（0=无）", 58, 0, 1000), N("hub_h", "颈部高度", 16, 0, 300),
                N("pcd", "螺栓分布圆直径", 78, 10, 1100), I("n_bolts", "螺栓孔数", 6, 0, 24),
                S("bolt", "螺栓规格", "M8", ["M4", "M5", "M6", "M8", "M10", "M12"]),
                N("neck_r", "颈部过渡圆角", 4, 0.5, 20), N("chamfer", "外缘倒角", 1.5, 0, 10)],
     "build": _mech_flange},
    {"id": "mech_shaft", "name": "阶梯轴", "category": "mechanical", "group": "回转体",
     "desc": "2~3 段阶梯轴，端部倒角，可选平键键槽（按 GB 自动查表）",
     "params": [N("d1", "第1段直径", 30, 5, 500), N("l1", "第1段长度", 60, 5, 1000),
                N("d2", "第2段直径", 40, 5, 500), N("l2", "第2段长度", 50, 5, 1000),
                N("d3", "第3段直径（0=两段）", 0, 0, 500), N("l3", "第3段长度", 0, 0, 1000),
                N("chamfer", "端部倒角", 1.0, 0, 10),
                B("keyway", "第1段开键槽", True), N("keyway_len", "键槽长", 40, 8, 900)],
     "build": _mech_shaft},
    {"id": "mech_gear", "name": "直齿圆柱齿轮", "category": "mechanical", "group": "回转体",
     "desc": "渐开线直齿轮：模数、齿数、齿宽、中心孔、轮毂",
     "params": [N("module", "模数 m", 2.0, 0.3, 20, 0.1), I("teeth", "齿数 z", 24, 6, 200),
                N("width", "齿宽", 16, 2, 200), N("bore", "中心孔（0=实心）", 12, 0, 300),
                N("hub_d", "轮毂外径（0=无）", 30, 0, 400), N("hub_h", "轮毂高", 10, 0, 200),
                N("pressure_angle", "压力角", 20, 14.5, 25, 0.5, unit="°")],
     "build": _mech_gear},
    {"id": "mech_pulley", "name": "V 带轮", "category": "mechanical", "group": "回转体",
     "desc": "单槽/多槽 V 带轮，带轮毂，可选键槽",
     "params": [N("od", "外径", 100, 30, 800), N("width", "轮宽", 40, 10, 300), N("bore", "中心孔", 24, 5, 300),
                I("grooves", "V 槽数", 2, 0, 8), N("groove_depth", "槽深", 6, 1, 30), N("groove_width", "槽口宽", 10, 3, 40),
                N("hub_d", "轮毂外径（0=无）", 40, 0, 400), N("hub_h", "轮毂高出", 10, 0, 100),
                N("v_angle", "V 槽角", 38, 20, 60, 1, unit="°"), B("keyway", "孔上开键槽", True)],
     "build": _mech_pulley},
    {"id": "mech_coupling", "name": "夹紧式联轴器", "category": "mechanical", "group": "回转体",
     "desc": "刚性夹紧联轴器，带夹紧开口与锁紧螺钉孔",
     "params": [N("od", "外径", 40, 15, 200), N("length", "长度", 50, 15, 300), N("bore", "中心孔", 12, 3, 100),
                N("slit", "夹紧开口宽", 1.5, 0, 8), N("screw_d", "夹紧螺钉孔", 5, 2, 16)],
     "build": _mech_coupling},
    {"id": "mech_bushing", "name": "轴套 / 衬套", "category": "mechanical", "group": "回转体",
     "desc": "带倒角轴套，可选凸缘",
     "params": [N("od", "外径", 24, 5, 300), N("id", "内径", 16, 2, 280), N("length", "长度", 20, 2, 300),
                N("flange_od", "凸缘外径（0=无）", 0, 0, 400), N("flange_t", "凸缘厚", 0, 0, 60), N("chamfer", "倒角", 0.5, 0, 5)],
     "build": _mech_bushing},
    {"id": "mech_bearing_block", "name": "立式轴承座", "category": "mechanical", "group": "结构件",
     "desc": "按轴承型号自动定座孔和内腔宽度，带地脚螺钉孔",
     "params": [S("bearing", "轴承型号", "608", ["606", "608", "6000", "6001", "6002", "6200", "6201", "6202", "6203", "6204", "6205"]),
                N("length", "底座长 X", 60, 20, 400), N("width", "底座宽 Y", 30, 15, 300), N("base_h", "底板厚", 10, 3, 80),
                N("wall", "座壁厚", 4, 2, 30), S("bolt", "地脚螺钉", "M5", ["M3", "M4", "M5", "M6", "M8"]), N("margin", "孔距端面", 8, 4, 60)],
     "build": _mech_bearing_block},
    {"id": "mech_heat_sink", "name": "散热片", "category": "mechanical", "group": "结构件",
     "desc": "底板 + 均布竖直鳍片",
     "params": [N("base_l", "底板长 X", 80, 10, 800), N("base_w", "底板宽 Y", 40, 10, 600), N("base_t", "底板厚", 5, 1, 40),
                N("fin_h", "鳍片高", 25, 2, 200), I("fin_count", "鳍片数", 10, 1, 80), N("fin_t", "鳍片厚", 2, 0.8, 20)],
     "build": _mech_heat_sink},
    {"id": "mech_nut", "name": "六角螺母", "category": "mechanical", "group": "标准件",
     "desc": "按 GB/T 6170 自动取对边与厚度，底孔为攻丝底孔",
     "params": [S("thread", "螺纹规格", "M6", ["M3", "M4", "M5", "M6", "M8", "M10", "M12", "M16", "M20"]),
                N("thickness", "厚度（0=国标）", 0, 0, 100), N("across", "对边宽（0=国标）", 0, 0, 120)],
     "build": _mech_nut},
    {"id": "mech_washer", "name": "平垫圈", "category": "mechanical", "group": "标准件",
     "desc": "平垫圈",
     "params": [N("od", "外径", 20, 4, 300), N("id", "内径", 10.5, 1, 280), N("t", "厚度", 2, 0.3, 30, 0.1)],
     "build": _mech_washer},
    {"id": "mech_spacer", "name": "隔套", "category": "mechanical", "group": "标准件",
     "desc": "无倒角圆柱隔套",
     "params": [N("od", "外径", 12, 3, 200), N("id", "内径", 6, 1, 180), N("length", "长度", 10, 1, 300, 0.5)],
     "build": _mech_spacer},
    # 支架
    {"id": "br_l", "name": "L 形支架（带加强筋）", "category": "bracket", "group": "支架",
     "desc": "底板 + 立板 + 三角加强筋，可带长圆调节孔",
     "params": [N("W", "宽度 X", 80, 20, 500), N("D", "底板深度 Y", 60, 20, 500), N("H", "总高 Z", 60, 20, 500),
                N("t", "板厚", 6, 1.5, 30), N("corner_r", "圆角/折弯 R", 4, 0.5, 30), B("gusset", "三角加强筋", True),
                S("bolt", "螺栓规格", "M6", ["M4", "M5", "M6", "M8", "M10"]), I("base_holes", "底板通孔（0/2）", 2, 0, 2),
                B("slots", "底板改成长圆调节孔", True), I("wall_holes", "立板通孔（0/2）", 2, 0, 2), N("margin", "孔边距", 13, 5, 80)],
     "build": _br_l},
    {"id": "br_plate", "name": "安装底板", "category": "bracket", "group": "支架",
     "desc": "圆角矩形安装板，四角孔或圆周均布孔，可加中心孔",
     "params": [N("L", "长度 X", 120, 20, 1000), N("W", "宽度 Y", 80, 20, 1000), N("T", "板厚", 6, 1, 60),
                N("corner_r", "圆角 R", 6, 0, 60), S("bolt", "螺栓规格", "M6", ["M3", "M4", "M5", "M6", "M8", "M10"]),
                S("holes", "安装孔布置", "4", [{"value": "4", "label": "四角 4 孔"}, {"value": "6", "label": "圆周 6 孔"}, {"value": "8", "label": "圆周 8 孔"}]),
                N("margin", "孔边距/分布圆边距", 14, 6, 120), N("center_d", "中心孔直径（0=无）", 0, 0, 600)],
     "build": _br_plate},
    # 通用
    {"id": "gen_phone_stand", "name": "桌面手机支架", "category": "general", "group": "通用",
     "desc": "底座 + 前挡边 + 后仰靠背，底部充电线缺口",
     "params": [N("W", "宽度", 80, 40, 200), N("D", "底座深度", 76, 50, 200), N("T", "底座厚", 6, 3, 20),
                N("corner_r", "底座圆角", 8, 1, 30), N("lip_h", "前挡边高", 14, 4, 40), N("lip_t", "前挡边厚", 6, 3, 20),
                N("back_h", "靠背长", 72, 30, 160), N("back_t", "靠背厚", 6, 3, 20), N("tilt", "后仰角度", 18, 0, 45, 1, unit="°")],
     "build": _gen_phone_stand},
    {"id": "gen_tray", "name": "多格收纳托盘", "category": "general", "group": "通用",
     "desc": "圆角收纳盒，内部分隔成 NX×NY 格",
     "params": [N("L", "长度 X", 120, 30, 600), N("W", "宽度 Y", 80, 30, 600), N("H", "高度 Z", 18, 8, 200),
                N("wall", "壁厚", 3, 1.5, 12), N("corner_r", "外圆角", 8, 1, 40), I("nx", "X 方向格数", 3, 1, 10), I("ny", "Y 方向格数", 1, 1, 10)],
     "build": _gen_tray},
    # 标准件
    {"id": "mech_shcs", "name": "内六角圆柱头螺钉", "category": "mechanical", "group": "标准件",
     "desc": "GB/T 70.1 内六角圆柱头螺钉（简化），自动取头径、头高与内六角对边",
     "params": [S("thread", "螺纹规格", "M6", ["M3", "M4", "M5", "M6", "M8", "M10", "M12"]),
                N("length", "螺杆长度", 20, 4, 300)],
     "build": _mech_shcs},
    {"id": "mech_hex_bolt", "name": "六角头螺栓", "category": "mechanical", "group": "标准件",
     "desc": "GB/T 5782 六角头螺栓（简化，光杆），自动取六角对边与头高",
     "params": [S("thread", "螺纹规格", "M6", ["M3", "M4", "M5", "M6", "M8", "M10", "M12", "M16", "M20"]),
                N("length", "螺杆长度", 25, 6, 400)],
     "build": _mech_hex_bolt},
    {"id": "mech_pin", "name": "圆柱销", "category": "mechanical", "group": "标准件",
     "desc": "GB/T 119.1 圆柱销，端部带倒角",
     "params": [N("d", "直径", 6, 1, 60, 0.5), N("length", "长度", 30, 4, 300), N("chamfer", "端部倒角", 0.5, 0, 5, 0.1)],
     "build": _mech_pin},
    {"id": "mech_key", "name": "普通平键（A 型）", "category": "mechanical", "group": "标准件",
     "desc": "GB/T 1096 双圆头平键，宽度 × 高度 × 长度自定",
     "params": [N("b", "键宽 b", 8, 2, 40, 0.5), N("h", "键高 h", 7, 2, 40, 0.5), N("length", "键长 L", 28, 8, 300)],
     "build": _mech_key},
    {"id": "mech_oring", "name": "O 形密封圈", "category": "mechanical", "group": "标准件",
     "desc": "O 形圈（圆环体），输入内径与线径",
     "params": [N("id", "内径", 20, 2, 500), N("cs", "线径", 2.0, 0.5, 12, 0.1)],
     "build": _mech_oring},
    {"id": "mech_spring", "name": "圆柱螺旋压缩弹簧", "category": "mechanical", "group": "标准件",
     "desc": "等节距螺旋弹簧（沿螺旋线扫掠圆截面），可导出 STEP 实体",
     "params": [N("od", "外径", 14, 3, 300), N("wire", "线径", 1.2, 0.3, 16, 0.1), N("pitch", "节距", 4.0, 1, 100, 0.1),
                I("turns", "圈数", 8, 1, 80)],
     "build": _mech_spring},
    {"id": "mech_bearing", "name": "深沟球轴承（简化）", "category": "mechanical", "group": "标准件",
     "desc": "按 GB/T 276 型号自动取内外径与宽度，含内外圈与钢球（外观/装配示意用）",
     "params": [S("model", "轴承型号", "608", _BEARING_MODELS)],
     "build": _mech_bearing},
    {"id": "mech_collar", "name": "轴环 / 固定环", "category": "mechanical", "group": "标准件",
     "desc": "带径向紧定螺钉底孔的轴环，用于轴向定位",
     "params": [N("bore", "轴孔直径", 10, 1, 200), N("od", "外径", 22, 4, 300), N("length", "轴向长度", 12, 2, 200),
                S("screw", "紧定螺钉", "M4", ["M3", "M4", "M5", "M6", "M8"])],
     "build": _mech_collar_tpl},
    # v1.2 新增标准件
    {"id": "mech_hinge", "name": "合页铰链", "category": "mechanical", "group": "标准件",
     "desc": "两片合页 + 卷筒 + 销轴（含安装孔），适合机箱门/盖板",
     "params": [N("length", "合页长度", 40, 10, 300), N("leaf_w", "单片宽度", 30, 8, 200), N("thick", "片厚", 1.5, 0.5, 10, 0.1),
                N("knuckle_od", "卷筒外径", 8, 3, 40), N("pin_d", "销轴直径", 3, 1, 20, 0.1),
                B("holes", "安装孔（每片 2 个）", True), N("hole_d", "安装孔径", 3.4, 1, 12, 0.1)],
     "build": _mech_hinge},
    {"id": "mech_leveling_foot", "name": "调节脚杯", "category": "mechanical", "group": "标准件",
     "desc": "圆形底座 + 螺杆 + 六角锁紧螺母，按螺纹规格自动取螺母尺寸",
     "params": [S("thread", "螺纹规格", "M8", ["M6", "M8", "M10", "M12", "M16"]),
                N("base_d", "底座直径", 30, 10, 120), N("base_h", "底座高度", 10, 3, 40),
                N("stud_len", "螺杆长度", 40, 10, 200)],
     "build": _mech_leveling_foot},
    {"id": "mech_handle_u", "name": "U 型拉手", "category": "mechanical", "group": "标准件",
     "desc": "圆棒弯制的 U 型拉手（直角简化），带底座垫片",
     "params": [N("span", "两柱中心距", 80, 20, 400), N("height", "高度", 35, 10, 200), N("bar_d", "圆棒直径", 8, 2, 30, 0.5)],
     "build": _mech_handle_u},
    {"id": "mech_timing_pulley", "name": "同步带轮（简化）", "category": "mechanical", "group": "标准件",
     "desc": "按齿数/齿顶圆/齿宽生成的直齿形同步带轮，带轴孔与轮毂",
     "params": [N("od", "齿顶圆直径", 40, 12, 400), N("width", "轮宽", 16, 4, 100), I("teeth", "齿数", 20, 8, 80),
                N("tooth_w", "齿宽（周向）", 2.6, 0.5, 15, 0.1), N("tooth_h", "齿高", 2.0, 0.3, 12, 0.1),
                N("bore", "轴孔直径", 8, 0, 90), N("hub_d", "轮毂直径（0=无）", 16, 0, 200), N("hub_h", "轮毂凸出", 4, 0, 40)],
     "build": _mech_timing_pulley},
    {"id": "mech_circlip", "name": "轴用弹性挡圈（简化）", "category": "mechanical", "group": "标准件",
     "desc": "GB/T 894 轴用卡簧（开口圆环），输入内/外径、厚度与开口宽",
     "params": [N("id", "内径", 12.2, 3, 300, 0.1), N("od", "外径", 18, 5, 400, 0.1), N("thick", "厚度", 1.0, 0.2, 8, 0.1),
                N("gap", "开口宽度", 2.0, 0.5, 30, 0.1)],
     "build": _mech_circlip},
    {"id": "mech_tnut", "name": "T 型螺母", "category": "mechanical", "group": "标准件",
     "desc": "铝型材/3D 打印常用锤子螺母（矩形法兰 + 方形凸台 + 底孔）",
     "params": [S("thread", "螺纹规格", "M4", ["M3", "M4", "M5", "M6", "M8"]),
                N("length", "长度", 10, 4, 40), N("width", "宽度（槽宽）", 6, 3, 30, 0.5),
                N("flange_t", "法兰厚", 2.0, 0.5, 10, 0.1), N("boss_h", "凸台高", 2.5, 0.5, 15, 0.1)],
     "build": _mech_tnut},
    {"id": "mech_standoff", "name": "六角隔离柱", "category": "mechanical", "group": "标准件",
     "desc": "外六角隔离柱/铜柱，按螺纹规格自动取对边宽与底孔",
     "params": [S("thread", "螺纹规格", "M3", ["M3", "M4", "M5", "M6", "M8"]),
                S("style", "孔类型", "tap", [{"value": "tap", "label": "攻丝底孔（内螺纹）"}, {"value": "clear", "label": "通孔（过孔）"}]),
                N("across", "对边宽（0=自动）", 0, 0, 80), N("length", "长度", 10, 2, 200)],
     "build": _mech_standoff},
    {"id": "mech_rack", "name": "齿条", "category": "mechanical", "group": "标准件",
     "desc": "直齿齿条（矩形齿简化），按模数与齿数自动定节距与总长",
     "params": [N("module", "模数 m", 2.0, 0.3, 20, 0.1), I("teeth", "齿数", 20, 3, 100),
                N("width", "齿宽", 20, 4, 200), N("height", "总高", 20, 4, 200)],
     "build": _mech_rack},
    {"id": "mech_knob", "name": "滚花手拧旋钮", "category": "mechanical", "group": "标准件",
     "desc": "直纹滚花旋钮（多棱柱近似），可带中心安装孔",
     "params": [N("od", "外径", 30, 8, 150), N("height", "高度", 18, 4, 100), N("bore", "安装孔直径（0=无）", 6, 0, 80, 0.1),
                I("flutes", "滚花棱数", 24, 6, 60)],
     "build": _mech_knob},
    {"id": "mech_taper_pin", "name": "圆锥销", "category": "mechanical", "group": "标准件",
     "desc": "GB/T 117 圆锥销，锥度 1:50，按小端直径与长度生成",
     "params": [N("d", "小端直径", 5, 1, 50, 0.1), N("length", "长度", 30, 6, 300)],
     "build": _mech_taper_pin},
]

_BY_ID = {t["id"]: t for t in TEMPLATES}


def template_summary(t):
    return {"id": t["id"], "name": t["name"], "category": t["category"], "group": t["group"], "desc": t["desc"],
            "params": t["params"]}


def list_templates(category=None):
    out = []
    for t in TEMPLATES:
        if category and t["category"] != category:
            continue
        out.append(template_summary(t))
    return out


def get_template(tid):
    return _BY_ID.get(tid)


def build_template(tid, params=None):
    """返回 (code, cleaned_params, name, description)；tid 不存在返回 None。"""
    t = _BY_ID.get(tid)
    if t is None:
        return None
    p = _clean(t, params)
    return t["build"](p), p, t["name"], t["desc"]
