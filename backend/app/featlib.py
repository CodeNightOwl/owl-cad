# -*- coding: utf-8 -*-
"""标准接口 / 常用特征刀体库（build123d 代数模式）

AI 生成的脚本可以直接 `from featlib import *` 使用这里的函数。
所有函数都返回「刀体」实体，用 `result = result - 刀体` 直接切除出孔/开口/凹槽。

坐标约定（两类）：
  A. 面板/侧壁开口（usb_c_port / usb_a_port / dc_jack / rj45_port / rocker_switch /
     terminal_block / button_hole / led_hole / fan_grille / vent_slots / lcd_window /
     battery_door / card_slot / panel_slot / panel_hole）：
     默认开口位于 XZ 平面、沿 Y 轴贯穿（深度 depth），中心在 (x, y, z)；
     用 rotate_z=90 可旋转 90° 切 X 方向的端面（x=L/2 等）。
  B. 板件孔特征（plate_hole / cbore_hole / csink_hole / tapped_hole）：
     沿 Z 轴从 z0 向上贯穿 depth，中心 (x, y)。
  C. 结构特征（snap_hook / gusset）返回实体，直接 `+` 到模型上。
"""
import math
from functools import reduce

from build123d import (
    Align, Axis, Box, Circle, Compound, Cone, Cylinder, Plane, Polygon,
    Pos, Rot, extrude, fillet,
)

import gb

__all__ = [
    "panel_slot", "panel_hole", "usb_c_port", "usb_a_port", "dc_jack", "rj45_port",
    "rocker_switch", "terminal_block", "button_hole", "led_hole", "fan_grille",
    "vent_slots", "lcd_window", "battery_door", "card_slot",
    "plate_hole", "cbore_hole", "csink_hole", "tapped_hole",
    "snap_hook", "gusset",
]


# ─────────────────────────── 内部工具 ───────────────────────────

def _place(shape, x, y, z, rotate_z=0.0):
    s = shape
    if rotate_z:
        s = s.rotate(Axis.Z, float(rotate_z))
    if x or y or z:
        s = s.translate((float(x), float(y), float(z)))
    return s


def _union(shapes):
    shapes = [s for s in shapes if s is not None]
    if not shapes:
        raise ValueError("没有可合并的实体")
    return reduce(lambda a, b: a + b, shapes)


def _ybox(w, h, depth):
    """XZ 平面矩形刀体：宽 w(X) × 高 h(Z)，厚 depth(Y)，居中。"""
    return Box(float(w), float(depth), float(h))


def _reset_to_zero(s):
    """把实体几何中心平移到原点（XY 居中、Z 居中）。"""
    bb = s.bounding_box()
    c = bb.center()
    return s.translate((-c.X, -c.Y, -c.Z))


# ─────────────────────────── A. 面板开口 ───────────────────────────

def panel_slot(w, h, depth=20.0, r=0.0, x=0.0, y=0.0, z=0.0, rotate_z=0.0):
    """XZ 平面上的圆角矩形开口刀体（宽 w、高 h、沿 Y 深 depth、圆角 r），中心在 (x,y,z)。"""
    w, h, depth, r = float(w), float(h), float(depth), float(r)
    if min(w, h, depth) <= 0:
        raise ValueError("panel_slot: 尺寸必须大于 0")
    s = _ybox(w, h, depth)
    r = min(r, min(w, h) / 2.0 - 0.01)
    if r > 0.05:
        s = fillet(s.edges().filter_by(Axis.Y), r)
    return _place(s, x, y, z, rotate_z)


def panel_hole(d, depth=20.0, x=0.0, y=0.0, z=0.0, rotate_z=0.0):
    """XZ 平面上的圆孔刀体（沿 Y 贯穿 depth），中心在 (x,y,z)。"""
    d, depth = float(d), float(depth)
    if d <= 0 or depth <= 0:
        raise ValueError("panel_hole: 尺寸必须大于 0")
    s = Cylinder(d / 2.0, depth, rotation=(90.0, 0.0, 0.0))  # 轴线沿 Y
    return _place(s, x, y, z, rotate_z)


