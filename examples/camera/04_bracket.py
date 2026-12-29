from build123d import *
from cadlib import *

# ══════════════════════════════════════════════════════════════
#  室内枪式摄像头 · 壁装 L 形支架
#  水平托板（2 个沉头孔与机身底部 M4 螺柱对齐）+ 竖直墙板（4 个墙孔）
#  装配坐标：托板上表面 Z=0 承托机身；墙板贴 X=-80.5 墙面，位于机身后方
# ══════════════════════════════════════════════════════════════
SHELF_L = 125.5    # 托板长度 X (mm)
SHELF_W = 84.0     # 托板宽度 Y (mm)
SHELF_T = 5.0      # 托板厚度 (mm)
SHELF_R = 10.0     # 托板圆角 (mm)
SHELF_X0 = -80.5   # 托板后端 X (mm)
WALL_T = 5.3       # 墙板厚度 X (mm)
WALL_W = 80.0      # 墙板宽度 Y (mm)
# 墙板向下延伸到 Z=-60，4 个墙孔位于托板下方，装好机身也能拧膨胀螺丝
WALL_Z0 = -60.0    # 墙板底端 Z (mm)
WALL_Z1 = 30.0     # 墙板顶端 Z (mm)
WALL_R = 10.0      # 墙板圆角 (mm)
# 托板固定孔 X 与机身底部 M4 螺柱 (±25) 对齐
HOLE_X = 25.0      # 托板固定孔 X (mm)
HOLE_D = 4.5       # 机身 M4 过孔直径 (mm)
HOLE_CB = 8.0      # 托板沉孔直径 (mm)
HOLE_CB_DEPTH = 2.8  # 托板沉孔深度 (mm)
WALL_HOLE_Y = 24.0   # 墙孔中心 Y (mm)
WALL_HOLE_Z1 = -45.0  # 上排墙孔高度 (mm)
WALL_HOLE_Z2 = -25.0  # 下排墙孔高度 (mm)
WALL_HOLE_D = 5.5    # 墙孔直径 (mm)
WALL_CB = 9.5        # 墙孔沉孔直径 (mm)
WALL_CB_DEPTH = 3.0  # 墙孔沉孔深度 (mm)

WALL_X1 = SHELF_X0 + WALL_T     # 墙板内侧面 -75.2（与机身背面留 0.2 间隙）


def zplate(lx, wy, t, r, x0, yc=0.0, z0=0.0):
    """水平圆角板：X 从 x0 起长 lx，Y 宽 wy，Z 从 z0 起厚 t，圆角 r。"""
    s = extrude(RectangleRounded(lx, wy, r), amount=t)
    return s.translate((x0 + lx / 2, yc, z0))


def xplate(lx, wy, hz, r, x0, yc=0.0, zc=0.0):
    """竖直圆角板（厚度沿 X）：X 从 x0 起厚 lx，Y 宽 wy，Z 高 hz，圆角 r。"""
    s = extrude(RectangleRounded(hz, wy, r), amount=lx)
    return (Rot(Y=90) * s).translate((x0, yc, zc))


def xcyl(d, length, x0, y, z):
    return Cylinder(d / 2, length, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
        .rotate(Axis.Y, 90).translate((x0, y, z))


# ① 水平托板（上表面 Z=0）
part = zplate(SHELF_L, SHELF_W, SHELF_T, SHELF_R, SHELF_X0, 0.0, -SHELF_T)

# ② 竖直墙板（与托板后端重叠 5mm 融合，底端略低于托板、顶端高出 30mm 贴靠机身背面）
wall_h = WALL_Z1 - WALL_Z0
part = part + xplate(WALL_T, WALL_W, wall_h, WALL_R, SHELF_X0, 0.0, (WALL_Z0 + WALL_Z1) / 2)

# ③ 托板 2 个 M4 沉头孔（从下方穿入机身底部螺柱）
for sx in (-HOLE_X, HOLE_X):
    part = part - Cylinder(HOLE_D / 2, 8.0, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((sx, 0, -6.0))
    part = part - Cylinder(HOLE_CB / 2, HOLE_CB_DEPTH, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
        .translate((sx, 0, -SHELF_T))

# ④ 墙板 4 个沉头墙孔（膨胀螺丝固定在墙面）
for wy in (-WALL_HOLE_Y, WALL_HOLE_Y):
    for wz in (WALL_HOLE_Z1, WALL_HOLE_Z2):
        part = part - xcyl(WALL_HOLE_D, 12.0, SHELF_X0 - 2.5, wy, wz)
        part = part - xcyl(WALL_CB, WALL_CB_DEPTH + 1.5, WALL_X1 - WALL_CB_DEPTH, wy, wz)

result = part
