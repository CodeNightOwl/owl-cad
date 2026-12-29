from build123d import *
from cadlib import *

# ══════════════════════════════════════════════════════════════
#  手持遥控器 · 后壳（底部电池仓 + 螺丝柱 + 加强筋 + 检修口）
#  与 02_front_shell.py / 03_keypad.py / 04_battery_door.py 按同一坐标系装配
# ══════════════════════════════════════════════════════════════
L = 160.0          # 外壳长度 (mm)
W = 48.0           # 外壳宽度 (mm)
H = 16.0           # 后壳高度 (mm)
WALL = 2.0         # 壁厚 (mm)
R = 10.0           # 外形圆角 (mm)
BOSS_D = 5.0       # 螺丝柱外径 (mm)
BOSS_HOLE = 2.0    # 螺丝底孔直径 (mm)
BOSS_H = 13.0      # 螺丝柱高度 (mm)
BOSS_MARGIN = 8.0  # 螺丝柱中心距外形边 (mm)
BATT_X = -40.0     # 电池仓中心 X (mm)
BATT_L = 50.0      # 电池仓内长 (mm)
BATT_W = 24.0      # 电池仓内宽 (mm)
COMP_H = 5.0       # 电池仓围栏高度 (mm)
COMP_WALL = 1.2    # 电池仓围栏壁厚 (mm)

# ① 主体：顶部开口的圆角外壳
part = shell(L, W, H, wall=WALL, corner_r=R, floor=WALL)

# ② 电池仓围栏（两节 AAA 并排）——外框 + 中隔板 + 两端触点座
comp_lo = BATT_L + 2 * COMP_WALL
comp_wo = BATT_W + 2 * COMP_WALL
ring = rounded_box(comp_lo, comp_wo, COMP_H + 0.5, 3.0, z0=WALL - 0.5) \
     - rounded_box(BATT_L, BATT_W, COMP_H + 3.0, 2.0, z0=WALL)
ring = ring.translate((BATT_X, 0, 0))
divider = Box(BATT_L - 1.0, 1.2, COMP_H, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
    .translate((BATT_X, 0, WALL))
contacts = Compound(children=[
    Box(1.6, BATT_W - 2.0, COMP_H - 1.0, align=(Align.CENTER, Align.CENTER, Align.MIN))
    .translate((BATT_X + dx, 0, WALL))
    for dx in (-(BATT_L / 2 - 0.8), +(BATT_L / 2 - 0.8))
])
part = part + ring + divider + contacts

# ③ 四角 M2.5 螺丝柱（盲孔自攻）
part = part + corner_bosses(L, W, BOSS_H, margin=BOSS_MARGIN, hole_d=BOSS_HOLE,
                             boss_d=BOSS_D, z0=0.0, through=False)

# ④ PCB 支撑柱（4 个，高 7）
part = part + standoffs([(20.0, -15.0), (20.0, 15.0), (58.0, -15.0), (58.0, 15.0)],
                        height=7.0, hole_d=1.6, od=4.0, z0=WALL, through=False)

# ⑤ 内腔纵向加强筋（靠左右内壁各一条）
for ry in (-(W / 2 - WALL - 0.6), +(W / 2 - WALL - 0.6)):
    part = part + Box(74.0, 1.0, 4.0, align=(Align.MIN, Align.CENTER, Align.MIN)) \
        .translate((-10.0, ry, WALL))

# ⑥ 电池仓底部检修口（贯穿底板）+ 电池盖沉台（深 1.0）
opening = rounded_box(BATT_L - 1.6, BATT_W - 0.6, 8.0, 2.5, z0=-1.0).translate((BATT_X, 0, 0))
recess = rounded_box(BATT_L - 1.6, BATT_W - 0.6, 2.0, 3.2, z0=-1.0).translate((BATT_X, 0, 0))
part = part - opening - recess

# ⑦ +X 端红外发射窗 Ø5（位于上沿）
part = part - Cylinder(2.5, WALL + 8.0).rotate(Axis.Y, 90).translate((L / 2, 0, H - 4.5))

# ⑧ -X 端挂绳孔 Ø4 + 内凸台
part = part + Cylinder(5.0, 5.0).rotate(Axis.Y, 90).translate((-L / 2 + 2.5, 0, 8.0))
part = part - Cylinder(2.0, WALL + 10.0).rotate(Axis.Y, 90).translate((-L / 2, 0, 8.0))

# ⑨ 底部防滑脚垫（4 个 Ø7×0.6，与底板重叠融合）
for fx in (-56.0, 56.0):
    for fy in (-15.0, 15.0):
        part = part + Cylinder(3.5, 1.2, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
            .translate((fx, fy, -0.6))

result = part