def usb_c_port(x=0.0, y=0.0, z=0.0, depth=20.0, clearance=0.25, rotate_z=0.0):
    """USB-C 母座面板开口：9.0×3.2 + 间隙（默认 9.5×3.7）。"""
    return panel_slot(9.0 + 2 * clearance, 3.2 + 2 * clearance, depth=depth, r=1.6 + clearance,
                      x=x, y=y, z=z, rotate_z=rotate_z)


def usb_a_port(x=0.0, y=0.0, z=0.0, depth=20.0, clearance=0.25, rotate_z=0.0):
    """USB-A 母座面板开口：13.0×5.8 + 间隙。"""
    return panel_slot(13.0 + 2 * clearance, 5.8 + 2 * clearance, depth=depth, r=0.3,
                      x=x, y=y, z=z, rotate_z=rotate_z)


def dc_jack(x=0.0, y=0.0, z=0.0, d=8.0, depth=20.0, clearance=0.2, rotate_z=0.0):
    """DC 电源座面板圆孔（默认 Ø8.2，适配 5.5×2.1 座子）。"""
    return panel_hole(d + 2 * clearance, depth=depth, x=x, y=y, z=z, rotate_z=rotate_z)


def rj45_port(x=0.0, y=0.0, z=0.0, depth=20.0, clearance=0.3, rotate_z=0.0):
    """RJ45 网口面板开口：16.0×13.4 + 间隙。"""
    return panel_slot(16.0 + 2 * clearance, 13.4 + 2 * clearance, depth=depth, r=0.3,
                      x=x, y=y, z=z, rotate_z=rotate_z)


_ROCKER = {"KCD1": (21.0, 15.0), "KCD3": (28.0, 22.0), "KCD4": (30.0, 22.0)}


def rocker_switch(x=0.0, y=0.0, z=0.0, size="KCD1", depth=20.0, clearance=0.3, rotate_z=0.0):
    """船型开关面板开口：size="KCD1"(21×15) / "KCD3"(28×22) / "KCD4"(30×22)。"""
    w, h = _ROCKER.get(str(size).upper(), _ROCKER["KCD1"])
    return panel_slot(w + 2 * clearance, h + 2 * clearance, depth=depth, r=0.5,
                      x=x, y=y, z=z, rotate_z=rotate_z)


def terminal_block(x=0.0, y=0.0, z=0.0, poles=3, pitch=5.08, depth=20.0, clearance=0.3, rotate_z=0.0):
    """接线端子排面板开口：poles 位、间距 pitch（默认 KF301 5.08mm），单孔高约 6.8mm。"""
    poles, pitch = int(poles), float(pitch)
    if poles < 1:
        raise ValueError("terminal_block: poles 必须 ≥ 1")
    w = poles * pitch - 1.2 + 2 * clearance
    h = 6.8 + 2 * clearance
    return panel_slot(w, h, depth=depth, r=1.0, x=x, y=y, z=z, rotate_z=rotate_z)


def button_hole(x=0.0, y=0.0, z=0.0, d=6.0, depth=20.0, clearance=0.2, rotate_z=0.0):
    """按键面板圆孔（Ød + 间隙）。"""
    return panel_hole(d + 2 * clearance, depth=depth, x=x, y=y, z=z, rotate_z=rotate_z)


def led_hole(x=0.0, y=0.0, z=0.0, d=3.0, depth=20.0, clearance=0.2, rotate_z=0.0):
    """指示灯面板圆孔（Ød + 间隙）。"""
    return panel_hole(d + 2 * clearance, depth=depth, x=x, y=y, z=z, rotate_z=rotate_z)


_FANS = {
    40: (36.0, 32.0, 4.5), 50: (46.0, 40.0, 4.5), 60: (56.0, 50.0, 4.5),
    70: (66.0, 60.0, 4.5), 80: (76.0, 71.5, 4.5), 92: (86.0, 82.5, 4.5),
    120: (114.0, 105.0, 4.5),
}


