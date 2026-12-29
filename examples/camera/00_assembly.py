from build123d import *
from cadlib import *
import math

"""室内枪式摄像头 · 整机装配（机身 + 前盖 + 遮阳罩 + 壁装支架）
由各零件脚本自动合并（examples/make_assembly.py 生成），所有零件共用同一装配坐标系。
result 为 Compound：一次看到整机装配效果；把下方参数 PART_GAP 调大（例如 25~60）即可沿 X 展开成爆炸图。
"""

PART_GAP = 0.0     # 爆炸间距 (mm)


def make_body():
    """02_body.py"""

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

    return part


def make_front_cover():
    """01_front_cover.py"""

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

    return part


def make_sunshield():
    """03_sunshield.py"""

    # ══════════════════════════════════════════════════════════════
    #  室内枪式摄像头 · 户外遮阳防雨罩
    #  顶板（前伸 30mm 挡雨檐）+ 左右下垂裙边 + 后端裙边 + 4 个固定孔
    #  装配坐标：扣在机身顶部 Z=76 上，罩体占 Z=64~79、X=-78~105
    # ══════════════════════════════════════════════════════════════
    SH_L = 183.0       # 顶板长度 X (mm)
    SH_W = 100.0       # 顶板宽度 Y (mm)
    SH_T = 3.0         # 顶板厚度 (mm)
    SH_R = 12.0        # 顶板圆角 (mm)
    SH_X0 = -78.0      # 顶板后端 X (mm)
    CAM_TOP = 76.0     # 机身顶面高度 / 顶板底面 Z (mm)
    FRONT_X = 75.0     # 机身前端面 X (mm)
    SKIRT_T = 3.0      # 裙边厚度 (mm)
    SKIRT_Z0 = 64.0    # 裙边底沿高度 (mm)
    SKIRT_TOP = 77.5   # 裙边顶面高度 (mm)  嵌入顶板 1.5
    FIX_D = 4.5        # 顶板固定孔直径 (mm)
    FIX_XS = (-55.0, 60.0)   # 固定孔 X 位置
    FIX_Y = 22.0       # 固定孔 Y 位置

    CX = SH_X0 + SH_L / 2
    FLAT_X1, FLAT_X2 = SH_X0 + SH_R, SH_X0 + SH_L - SH_R     # 两侧平面段 -66 ~ 93
    FLAT_Y = SH_W / 2 - SH_R                                  # 后沿平面段 ±38
    SK_H = SKIRT_TOP - SKIRT_Z0

    # ① 顶板（前伸挡雨檐：机身前面在 X=75，顶板到 X=105）
    part = extrude(RectangleRounded(SH_L, SH_W, SH_R), amount=SH_T).translate((CX, 0, CAM_TOP))

    # ② 左右下垂裙边（贴顶板两侧平面段，比机身每侧宽出 5mm）
    side_len = FLAT_X2 - FLAT_X1 + 1.0
    for sy in (-1.0, 1.0):
        skirt = rounded_box(side_len, SKIRT_T, SK_H, 1.4, z0=SKIRT_Z0) \
            .translate((CX, sy * (SH_W / 2 - SKIRT_T / 2), 0))
        part = part + skirt

    # ③ 后端裙边（贴后沿平面段，挂在机身后面）
    back = Box(SKIRT_T, 2 * FLAT_Y - 2.0, SK_H, align=(Align.MIN, Align.CENTER, Align.MIN)) \
        .translate((SH_X0, 0, SKIRT_Z0))
    part = part + back

    # ④ 4 个固定孔 Ø4.5（螺钉把遮阳罩锁在机身顶面）
    for fx in FIX_XS:
        for fy in (-FIX_Y, FIX_Y):
            part = part - Cylinder(FIX_D / 2, 8.0, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
                .translate((fx, fy, CAM_TOP - 1.0))

    return part


def make_bracket():
    """04_bracket.py"""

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

    return part

_parts = [make_body(), make_front_cover(), make_sunshield(), make_bracket()]
result = Compound(children=[t.translate((PART_GAP * i, 0, 0)) for i, t in enumerate(_parts)])
