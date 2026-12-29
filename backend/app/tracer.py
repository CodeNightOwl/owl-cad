# -*- coding: utf-8 -*-
"""特征树追踪：对建模脚本做运行时 AST 插桩，记录构造历史（CSG 溯源）并输出树形 JSON。

思路：
  - 执行前把脚本里的调用 / 加减布尔 / 赋值改写成运行时钩子；
  - 钩子调用原始对象保持语义不变，只把“类实体结果”（Part / Compound / Solid 等）登记来源；
  - 脚本执行完后按 result 的来源回溯成特征树（基体 + 时序特征 / 多零件装配 / 用户函数子特征）。
插桩失败时调用方回退为执行原始脚本（特征树为空），不影响建模结果。
"""
from __future__ import annotations

import ast
import inspect
import math

MAX_EVENTS = 2000
MAX_NODES = 400
MAX_HL = 240

# ───────────────────────────── 形状判定 ─────────────────────────────

_SHAPE_BASE = None
_SHAPE_EXCL = ()


def _shape_classes():
    global _SHAPE_BASE, _SHAPE_EXCL
    if _SHAPE_BASE is None:
        try:
            import build123d.topology as tp
        except Exception:  # noqa: BLE001
            tp = None
        base = getattr(tp, "Shape", None) if tp is not None else None
        ex = []
        if base is not None:
            for nm in ("Sketch", "Face", "Curve", "Wire", "Edge", "Vertex", "ShapeList"):
                c = getattr(tp, nm, None)
                if not isinstance(c, type):
                    try:
                        import build123d as b

                        c = getattr(b, nm, None)
                    except Exception:  # noqa: BLE001
                        c = None
                if isinstance(c, type):
                    ex.append(c)
        _SHAPE_BASE = base
        _SHAPE_EXCL = tuple(ex)
    return _SHAPE_BASE, _SHAPE_EXCL


def _is_shape(o):
    base, excl = _shape_classes()
    if base is None:
        return False
    if not isinstance(o, base):
        return False
    if excl and isinstance(o, excl):
        return False
    return True


# ───────────────────────────── 参数格式化 ─────────────────────────────