def fan_grille(x=0.0, y=0.0, z=0.0, size=40, depth=20.0, mounting=True, rotate_z=0.0):
    """风扇面板开口：中孔 + 四角安装孔（size=40/50/60/70/80/92/120）。"""
    size = int(size)
    dia, spacing, hd = _FANS.get(size, _FANS[40])
    disc = Cylinder(dia / 2.0, depth, rotation=(90.0, 0.0, 0.0))
    parts = [disc]
    if mounting:
        half = spacing / 2.0
        for sx, sz in ((-half, -half), (half, -half), (half, half), (-half, half)):
            h = Cylinder(hd / 2.0, depth + 0.2, rotation=(90.0, 0.0, 0.0)).translate((sx, 0.0, sz))
            parts.append(h)
    return _place(_union(parts), x, y, z, rotate_z)


def vent_slots(width, height, cols=6, rows=1, slot_w=2.5, gap=3.5, slot_h=None,
               depth=20.0, x=0.0, y=0.0, z=0.0, rotate_z=0.0):
    """散热条形槽阵列刀体（XZ 平面、沿 Y 贯穿 depth），中心在 (x,y,z)。"""
    width, height, cols, rows = float(width), float(height), int(cols), int(rows)
    slot_w, gap, depth = float(slot_w), float(gap), float(depth)
    if slot_h is None:
        slot_h = (height - (rows - 1) * gap) / rows
    total_h = rows * slot_h + (rows - 1) * gap
    total_w = cols * slot_w + (cols - 1) * gap
    x0 = -total_w / 2.0 + slot_w / 2.0
    z0 = -total_h / 2.0 + slot_h / 2.0
    parts = []
    for i in range(cols):
        for j in range(rows):
            parts.append(_ybox(slot_w, slot_h, depth).translate((x0 + i * (slot_w + gap), 0.0, z0 + j * (slot_h + gap))))
    return _place(_union(parts), x, y, z, rotate_z)


def lcd_window(x=0.0, y=0.0, z=0.0, w=60.0, h=40.0, r=2.0, depth=20.0, rotate_z=0.0):
    """显示屏窗口（圆角矩形开口）。"""
    return panel_slot(w, h, depth=depth, r=r, x=x, y=y, z=z, rotate_z=rotate_z)


def battery_door(x=0.0, y=0.0, z=0.0, w=40.0, l=60.0, r=3.0, depth=20.0, rotate_z=0.0):
    """电池仓盖开口（圆角矩形，w 宽 × l 长）。"""
    return panel_slot(w, l, depth=depth, r=r, x=x, y=y, z=z, rotate_z=rotate_z)


def card_slot(x=0.0, y=0.0, z=0.0, w=27.0, h=2.6, depth=20.0, clearance=0.2, rotate_z=0.0):
    """Micro SD / SIM 卡插槽开口。"""
    return panel_slot(w + 2 * clearance, h + 2 * clearance, depth=depth, r=0.3,
                      x=x, y=y, z=z, rotate_z=rotate_z)


# ─────────────────────────── B. 板件孔特征（沿 Z） ───────────────────────────

def plate_hole(d, depth=10.0, x=0.0, y=0.0, z0=0.0):
    """沿 Z 轴的圆柱孔刀体：Ød，从 z0 起向上 depth。"""
    d, depth = float(d), float(depth)
    if d <= 0 or depth <= 0:
        raise ValueError("plate_hole: 尺寸必须大于 0")
    return Cylinder(d / 2.0, depth + 0.2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, z0 - 0.1))


def cbore_hole(thread="M4", depth=10.0, x=0.0, y=0.0, z0=0.0, head_z=None):
    """内六角圆柱头螺钉沉孔（沿 Z，从顶面 head_z 往下）：过孔贯穿 depth + 沉孔。"""
    depth = float(depth)
    cd, ch = gb.cbore(thread)
    cd_c = gb.clearance(thread)
    if head_z is None:
        head_z = z0 + depth
    thru = Cylinder(cd_c / 2.0, depth + 0.2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, z0 - 0.1))
    cb = Cylinder(cd / 2.0, ch + 0.2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, head_z - ch))
    return thru + cb


