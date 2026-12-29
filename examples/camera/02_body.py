from build123d import *
from cadlib import *

# ══════════════════════════════════════════════════════════════
#  室内枪式摄像头 · 机身筒壳（前端开口朝 +X）
#  一体注塑筒壳：4 根贯穿螺丝柱 + 4 个 PCB 支撑柱 + 底部 2×M4 支架螺柱
#  + 后端进线孔 + 底部排水孔 + 两侧散热槽
# ══════════════════════════════════════════════════════════════
LEN = 150.0        # 机身长度 X (mm)
W = 84.0           # 机身宽度 Y (mm)
H = 76.0           # 机身高度 Z (mm)
WALL = 2.5         # 壁厚 (mm)
R = 14.0           # 外形圆角 (mm)
PILLAR_OD = 6.0    # 贯穿螺丝柱外径 (mm)
PILLAR_HOLE = 2.5  # 螺丝柱自攻底孔 (mm)
PILLAR_Y = 32.0    # 螺丝柱中心 Y (mm)
PILLAR_DZ = 24.0   # 螺丝柱中心距高度中心 (mm)
PILLAR_TOP = 73.0  # 螺丝柱前端面 X (mm)
PILLAR_DEPTH = 12.0  # 前端盲孔深度 (mm)
PCB_X = -56.0      # PCB 支撑柱前端面 X (mm)
PCB_Y = 22.0       # PCB 支撑柱中心 Y (mm)
PCB_DZ = 22.0      # PCB 支撑柱中心距高度中心 (mm)
PCB_OD = 7.0       # PCB 支撑柱外径 (mm)
PCB_HOLE = 2.5     # PCB 支撑柱自攻底孔 (mm)
MOUNT_X = 25.0     # 底部 M4 支架螺柱 X (mm)
MOUNT_OD = 10.0    # 底部螺柱外径 (mm)
MOUNT_HOLE = 3.3   # M4 底孔直径 (mm)
CABLE_D = 12.0     # 后端进线孔直径 (mm)
CABLE_Z = 16.0     # 后端进线孔中心高度 (mm)
DRAIN_D = 4.0      # 底部排水孔直径 (mm)

CZ = H / 2
KEY_Z1, KEY_Z2 = CZ - PILLAR_DZ, CZ + PILLAR_DZ   # 14 / 62
PCB_Z1, PCB_Z2 = CZ - PCB_DZ, CZ + PCB_DZ          # 16 / 60


def xcyl(d, length, x0, y, z):
    """轴线沿 +X 的圆柱：从 x0 起长 length，中心 (y, z)。"""
    return Cylinder(d / 2, length, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
        .rotate(Axis.Y, 90).translate((x0, y, z))


def xboss(x0, y, z, length, hole_d=0.0, od=6.0, depth=None):
    """沿 +X 的圆柱柱，前端 (+X 端) 带盲孔。"""
    b = xcyl(od, length, x0, y, z)
    if hole_d > 0:
        dep = depth if depth else max(length - 0.6, 1.0)
        b = b - xcyl(hole_d, dep + 1.0, x0 + length - dep, y, z)
    return b


# ① 主体：圆角外壳绕 Y 轴转 90°，开口朝 +X，后壁在 X=-75
body = shell(H, W, LEN, wall=WALL, corner_r=R)
part = (Rot(Y=90) * body).translate((-LEN / 2, 0, CZ))

# ② 4 根贯穿螺丝柱（从前端 X=73 打到后壁，前端盲孔深 12，给前盖 M3 自攻）
back_in = -LEN / 2 + WALL          # -72.5 后壁内表面
for sy in (-PILLAR_Y, PILLAR_Y):
    for sz in (KEY_Z1, KEY_Z2):
        part = part + xboss(back_in - 1.5, sy, sz, PILLAR_TOP - (back_in - 1.5),
                            hole_d=PILLAR_HOLE, od=PILLAR_OD, depth=PILLAR_DEPTH)

# ③ 4 个 PCB 支撑柱（从后壁向前伸出到 X=-56）
for sy in (-PCB_Y, PCB_Y):
    for sz in (PCB_Z1, PCB_Z2):
        part = part + xboss(back_in - 0.5, sy, sz, PCB_X - (back_in - 0.5),
                            hole_d=PCB_HOLE, od=PCB_OD)

# ④ 底部 2 个 M4 支架螺柱（用于固定壁装支架）
for mx in (-MOUNT_X, MOUNT_X):
    part = part + Cylinder(MOUNT_OD / 2, 10.5, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
        .translate((mx, 0, 1.5))
    part = part - Cylinder(MOUNT_HOLE / 2, 11.0, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
        .translate((mx, 0, -1.0))

# ⑤ 底部排水孔 Ø4
part = part - Cylinder(DRAIN_D / 2, 6.0, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
    .translate((-52.0, 0, -1.5))

# ⑥ 后端进线孔 Ø12 + 内部加强凸台
part = part + xcyl(20.0, 4.0, back_in - 0.5, 0, CABLE_Z)
part = part - xcyl(CABLE_D, 9.0, -LEN / 2 - 2.0, 0, CABLE_Z)

# ⑦ 两侧散热槽（每侧 3 条圆头长槽 2.5×5）
grille = vent_grille(15.5, 8.0, cols=3, rows=1, slot_w=2.5, slot_h=5.0, gap=4.0, depth=10.0)
part = part - grille.translate((-58.0, W / 2, 16.0))
part = part - grille.translate((-58.0, -W / 2, 16.0))

result = part
