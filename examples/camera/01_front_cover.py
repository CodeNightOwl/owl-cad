from build123d import *
from cadlib import *
import math

# ══════════════════════════════════════════════════════════════
#  室内枪式摄像头 · 前盖 / 镜头面板
#  镜头凸台环 + 6 颗红外补光灯孔 + 状态灯 + 麦克风 + 4×M3 沉头螺丝 + 止口
#  装配坐标：机身占 X=-75~75、Y=±42、Z=0~76；前盖占 X=75~87，镜头朝 +X
# ══════════════════════════════════════════════════════════════
L = 84.0           # 机身宽度 Y (mm)
H = 76.0           # 机身高度 Z (mm)
T = 12.0           # 前盖厚度 X (mm)
R = 14.0           # 外形圆角 (mm)
WALL = 2.5         # 机身壁厚 (mm)
CLEAR = 0.25       # 止口与机身内腔单边间隙 (mm)
LIP_T = 1.5        # 止口壁厚 (mm)
LIP_H = 4.5        # 止口长度 (mm)
LENS_OD = 40.0     # 镜头凸台环外径 (mm)
LENS_BORE = 32.0   # 镜头让位沉孔直径 (mm)
LENS_TUBE = 3.0    # 凸台环凸出高度 (mm)
LENS_HOLE = 16.0   # 镜头通光孔直径 (mm)
IR_D = 5.0         # 红外灯孔直径 (mm)
IR_PCD = 52.0      # 红外灯分布圆直径 (mm)
IR_N = 6           # 红外灯数量
LED_D = 3.0        # 状态指示灯孔直径 (mm)
MIC_D = 2.0        # 麦克风孔直径 (mm)
SCREW_Y = 32.0     # 螺丝孔中心 Y (mm)
SCREW_DZ = 24.0    # 螺丝孔中心距机身高度中心 (mm)
CB_D = 6.2         # M3 沉孔直径 (mm)
CB_DEPTH = 3.0     # M3 沉孔深度 (mm)
SCREW_D = 3.4      # M3 过孔直径 (mm)

CZ = H / 2
FACE = 75.0 + T     # 前脸平面 X=87
X0 = 75.0           # 前盖起始 X


def xplate(lx, wy, hz, r, x0, yc=0.0, zc=CZ):
    """厚度沿 X 的圆角板：X 从 x0 起长 lx，Y 宽 wy，Z 高 hz，YZ 平面圆角 r。"""
    s = extrude(RectangleRounded(hz, wy, r), amount=lx)
    return (Rot(Y=90) * s).translate((x0, yc, zc))


def xcyl(d, length, x0, y, z):
    """轴线沿 +X 的圆柱：从 x0 起长 length，中心 (y, z)。"""
    return Cylinder(d / 2, length, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
        .rotate(Axis.Y, 90).translate((x0, y, z))


# ① 前盖面板（84×76 R14，厚 12）
part = xplate(T, L, H, R, X0)

# ② 向内止口环（外 78.5×70.5 R11.25，壁厚 1.5，插入机身内腔 4mm）
lo, ho = L - 2 * WALL - 2 * CLEAR, H - 2 * WALL - 2 * CLEAR
ro = R - WALL - CLEAR
lip_outer = xplate(LIP_H, lo, ho, ro, X0 - 4.0)
lip_inner = xplate(LIP_H + 1.5, lo - 2 * LIP_T, ho - 2 * LIP_T, ro - LIP_T, X0 - 5.0)
part = part + (lip_outer - lip_inner)

# ③ 镜头凸台环（外 Ø40，凸出 3mm，内孔 Ø32 深 4.5 的让位沉孔）
barrel = xcyl(LENS_OD, LENS_TUBE + 0.5, FACE - 0.5, 0.0, CZ) \
       - xcyl(LENS_BORE, LENS_TUBE + 4.0, FACE - 1.0, 0.0, CZ)
part = part + barrel

# ④ 镜头通光孔 Ø16（贯穿面板）
part = part - xcyl(LENS_HOLE, 26.0, 70.0, 0.0, CZ)

# ⑤ 6 颗红外补光灯孔 Ø5，均匀分布在 Ø52 分度圆上
for i in range(IR_N):
    a = math.radians(30.0 + 360.0 * i / IR_N)
    part = part - xcyl(IR_D, 20.0, 70.0, (IR_PCD / 2) * math.sin(a), CZ + (IR_PCD / 2) * math.cos(a))

# ⑥ 状态指示灯孔 Ø3、麦克风孔 Ø2（下沿两侧）
part = part - xcyl(LED_D, 20.0, 70.0, -20.0, 8.0)
part = part - xcyl(MIC_D, 20.0, 70.0, 20.0, 8.0)

# ⑦ 4 个 M3 沉头螺丝孔（沉孔 Ø6.2 深 3 + 过孔 Ø3.4）
for sy in (-SCREW_Y, SCREW_Y):
    for sz in (CZ - SCREW_DZ, CZ + SCREW_DZ):
        part = part - xcyl(CB_D, CB_DEPTH + 1.0, FACE - CB_DEPTH, sy, sz)
        part = part - xcyl(SCREW_D, 24.0, 68.0, sy, sz)

result = part