def csink_hole(thread="M4", depth=10.0, x=0.0, y=0.0, z0=0.0, head_z=None):
    """90° 沉头螺钉孔（沿 Z，锥面从顶面 head_z 往下）：过孔 + 90° 锥坑。"""
    depth = float(depth)
    hd, hs = gb.csink(thread)
    thru_d = gb.clearance(thread)
    if head_z is None:
        head_z = z0 + depth
    thru = Cylinder(thru_d / 2.0, depth + 0.2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, z0 - 0.1))
    # 顶面半径 hd/2，按 90° 锥角向下收缩至 thru_d/2
    cone_h = (hd - thru_d) / 2.0 + 0.3
    cone = Cone(bottom_radius=thru_d / 2.0 - 0.3, top_radius=hd / 2.0 + 0.4, height=cone_h + 0.4,
                align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, head_z - cone_h - 0.4))
    return thru + cone


def tapped_hole(thread="M3", depth=8.0, x=0.0, y=0.0, z0=0.0):
    """螺纹底孔刀体（沿 Z，从 z0 起深 depth，Ø = 底孔直径）。"""
    d = gb.tap_drill(thread)
    return Cylinder(float(d) / 2.0, float(depth) + 0.2, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((x, y, z0 - 0.1))


# ─────────────────────────── C. 结构特征（直接 +） ───────────────────────────

def snap_hook(x=0.0, y=0.0, z=0.0, width=6.0, arm_len=10.0, arm_t=1.5, hook_h=1.2, hook_d=0.9,
              dir_deg=0.0, chamfer_hook=True):
    """卡扣悬臂实体：从 (x,y,z) 向下伸出（-Z 方向）长 arm_len，钩子朝 +Y 凸出 hook_d。

    用法：盖子边缘处 `result = result + snap_hook(x, y, z, width=6, arm_len=10)`，
    通过 dir_deg 旋转钩子朝向（0 = +Y，90 = -X，180 = -Y，270 = +X）。
    """
    width, arm_len, arm_t = float(width), float(arm_len), float(arm_t)
    hook_h, hook_d = float(hook_h), float(hook_d)
    if min(width, arm_len, arm_t, hook_h) <= 0:
        raise ValueError("snap_hook: 尺寸必须大于 0")
    arm = Box(width, arm_t, arm_len, align=(Align.CENTER, Align.CENTER, Align.MAX))
    hook = Box(width, arm_t + hook_d, hook_h, align=(Align.CENTER, Align.MIN, Align.MAX)).translate(
        (0.0, -arm_t / 2.0, -arm_len + hook_h))
    s = arm + hook
    if chamfer_hook:
        try:
            from build123d import chamfer
            # 钩子底部前缘倒斜角，便于装配压入
            eds = s.edges().filter_by(Axis.X)
            bot = [e for e in eds if abs(e.center().Z - (-arm_len)) < 0.05 and e.center().Y > arm_t / 2.0]
            if bot:
                s = chamfer(bot, min(hook_d * 0.6, hook_h * 0.4))
        except Exception:  # noqa: BLE001
            pass
    return _place(s, x, y, z, dir_deg)


def gusset(x=0.0, y=0.0, z=0.0, leg_x=20.0, leg_z=20.0, thickness=3.0, dir_deg=0.0):
    """三角形加强筋实体：立在 XY 平面 (x,y,z) 处，一条直角边沿 +X 长 leg_x，另一条沿 +Z 高 leg_z，
    厚度 thickness 沿 Y 居中。用 dir_deg 旋转平面方向（90 = 直角边沿 +Y）。"""
    lx, lz, t = float(leg_x), float(leg_z), float(thickness)
    if min(lx, lz, t) <= 0:
        raise ValueError("gusset: 尺寸必须大于 0")
    pl = Plane(origin=(0, 0, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))  # 局部 XY = 世界 XZ
    prof = Polygon((0, 0), (lx, 0), (0, lz), align=None)
    s = extrude(pl * prof, amount=t)  # 沿 -Y 挤出 t
    s = s.translate((0.0, t / 2.0, 0.0))  # Y 居中
    return _place(s, x, y, z, dir_deg)
