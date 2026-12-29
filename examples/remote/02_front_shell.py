from build123d import *
from cadlib import *

# ══════════════════════════════════════════════════════════════
#  手持遥控器 · 前壳 / 面板（12 键 + 导航环 + OK + LCD 窗 + 电源 + LED）
#  装配坐标：后壳占 Z=0~16，前盖顶板占 Z=16~18，止口向下插入后壳内腔
# ══════════════════════════════════════════════════════════════
L = 160.0          # 外壳长度 (mm)
W = 48.0           # 外壳宽度 (mm)
H_TOTAL = 18.0     # 整机总高 (mm)
TOP_T = 2.0        # 前盖顶板厚度 (mm)
WALL = 2.0         # 后壳壁厚 (mm)
R = 10.0           # 外形圆角 (mm)
LIP_T = 1.5        # 止口壁厚 (mm)
LIP_H = 3.0        # 止口高度 (mm)
CLEAR = 0.25       # 止口与后壳内腔单边间隙 (mm)
KEY_W = 9.6        # 按键孔宽 (mm)
KEY_H = 8.2        # 按键孔高 (mm)
KEY_R = 2.0        # 按键孔圆角 (mm)
NAV_D = 21.6       # 导航环孔直径 (mm)
LCD_L = 34.0       # LCD 窗口长 (mm)
LCD_W = 16.0       # LCD 窗口宽 (mm)
BEZEL_L = 38.0     # LCD 凸起边框长 (mm)
BEZEL_W = 20.0     # LCD 凸起边框宽 (mm)
BEZEL_H = 0.8      # LCD 边框凸起高度 (mm)
CB_D = 5.6         # 螺丝沉孔直径 (mm)
CB_DEPTH = 1.2     # 螺丝沉孔深度 (mm)
SCREW_D = 2.8      # M2.5 过孔直径 (mm)

Z0 = H_TOTAL - TOP_T            # 顶板底面 16.0
# 按键布局：3 列 × 4 行（数字键区）
KEY_COLS = (-44.0, -30.0, -16.0)
KEY_ROWS = (-15.6, -5.2, 5.2, 15.6)
NAV_X = 11.0      # 导航环中心 X
LCD_X = 46.0      # LCD 中心 X
PWR_X, PWR_Y = 46.0, 16.0    # 电源键中心
LED_X, LED_Y = 46.0, -13.0   # 指示灯中心
BOSS_PTS = [(-72.0, -16.0), (-72.0, 16.0), (72.0, -16.0), (72.0, 16.0)]

# ① 顶板
part = rounded_box(L, W, TOP_T, R, z0=Z0)

# ② 向下止口（外尺寸比后壳内腔小 CLEAR，0.5mm 嵌入顶板保证融合）
lo, wo = L - 2 * WALL - 2 * CLEAR, W - 2 * WALL - 2 * CLEAR
ro = R - WALL - CLEAR
lip_top = Z0 + 0.5
lip_outer = rounded_box(lo, wo, LIP_H, ro, z0=lip_top - LIP_H)
lip_inner = rounded_box(lo - 2 * LIP_T, wo - 2 * LIP_T, LIP_H + 2.0, ro - LIP_T, z0=lip_top - LIP_H - 1.0)
part = part + (lip_outer - lip_inner)

# ③ LCD 凸起边框（与顶板融合）
part = part + rounded_box(BEZEL_L, BEZEL_W, BEZEL_H + 0.6, 3.1, z0=H_TOTAL - 0.6) \
    .translate((LCD_X, 0, 0))

# ④ 按键孔 3×4
for kx in KEY_COLS:
    for ky in KEY_ROWS:
        part = part - rounded_box(KEY_W, KEY_H, 6.0, KEY_R, z0=14.0).translate((kx, ky, 0))

# ⑤ 导航环孔 Ø21.6（中间另由按键件的 OK 键填充）
part = part - Cylinder(NAV_D / 2, 6.0, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
    .translate((NAV_X, 0, 14.0))

# ⑥ LCD 窗口 34×16 R2.2（贯穿边框与顶板）
part = part - rounded_box(LCD_L, LCD_W, 6.0, 2.2, z0=14.0).translate((LCD_X, 0, 0))

# ⑦ 电源键孔 Ø6.6 与 指示灯孔 Ø2.6
part = part - Cylinder(3.3, 6.0, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((PWR_X, PWR_Y, 14.0))
part = part - Cylinder(1.3, 6.0, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((LED_X, LED_Y, 14.0))

# ⑧ 四角螺丝沉孔 Ø5.6 深 1.2 + 过孔 Ø2.8
for bx, by in BOSS_PTS:
    part = part - Cylinder(CB_D / 2, CB_DEPTH + 1.0, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
        .translate((bx, by, H_TOTAL - CB_DEPTH))
    part = part - Cylinder(SCREW_D / 2, 8.0, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
        .translate((bx, by, 13.0))

result = part