def _f(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _num(v):
    x = _f(v)
    if x is None:
        return None
    if abs(x - round(x)) < 0.05:
        return "%d" % int(round(x))
    return ("%.2f" % x).rstrip("0").rstrip(".")


def _val(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return _num(v)
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        return s if len(s) <= 16 else s[:15] + "…"
    if isinstance(v, (tuple, list)):
        if v and all(isinstance(x, (tuple, list)) for x in v):
            return "%d 点" % len(v)
        nums = [_num(x) for x in v]
        if nums and all(x is not None for x in nums):
            return "(" + ",".join(nums) + ")"
        return ("%d 项" % len(v)) if v else None
    return None


def _generic(a, k, maxn=4):
    parts = []
    for x in a:
        s = _val(x)
        if s is not None:
            parts.append(s)
    for nm, x in (k or {}).items():
        s = _val(x)
        if s is not None:
            parts.append("%s=%s" % (nm, s))
    return " · ".join(parts[:maxn])


def _bind(params, a, k):
    d = {}
    for i, (nm, dv) in enumerate(params or []):
        if i < len(a):
            d[nm] = a[i]
        elif k and nm in k:
            d[nm] = k[nm]
        else:
            d[nm] = dv
    return d


def _dims(*vals):
    out = []
    for v in vals:
        s = _num(v)
        if s is None:
            return ""
        out.append(s)
    return "×".join(out)


def _add(prefix, *parts):
    s = " · ".join(x for x in parts if x)
    return prefix + s if s else ""


def _dia(v):
    x = _f(v)
    return _num(2.0 * x) if x is not None else None


def _fmt_cyl(p):
    d, h = _dia(p["radius"]), _num(p["height"])
    return "Ø%s×%s" % (d, h) if d and h else ""


def _fmt_cone(p):
    b, t, h = _dia(p.get("bottom_radius")), _dia(p.get("top_radius")), _num(p.get("height"))
    parts = []
    if b:
        parts.append("底Ø" + b)
    if t and t != "0":
        parts.append("顶Ø" + t)
    if h:
        parts.append("×" + h)
    return " ".join(parts)


def _fmt_extrude(p):
    s = ""
    amt = _num(p.get("amount"))
    if amt:
        s = "高 " + amt
    tp = _f(p.get("taper"))
    if tp:
        s += (" · " if s else "") + "拔模 %s°" % _num(tp)
    return s


def _fmt_revolve(p):
    arc = _f(p.get("revolution_arc"))
    if arc is not None and abs(arc - 360.0) > 0.01:
        return "%s°" % _num(arc)
    return ""


def _fmt_loft(p):
    s = p.get("sections")
    if isinstance(s, (list, tuple)) and s:
        return "%d 截面" % len(s)
    return ""


# registry: name -> (label, params, fmt, kind)   kind: gen | mod
REGISTRY = {}


def _reg(name, label, params=None, fmt=None, kind="gen"):
    REGISTRY[name] = (label, params, fmt, kind)


# ── build123d 基本体 / 特征 ──
_reg("Box", "长方体", [("length", None), ("width", None), ("height", None)],
     lambda p: _dims(p["length"], p["width"], p["height"]))
_reg("Cylinder", "圆柱", [("radius", None), ("height", None)], _fmt_cyl)
_reg("Cone", "圆锥台", [("bottom_radius", None), ("top_radius", None), ("height", None)], _fmt_cone)
_reg("Sphere", "球体", [("radius", None)], lambda p: _add("Ø", _dia(p["radius"]) or ""))
_reg("Torus", "圆环", [("major_radius", None), ("minor_radius", None)],
     lambda p: _add("", "Ø" + (_dia(p["major_radius"]) or "?"), "管Ø" + (_dia(p["minor_radius"]) or "?")))
_reg("extrude", "拉伸", [("to_extrude", None), ("amount", None), ("dir", None), ("until", None),
                          ("target", None), ("both", False), ("taper", 0.0), ("clean", True)], _fmt_extrude)
_reg("revolve", "旋转", [("profiles", None), ("axis", None), ("revolution_arc", 360.0)], _fmt_revolve)
_reg("loft", "放样", [("sections", None), ("ruled", False)], _fmt_loft)
_reg("sweep", "扫掠", [("sections", None), ("path", None), ("multisection", False)])
_reg("fillet", "圆角", [("objects", None), ("radius", None)],
     lambda p: _add("R", _num(p["radius"]) or ""), "mod")
_reg("chamfer", "倒角", [("objects", None), ("length", None)],
     lambda p: _add("", _num(p["length"]) or ""), "mod")
_reg("offset", "偏移", [("objects", None), ("amount", None)],
     lambda p: _add("", _num(p["amount"]) or ""), "mod")
_reg("thicken", "加厚", [("to_thicken", None), ("thickness", None)],
     lambda p: _add("", _num(p["thickness"]) or ""), "mod")
_reg("mirror", "镜像", [("objects", None), ("about", None)], lambda p: "", "mod")
_reg("split", "分割", [("objects", None), ("bisect_by", None), ("keep", None)], lambda p: "", "mod")
_reg("scale", "缩放", [("objects", None), ("by", None)],
     lambda p: _add("×", _num(p["by"]) or ""), "mod")
_reg("project", "投影", [("to_project", None), ("workplane", None)], lambda p: "", "mod")
_reg("clean", "清理", [("objects", None)], lambda p: "", "mod")
_reg("Compound", "组合体", None, None, "asm")
_reg("Part", "组合体", None, None, "asm")
_reg("Solid", "实体", None, None, "asm")

# ── cadlib 外壳 / 塑胶件工具箱 ──
_reg("rounded_box", "圆角长方体", [("length", None), ("width", None), ("height", None), ("corner_r", 5.0), ("z0", 0.0)],
     lambda p: _add("", _dims(p["length"], p["width"], p["height"]), "R" + (_num(p["corner_r"]) or "0")
                    if _f(p["corner_r"]) else ""))
_reg("shell", "圆角外壳", [("length", None), ("width", None), ("height", None), ("wall", 2.0), ("corner_r", 5.0),
                          ("floor", None), ("top", True)],
     lambda p: _add("", _dims(p["length"], p["width"], p["height"]), "壁" + (_num(p["wall"]) or ""),
                    "R" + (_num(p["corner_r"]) or "") if _f(p["corner_r"]) else ""))
_reg("lid", "带止口顶盖", [("length", None), ("width", None), ("wall", 2.0), ("corner_r", 5.0)],
     lambda p: _add("", _dims(p["length"], p["width"]), "壁" + (_num(p["wall"]) or ""),
                    "R" + (_num(p["corner_r"]) or "") if _f(p["corner_r"]) else ""))
_reg("closed_enclosure", "闭合外壳", [("length", None), ("width", None), ("height", None), ("wall", 2.0), ("corner_r", 5.0)],
     lambda p: _add("", _dims(p["length"], p["width"], p["height"]), "壁" + (_num(p["wall"]) or ""),
                    "R" + (_num(p["corner_r"]) or "") if _f(p["corner_r"]) else ""))
_reg("boss", "螺丝柱", [("x", None), ("y", None), ("height", None), ("hole_d", 2.5), ("boss_d", 6.5), ("z0", 0.0), ("through", False)],
     lambda p: _add("", "Ø%s×%s" % (_num(p["boss_d"]) or "?", _num(p["height"]) or "?") if _f(p["height"]) is not None else "",
                    "孔Ø" + (_num(p["hole_d"]) or "?")))
_reg("corner_bosses", "四角螺丝柱",
     [("length", None), ("width", None), ("height", None), ("margin", 8.0), ("hole_d", 2.5), ("boss_d", 6.5), ("z0", 0.0), ("through", False)],
     lambda p: _add("", "Ø%s×%s" % (_num(p["boss_d"]) or "?", _num(p["height"]) or "?") if _f(p["height"]) is not None else "",
                    "孔Ø" + (_num(p["hole_d"]) or "?"), "×4"))
_reg("standoffs", "支撑柱组", [("points", None), ("height", None), ("hole_d", 2.5), ("od", 6.5), ("z0", 0.0), ("through", False)],
     lambda p: _add("", "Ø%s×%s" % (_num(p["od"]) or "?", _num(p["height"]) or "?") if _f(p["height"]) is not None else "",
                    "孔Ø" + (_num(p["hole_d"]) or "?"),
                    ("×%d" % len(p["points"])) if isinstance(p["points"], (list, tuple)) else ""))
_reg("rib", "加强筋", [("length", None), ("height", None), ("thickness", 1.0), ("z0", 0.0)],
     lambda p: _add("", "长 " + (_num(p["length"]) or "?"), "高 " + (_num(p["height"]) or "?"), "厚 " + (_num(p["thickness"]) or "?")))
_reg("ribs", "加强筋组", [("length", None), ("width", None), ("height", None), ("thickness", 1.0), ("z0", 0.0), ("nx", 0), ("ny", 0)],
     lambda p: _add("", _dims(p["length"], p["width"]), "高 " + (_num(p["height"]) or "?"),
                    "nx=%s ny=%s" % (_num(p["nx"]) or "0", _num(p["ny"]) or "0")))
_reg("vent_grille", "散热格栅", [("width", None), ("height", None), ("cols", 5), ("rows", 1), ("slot_w", 2.0)],
     lambda p: _add("", _dims(p["width"], p["height"]), "%s列×%s行" % (_num(p["cols"]) or "?", _num(p["rows"]) or "?"),
                    "槽宽 " + (_num(p["slot_w"]) or "?")))
_reg("rect_cutout", "矩形开孔", [("width", None), ("height", None), ("depth", 10.0)],
     lambda p: _add("", _dims(p["width"], p["height"]), "深 " + (_num(p["depth"]) or "?")))
_reg("round_cutout", "圆孔", [("diameter", None), ("depth", 10.0)],
     lambda p: _add("", "Ø" + (_num(p["diameter"]) or "?"), "深 " + (_num(p["depth"]) or "?")))
_reg("panel_cutouts", "多孔面板开口", [("width", None), ("height", None), ("thickness", None), ("items", None)],
     lambda p: _add("", "%d 个孔" % len(p["items"]) if isinstance(p["items"], (list, tuple)) else ""))

# ── featlib 面板开口 / 结构特征 ──
_reg("panel_slot", "圆角矩形开口", [("w", None), ("h", None), ("depth", 20.0), ("r", 0.0)],
     lambda p: _add("", _dims(p["w"], p["h"]), "R" + (_num(p["r"]) or "") if _f(p["r"]) else ""))
_reg("panel_hole", "圆孔开口", [("d", None), ("depth", 20.0)], lambda p: _add("Ø", _num(p["d"]) or "?"))
_reg("usb_c_port", "USB-C 开口", [], lambda p: "9.5×3.7")
_reg("usb_a_port", "USB-A 开口", [], lambda p: "13.5×6.3")
_reg("dc_jack", "DC 电源开口", [("d", 8.0)], lambda p: _add("Ø", _num(p["d"]) or "8"))
_reg("rj45_port", "RJ45 网口", [], lambda p: "16.6×14")
_reg("rocker_switch", "船型开关开口", [("size", "KCD1")], lambda p: str(p["size"] or ""))
_reg("terminal_block", "接线端子开口", [("poles", 3), ("pitch", 5.08)], lambda p: "%s 位" % (_num(p["poles"]) or "3"))
_reg("button_hole", "按键孔", [("d", 6.0)], lambda p: _add("Ø", _num(p["d"]) or "6"))
_reg("led_hole", "指示灯孔", [("d", 3.0)], lambda p: _add("Ø", _num(p["d"]) or "3"))
_reg("fan_grille", "风扇网孔", [("size", 40)], lambda p: "%s mm" % (_num(p["size"]) or "40"))
_reg("vent_slots", "散热条槽", [("width", None), ("height", None), ("cols", 6), ("rows", 1), ("slot_w", 2.5)],
     lambda p: _add("", _dims(p["width"], p["height"]), "%s列×%s行" % (_num(p["cols"]) or "?", _num(p["rows"]) or "?"),
                    "槽宽 " + (_num(p["slot_w"]) or "?")))
_reg("lcd_window", "显示屏窗口", [("x", 0.0), ("y", 0.0), ("z", 0.0), ("w", 60.0), ("h", 40.0), ("r", 2.0)],
     lambda p: _add("", _dims(p["w"], p["h"]), "R" + (_num(p["r"]) or "") if _f(p["r"]) else ""))
_reg("battery_door", "电池盖开口", [("x", 0.0), ("y", 0.0), ("z", 0.0), ("w", 40.0), ("l", 60.0), ("r", 3.0)],
     lambda p: _add("", _dims(p["w"], p["l"]), "R" + (_num(p["r"]) or "") if _f(p["r"]) else ""))
_reg("card_slot", "卡槽开口", [("x", 0.0), ("y", 0.0), ("z", 0.0), ("w", 27.0), ("h", 2.6)],
     lambda p: _dims(p["w"], p["h"]))
_reg("plate_hole", "板件圆孔", [("d", None), ("depth", 10.0)],
     lambda p: _add("", "Ø" + (_num(p["d"]) or "?"), "深 " + (_num(p["depth"]) or "?")))
_reg("cbore_hole", "内六角沉头孔", [("thread", "M4"), ("depth", 10.0)],
     lambda p: _add("", str(p["thread"] or "?"), "深 " + (_num(p["depth"]) or "?")))
_reg("csink_hole", "90° 沉头孔", [("thread", "M4"), ("depth", 10.0)],
     lambda p: _add("", str(p["thread"] or "?"), "深 " + (_num(p["depth"]) or "?")))
_reg("tapped_hole", "螺纹底孔", [("thread", "M3"), ("depth", 8.0)],
     lambda p: _add("", str(p["thread"] or "?"), "深 " + (_num(p["depth"]) or "?")))
_reg("snap_hook", "卡扣悬臂", [("x", 0.0), ("y", 0.0), ("z", 0.0), ("width", 6.0), ("arm_len", 10.0)],
     lambda p: _add("", "宽 " + (_num(p["width"]) or "6"), "臂长 " + (_num(p["arm_len"]) or "10")))
_reg("gusset", "三角加强筋", [("x", 0.0), ("y", 0.0), ("z", 0.0), ("leg_x", 20.0), ("leg_z", 20.0), ("thickness", 3.0)],
     lambda p: _add("", _dims(p["leg_x"], p["leg_z"]), "厚 " + (_num(p["thickness"]) or "3")))

# ── sheetlib 钣金工具箱 ──
_reg("sheet_box", "钣金盒体", [("length", None), ("width", None), ("height", None), ("t", 1.5)],
     lambda p: _add("", _dims(p["length"], p["width"], p["height"]), "板厚 " + (_num(p["t"]) or "1.5")))
_reg("sheet_lid", "钣金盖板", [("length", None), ("width", None), ("t", 1.5)],
     lambda p: _add("", _dims(p["length"], p["width"]), "板厚 " + (_num(p["t"]) or "1.5")))
_reg("bend_bracket", "L 形折弯件", [("length", None), ("depth", None), ("height", None), ("t", 2.0)],
     lambda p: _add("", _dims(p["length"], p["depth"], p["height"]), "板厚 " + (_num(p["t"]) or "2")))
_reg("u_bracket", "U 形折弯件", [("length", None), ("depth", None), ("height", None), ("t", 2.0)],
     lambda p: _add("", _dims(p["length"], p["depth"], p["height"]), "板厚 " + (_num(p["t"]) or "2")))
_reg("slot_cutter", "长圆孔", [("width", None), ("length", None), ("depth", None)],
     lambda p: _add("", _dims(p["length"], p["width"]), "深 " + (_num(p["depth"]) or "?")))

# ── mechlib 机械零件工具箱 ──
_reg("flange", "法兰盘", [("od", None), ("thk", None), ("bore", None), ("pcd", None), ("n_bolts", 0)],
     lambda p: _add("", "Ø" + (_num(p["od"]) or "?"), "厚 " + (_num(p["thk"]) or "?"),
                    "孔Ø" + (_num(p["bore"]) or "?"),
                    ("%s×Ø%s" % (_num(p["n_bolts"]), _num(p.get("bolt_d")) or "?") if _f(p["n_bolts"]) else "")))
_reg("stepped_shaft", "阶梯轴", [("diameters", None), ("lengths", None)],
     lambda p: "%d 段" % len(p["diameters"]) if isinstance(p["diameters"], (list, tuple)) else "")
_reg("bushing", "轴套", [("od", None), ("id_", None), ("length", None)],
     lambda p: _add("", "Ø%s/Ø%s" % (_num(p["od"]) or "?", _num(p["id_"]) or "?"), "长 " + (_num(p["length"]) or "?")))
_reg("spacer", "隔套", [("od", None), ("id_", None), ("length", None)],
     lambda p: _add("", "Ø%s/Ø%s" % (_num(p["od"]) or "?", _num(p["id_"]) or "?"), "长 " + (_num(p["length"]) or "?")))
_reg("washer", "平垫圈", [("od", None), ("id_", None), ("t", None)],
     lambda p: _add("", "Ø%s/Ø%s" % (_num(p["od"]) or "?", _num(p["id_"]) or "?"), "厚 " + (_num(p["t"]) or "?")))
_reg("spur_gear", "直齿轮", [("module", None), ("teeth", None), ("width", None), ("bore", 0.0)],
     lambda p: _add("", "m%s" % (_num(p["module"]) or "?"), "%s 齿" % (_num(p["teeth"]) or "?"), "宽 " + (_num(p["width"]) or "?")))
_reg("pulley", "带轮", [("od", None), ("width", None), ("bore", None), ("grooves", 1)],
     lambda p: _add("", "Ø" + (_num(p["od"]) or "?"), "宽 " + (_num(p["width"]) or "?"), "%s 槽" % (_num(p["grooves"]) or "1")))
_reg("coupling", "联轴器", [("od", None), ("length", None), ("bore", None)],
     lambda p: _add("", "Ø" + (_num(p["od"]) or "?"), "长 " + (_num(p["length"]) or "?"), "孔Ø" + (_num(p["bore"]) or "?")))
_reg("bearing_block", "轴承座", [("model", "608"), ("length", None), ("width", None), ("base_h", None)],
     lambda p: _add("", str(p["model"] or ""), _dims(p["length"], p["width"], p["base_h"])))
_reg("heat_sink", "散热片", [("base_l", None), ("base_w", None), ("base_t", None), ("fin_h", None), ("fin_count", None), ("fin_t", None)],
     lambda p: _add("", _dims(p["base_l"], p["base_w"], p["base_t"]), "鳍片 %s 片 高 %s" % (_num(p["fin_count"]) or "?", _num(p["fin_h"]) or "?")))
_reg("hex_nut", "六角螺母", [("thread", "M6")], lambda p: str(p["thread"] or ""))
_reg("l_bracket", "L 形支架", [("width", None), ("depth", None), ("height", None), ("t", 6.0)],
     lambda p: _add("", _dims(p["width"], p["depth"], p["height"]), "板厚 " + (_num(p["t"]) or "6")))
_reg("boss_post", "螺丝柱", [("x", None), ("y", None), ("height", None), ("hole_d", 2.5), ("boss_d", 6.5)],
     lambda p: _add("", "Ø%s×%s" % (_num(p["boss_d"]) or "?", _num(p["height"]) or "?") if _f(p["height"]) is not None else "",
                    "孔Ø" + (_num(p["hole_d"]) or "?")))
_reg("bolt_hole", "螺栓孔", [("d", None), ("depth", None)],
     lambda p: _add("", "Ø" + (_num(p["d"]) or "?"), "深 " + (_num(p["depth"]) or "?")))
_reg("keyway_cutter", "键槽刀体", [("width", None), ("depth", None), ("length", None)],
     lambda p: _add("", _dims(p["width"], p["depth"], p["length"])))


def _method_fmt(name, args):
    """方法形式（如 part.fillet(radius, edges)）的首参数格式比模块函数形式更可靠。"""
    if not args or _f(args[0]) is None:
        return None
    n = _num(args[0]) or ""
    if name == "fillet":
        return "R" + n
    if name in ("chamfer", "offset", "thicken"):
        return n
    if name == "scale":
        return "×" + n
    return None


def _doc_first(fn):
    try:
        d = inspect.getdoc(fn)
    except Exception:  # noqa: BLE001
        d = None
    if not d:
        return ""
    line = d.strip().splitlines()[0].strip()
    return line[:48]


def _doc_label(fn, name):
    d = _doc_first(fn)
    if d:
        for sep in ("：", ":", "。", "（", "(", "，"):
            idx = d.find(sep)
            if idx >= 2:
                d = d[:idx]
                break
        d = d.strip()[:22]
        if d:
            return d
    return name


# ───────────────────────────── AST 插桩 ─────────────────────────────

def _const(v, node):
    return ast.copy_location(ast.Constant(value=v), node)


def _call_hook(name, args, node):
    c = ast.Call(func=ast.Name(id=name, ctx=ast.Load()), args=args, keywords=[])
    return ast.copy_location(c, node)


class _Tx(ast.NodeTransformer):
    """把建模脚本改写为带运行时钩子的等价脚本（保持求值顺序与运算语义）。"""

    def visit_Call(self, node):
        node = self.generic_visit(node)
        if isinstance(node.func, ast.Attribute):
            # 方法调用：把接收者也带进钩子（只求值一次），便于把形变/圆角等归属到原实体
            fname = node.func.attr
            func_expr = _call_hook("__ft_a__", [node.func.value, _const(fname, node)], node)
        elif isinstance(node.func, ast.Name):
            fname = node.func.id
            func_expr = node.func
        else:
            fname = ""
            func_expr = node.func
        args = []
        for a in node.args:
            if isinstance(a, ast.Starred):
                args.append(ast.Starred(value=a.value, ctx=ast.Load()))
            else:
                args.append(a)
        keys, vals = [], []
        for kw in node.keywords:
            if kw.arg is None:
                keys.append(None)
            else:
                keys.append(_const(kw.arg, kw))
            vals.append(kw.value)
        tup = ast.copy_location(ast.Tuple(elts=args, ctx=ast.Load()), node)
        dic = ast.copy_location(ast.Dict(keys=keys, values=vals), node)
        return _call_hook(
            "__ft_c__",
            [func_expr, _const(fname, node), _const(getattr(node, "lineno", 0), node), tup, dic],
            node,
        )

    def visit_BinOp(self, node):
        node = self.generic_visit(node)
        op = None
        if isinstance(node.op, ast.Add):
            op = "+"
        elif isinstance(node.op, ast.Sub):
            op = "-"
        elif isinstance(node.op, ast.BitAnd):
            op = "&"
        elif isinstance(node.op, ast.Mult):
            op = "*"
        if op is None:
            return node
        return _call_hook("__ft_b__", [node.left, node.right, _const(op, node), _const(getattr(node, "lineno", 0), node)], node)

    def visit_Assign(self, node):
        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            value = self.visit(node.value)
            name = node.targets[0].id
            line = getattr(node, "lineno", 0)
            t_stmt = ast.Expr(value=_call_hook("__ft_t__", [_const(name, node), _const(line, node)], node))
            u_call = _call_hook("__ft_u__", [_const(name, node), value, _const(line, node)], node)
            a_stmt = ast.Assign(targets=[ast.copy_location(ast.Name(id=name, ctx=ast.Store()), node)], value=u_call)
            return [ast.copy_location(t_stmt, node), ast.copy_location(a_stmt, node)]
        return self.generic_visit(node)

    def visit_AugAssign(self, node):
        node = self.generic_visit(node)
        if isinstance(node.target, ast.Name):
            op = None
            if isinstance(node.op, ast.Add):
                op = "+"
            elif isinstance(node.op, ast.Sub):
                op = "-"
            elif isinstance(node.op, ast.BitAnd):
                op = "&"
            elif isinstance(node.op, ast.Mult):
                op = "*"
            if op is not None:
                line = getattr(node, "lineno", 0)
                load = ast.copy_location(ast.Name(id=node.target.id, ctx=ast.Load()), node)
                call = _call_hook("__ft_b__", [load, node.value, _const(op, node), _const(line, node)], node)
                return [ast.copy_location(ast.Assign(targets=[node.target], value=call), node)]
        return node


# ───────────────────────────── 运行时追踪器 ─────────────────────────────

class Tracer:
    def __init__(self, code):
        self.events = []
        self.by_id = {}
        self.next_id = 1
        self.prov = {}
        self.keep = {}
        self.bindings = {}
        self.targets = []
        self.frames = []
        self._budget = MAX_NODES
        # 高亮几何：sid -> 形状（点击特征树节点时用于 3D 着色）
        self.hl = []
        self._hl_by_obj = {}
        try:
            tree = ast.parse(code)
        except SyntaxError:
            raise
        self.user_fns = set()
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.user_fns.add(n.name)
        tree = _Tx().visit(tree)
        ast.fix_missing_locations(tree)
        self.code_obj = compile(tree, "<cadforge>", "exec")

    # ── 事件 / 溯源 ──
    def _add(self, ev):
        if len(self.events) >= MAX_EVENTS:
            return None
        eid = self.next_id
        self.next_id += 1
        ev["id"] = eid
        self.events.append(ev)
        self.by_id[eid] = ev
        return eid

    def _prov(self, o):
        if o is None:
            return None
        try:
            k = id(o)
        except Exception:  # noqa: BLE001
            return None
        if not self.prov:
            return None
        if self.keep.get(k) is o:
            return self.prov.get(k)
        return None

    def _set_prov(self, o, eid):
        if eid is None or not _is_shape(o):
            return
        if eid not in self.by_id:
            return
        k = id(o)
        self.prov[k] = eid
        self.keep[k] = o

    def _first_prov(self, args, kwargs):
        for x in args:
            p = self._prov(x)
            if p is not None:
                return p
        for x in (kwargs or {}).values():
            if isinstance(x, (list, tuple)):
                for y in x:
                    p = self._prov(y)
                    if p is not None:
                        return p
                continue
            p = self._prov(x)
            if p is not None:
                return p
        return None

    def _safe_fmt(self, fmt, args, kwargs, params):
        if fmt is not None:
            try:
                p = _bind(params, args, kwargs)
                return str(fmt(p) or "")[:90]
            except Exception:  # noqa: BLE001
                pass
        try:
            return _generic(args, kwargs)[:90]
        except Exception:  # noqa: BLE001
            return ""

    # ── 运行时钩子 ──
    def attr(self, obj, name):
        """方法调用前置钩子：返回 (绑定方法, 接收者)。"""
        return (getattr(obj, name), obj)

    def call(self, fn, name, line, args, kwargs):
        recv = None
        if isinstance(fn, tuple):
            fn, recv = fn
        if name in self.user_fns:
            self.frames.append(name)
            try:
                res = fn(*args, **kwargs)
            finally:
                self.frames.pop()
            if _is_shape(res):
                inner = self._prov(res)
                doc = _doc_first(fn)
                eid = self._add({
                    "kind": "fn", "fn": name, "label": name, "doc": doc,
                    "args": _generic(args, kwargs)[:90], "line": line, "inner": inner, "res": res,
                })
                if eid is not None:
                    self._set_prov(res, eid)
            return res

        res = fn(*args, **kwargs)
        if not _is_shape(res):
            return res

        spec = REGISTRY.get(name)
        if spec is not None:
            label, params, fmt, kind = spec
            if kind == "mod":
                base = self._prov(recv)
                if base is None:
                    base = self._first_prov(args, kwargs)
                if base is None and self.targets:
                    base = self.targets[-1][1]
                arg_s = None
                if recv is not None:
                    arg_s = _method_fmt(name, args)
                if arg_s is None:
                    arg_s = self._safe_fmt(fmt, args, kwargs, params)
                eid = self._add({
                    "kind": "mod", "fn": name, "label": label,
                    "args": arg_s, "line": line, "a": base, "res": res,
                })
                self._set_prov(res, eid if eid is not None else base)
                return res
            if kind == "asm":
                kids_src = (kwargs or {}).get("children")
                if kids_src is None and args:
                    kids_src = args[0]
                if isinstance(kids_src, (list, tuple)):
                    kids = []
                    for c in kids_src:
                        p = self._prov(c)
                        if p is not None:
                            kids.append(p)
                    if kids:
                        eid = self._add({
                            "kind": "asm", "fn": name, "label": "组合体", "n": len(kids_src),
                            "kids": kids, "line": line, "res": res,
                        })
                    else:
                        eid = self._add({
                            "kind": "leaf", "fn": name, "label": label,
                            "args": "%d 项" % len(kids_src), "line": line, "res": res,
                        })
                    self._set_prov(res, eid)
                    return res
            eid = self._add({
                "kind": "leaf", "fn": name, "label": label,
                "args": self._safe_fmt(fmt, args, kwargs, params), "line": line, "res": res,
            })
            self._set_prov(res, eid)
            return res

        # 方法调用 / 未注册的可调用对象：若接收者或参数带来源（如 translate/rotate），继承来源
        p = self._prov(recv)
        if p is None:
            p = self._first_prov(args, kwargs)
        if p is not None:
            self._set_prov(res, p)
            return res
        if name and name in ("transform_geometry",):
            return res
        eid = self._add({
            "kind": "leaf", "fn": name, "label": _doc_label(fn, name or "特征"),
            "args": _generic(args, kwargs)[:90], "line": line, "res": res,
        })
        self._set_prov(res, eid)
        return res

    def bin(self, a, b, op, line):
        if op == "+":
            res = a + b
        elif op == "-":
            res = a - b
        elif op == "&":
            res = a & b
        else:
            res = a * b
            if _is_shape(res):
                pa, pb = self._prov(a), self._prov(b)
                self._set_prov(res, pa if pa is not None else pb)
            return res
        if not _is_shape(res):
            return res
        pa, pb = self._prov(a), self._prov(b)
        if pa is None and pb is None:
            return res
        eid = self._add({"kind": "op", "op": op, "line": line, "a": pa, "b": pb, "res": res})
        self._set_prov(res, eid if eid is not None else (pa if pa is not None else pb))
        return res

    def assign_begin(self, name, line):
        self.targets.append((name, self.bindings.get(name)))
        return None

    def assign_end(self, name, value, line):
        prev = None
        found = False
        if self.targets and self.targets[-1][0] == name:
            prev = self.targets.pop()[1]
            found = True
        else:
            for i in range(len(self.targets) - 1, -1, -1):
                if self.targets[i][0] == name:
                    prev = self.targets.pop(i)[1]
                    found = True
                    break
        if not found:
            prev = self.bindings.get(name)
        if _is_shape(value):
            p = self._prov(value)
            if p is None and prev is not None and prev in self.by_id:
                p = prev
                self._set_prov(value, p)
            if p is not None:
                self.bindings[name] = p
            else:
                self.bindings.pop(name, None)
        else:
            self.bindings.pop(name, None)
        return value

    # ── 树构建 ──
    def _hl_sid(self, shape):
        """为形状分配高亮编号（同一形状复用同一 sid），超预算返回 None。"""
        if shape is None:
            return None
        try:
            if not _is_shape(shape):
                return None
            k = id(shape)
            sid = self._hl_by_obj.get(k)
            if sid is not None:
                return sid
            if len(self.hl) >= MAX_HL:
                return None
            sid = len(self.hl) + 1
            self.hl.append((sid, shape))
            self._hl_by_obj[k] = sid
            return sid
        except Exception:  # noqa: BLE001
            return None

    def _attach(self, node, shape, hlm=None):
        sid = self._hl_sid(shape)
        if sid is not None:
            node["sid"] = sid
            if hlm:
                node["hlm"] = hlm
        return node

    def _emit(self, d):
        self._budget -= 1
        if self._budget < 0:
            return {"k": "leaf", "label": "…", "sub": "（特征过多，已截断）", "line": 0, "fn": "", "children": []}
        return d

    def _placeholder(self):
        return self._emit({"k": "leaf", "label": "（未追踪基体）", "sub": "", "line": 0, "fn": "", "children": []})

    def _summary(self, eid, depth=4):
        if not eid or depth <= 0:
            return "…"
        e = self.by_id.get(eid)
        if e is None:
            return "（未追踪）"
        kind = e["kind"]
        if kind == "leaf":
            return str(e.get("label") or e.get("fn") or "特征")[:36]
        if kind == "fn":
            return "%s()" % e.get("fn", "")
        if kind == "asm":
            return "组合体(%d)" % int(e.get("n") or len(e.get("kids") or []))
        if kind == "mod":
            a = e.get("args") or ""
            return ("%s %s" % (e.get("label", ""), a)).strip()[:36]
        if kind == "op":
            s = "%s %s %s" % (self._summary(e.get("a"), depth - 1), e.get("op", "?"), self._summary(e.get("b"), depth - 1))
            return s if len(s) <= 44 else s[:43] + "…"
        return "特征"

    def _detail(self, eid):
        if not eid:
            return ""
        e = self.by_id.get(eid)
        if e is None:
            return ""
        kind = e["kind"]
        if kind == "leaf":
            return str(e.get("args") or "")[:90]
        if kind == "fn":
            return str(e.get("args") or e.get("doc") or "")[:90]
        if kind == "asm":
            return "%d 项" % int(e.get("n") or len(e.get("kids") or []))
        if kind == "mod":
            return str(e.get("args") or "")[:90]
        return ""

    def _expr(self, eid):
        e = self.by_id.get(eid) if eid else None
        if e is None:
            return self._placeholder()
        kind = e["kind"]
        line = int(e.get("line") or 0)
        if kind == "leaf":
            return self._attach(self._emit({"k": "leaf", "label": str(e.get("label") or e.get("fn") or "特征"),
                                            "sub": str(e.get("args") or "")[:90], "line": line, "fn": str(e.get("fn") or ""),
                                            "children": []}), e.get("res"))
        if kind == "fn":
            inner = e.get("inner")
            kids = []
            if inner:
                node = self._render(inner)
                if node.get("k") == "chain":
                    kids = node.get("children") or []
                else:
                    kids = [node]
            return self._attach(self._emit({"k": "fn", "label": "%s()" % e.get("fn", "fn"),
                                            "sub": str(e.get("doc") or e.get("args") or "")[:90],
                                            "doc": str(e.get("doc") or ""), "line": line, "fn": str(e.get("fn") or ""),
                                            "children": kids}), e.get("res"))
        if kind == "asm":
            kids = [self._render(k) for k in (e.get("kids") or [])]
            return self._attach(self._emit({"k": "asm", "label": "组合体", "sub": "%d 项" % int(e.get("n") or len(kids)),
                                            "line": line, "children": kids}), e.get("res"))
        if kind == "mod":
            a = e.get("a")
            return self._attach(self._emit({"k": "op", "op": "~", "label": str(e.get("label") or "修饰"),
                                            "sub": str(e.get("args") or "")[:90], "line": line,
                                            "children": [self._render(a)] if a else []}), e.get("res"))
        if kind == "op":
            kids = []
            if e.get("a"):
                kids.append(self._expr(e.get("a")))
            if e.get("b"):
                kids.append(self._expr(e.get("b")))
            op = e.get("op", "?")
            title = {"+": "加料", "-": "切除", "&": "相交"}.get(op, op)
            return self._attach(self._emit({"k": "op", "op": op, "label": "%s %s" % (op, title),
                                            "sub": "", "line": line, "children": kids}), e.get("res"))
        return self._placeholder()

    def _chain(self, eid):
        e = self.by_id.get(eid) if eid else None
        if e is None:
            return self._placeholder()
        kind = e["kind"]
        if kind == "op" and e.get("op") in ("+", "-"):
            base, feats = self._chain_left(e.get("a"))
            feats.append(self._feat(e))
            return self._emit({"k": "chain", "children": [base] + feats})
        if kind == "mod":
            base, feats = self._chain_left(e.get("a"))
            feats.append(self._feat(e))
            return self._emit({"k": "chain", "children": [base] + feats})
        return self._expr(eid)

    def _chain_left(self, a):
        e = self.by_id.get(a) if a else None
        if e is None:
            return self._placeholder(), []
        if (e["kind"] == "op" and e.get("op") in ("+", "-")) or e["kind"] == "mod":
            node = self._chain(a)
            ch = node.get("children") or []
            return (ch[0] if ch else self._placeholder()), ch[1:]
        return self._render(a), []

    def _feat(self, e):
        line = int(e.get("line") or 0)
        if e["kind"] == "mod":
            return self._attach(self._emit({"k": "feat", "op": "~", "label": str(e.get("label") or "修饰"),
                                            "sub": str(e.get("args") or "")[:90], "line": line, "children": []}),
                                e.get("res"), "solid")
        b = e.get("b")
        if not b or b not in self.by_id:
            return self._emit({"k": "feat", "op": e.get("op", "+"), "label": "（未追踪特征）", "sub": "",
                               "line": line, "children": []})
        op = e.get("op", "+")
        operand = self._expr(b)
        node = self._emit({"k": "feat", "op": op, "label": self._summary(b),
                           "sub": self._detail(b), "line": line, "children": operand.get("children") or []})
        return self._attach(node, self.by_id[b].get("res"), "tool" if op == "-" else "solid")

    def _render(self, eid):
        e = self.by_id.get(eid) if eid else None
        if e is None:
            return self._placeholder()
        if (e["kind"] == "op" and e.get("op") in ("+", "-")) or e["kind"] == "mod":
            return self._chain(eid)
        return self._expr(eid)

    def build(self, result):
        try:
            eid = self._prov(result)
        except Exception:  # noqa: BLE001
            eid = None
        if eid is None or eid not in self.by_id:
            return None
        self._budget = MAX_NODES
        self.hl = []
        self._hl_by_obj = {}
        try:
            root = self._render(eid)
        except Exception:  # noqa: BLE001
            return None
        steps = [0]

        def _count(n):
            if not isinstance(n, dict):
                return
            if n.get("k") == "feat":
                steps[0] += 1
            for c in n.get("children") or []:
                _count(c)

        _count(root)
        return {"v": 2, "root": root, "steps": steps[0], "hl": len(self.hl)}
