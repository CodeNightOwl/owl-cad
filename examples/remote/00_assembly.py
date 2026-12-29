from build123d import *
from cadlib import *
import math

"""手持遥控器 · 整机装配（后壳 + 前盖 + 按键 + 电池盖）
由各零件脚本自动合并（examples/make_assembly.py 生成），所有零件共用同一装配坐标系。
result 为 Compound：一次看到整机装配效果；把下方参数 PART_GAP 调大（例如 25~60）即可沿 X 展开成爆炸图。
"""

PART_GAP = 0.0     # 爆炸间距 (mm)


def make_back_shell():
    """01_back_shell.py"""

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

    return part


def make_front_shell():
    """02_front_shell.py"""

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

    return part


def make_keypad():
    """03_keypad.py"""

    # ══════════════════════════════════════════════════════════════
    #  手持遥控器 · 硅胶按键件（整片连体：12 数字键 + 导航环 + OK + 电源键）
    #  装配坐标：底板 Z=15.0~15.8（藏在前盖 16.0 下方），键帽顶面高出面板 1.4mm
    # ══════════════════════════════════════════════════════════════
    # 键帽比前盖按键孔（9.6×8.2）单边小 0.3；顶面高出面板 1.4，根部嵌入底板 0.4
    KEY_W = 9.0        # 键帽宽 (mm)
    KEY_H = 7.6        # 键帽高 (mm)
    KEY_R = 1.8        # 键帽圆角 (mm)
    KEY_TOP = 19.4     # 键帽顶面高度 (mm)
    KEY_BOT = 15.4     # 键帽根部高度 (mm)
    SHEET_Z = 15.0     # 硅胶底板底面 (mm)
    SHEET_T = 0.8      # 硅胶底板厚度 (mm)
    SHEET_L = 79.5     # 硅胶底板长度 (mm)
    SHEET_W = 39.5     # 硅胶底板宽度 (mm)
    RING_OD = 21.4     # 导航环外径 (mm)
    RING_ID = 11.0     # 导航环内径 (mm)
    OK_D = 10.6        # OK 键直径 (mm)
    PWR_X = 46.0       # 电源键中心 X (mm)
    PWR_Y = 16.0       # 电源键中心 Y (mm)
    PWR_D = 6.2        # 电源键直径 (mm)

    KEY_COLS = (-44.0, -30.0, -16.0)
    KEY_ROWS = (-15.6, -5.2, 5.2, 15.6)
    NAV_X = 11.0

    # ① 硅胶底板（连体膜片，右端止于 LCD 窗口之前，靠一条薄膜舌连接电源键）
    part = rounded_box(SHEET_L, SHEET_W, SHEET_T, 4.0, z0=SHEET_Z).translate((-12.25, 0, 0))
    part = part + Box(22.0, 6.0, SHEET_T, align=(Align.MIN, Align.CENTER, Align.MIN)) \
        .translate((27.0, PWR_Y, SHEET_Z))

    # ② 12 个数字键帽
    key_h = KEY_TOP - KEY_BOT
    for kx in KEY_COLS:
        for ky in KEY_ROWS:
            part = part + rounded_box(KEY_W, KEY_H, key_h, KEY_R, z0=KEY_BOT).translate((kx, ky, 0))

    # ③ 导航环（圆环柱）+ 中间 OK 键
    ring = Cylinder(RING_OD / 2, key_h, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
         - Cylinder(RING_ID / 2, key_h + 1.0, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((0, 0, KEY_BOT - 0.5))
    part = part + ring.translate((NAV_X, 0, KEY_BOT))
    part = part + Cylinder(OK_D / 2, 4.3, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((NAV_X, 0, KEY_BOT))

    # ④ 电源键（圆形，略矮，防误触）
    part = part + Cylinder(PWR_D / 2, 3.5, align=(Align.CENTER, Align.CENTER, Align.MIN)).translate((PWR_X, PWR_Y, KEY_BOT))

    return part


def make_battery_door():
    """04_battery_door.py"""

    # ══════════════════════════════════════════════════════════════
    #  手持遥控器 · 电池盖（嵌入后壳底部沉台，两片弹性卡舌插入电池仓）
    #  装配坐标：盖板 Z=0~1.0 与后壳底面平齐；卡舌向上伸入电池仓两端
    # ══════════════════════════════════════════════════════════════
    BATT_X = -40.0     # 电池仓中心 X (mm)
    # 后壳沉台 48.4×23.4，盖板单边留 0.2 间隙
    DOOR_L = 48.0      # 盖板长度 (mm)
    DOOR_W = 23.0      # 盖板宽度 (mm)
    DOOR_T = 1.0       # 盖板厚度 (mm)
    DOOR_R = 2.9       # 盖板圆角 (mm)
    TAB_T = 0.9        # 卡舌厚度 (mm)
    TAB_W = 12.0       # 卡舌宽度 (mm)
    TAB_H = 2.6        # 卡舌伸出高度 (mm)
    GRIP_N = 3         # 防滑纹条数

    # ① 盖板
    part = rounded_box(DOOR_L, DOOR_W, DOOR_T, DOOR_R, z0=0.0).translate((BATT_X, 0, 0))

    # ② 两端弹性卡舌（插入电池仓内壁，把电池压住）
    for sx in (-1.0, 1.0):
        tab = Box(TAB_T, TAB_W, TAB_H, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
            .translate((BATT_X + sx * (DOOR_L / 2 - 0.65), 0, DOOR_T - 0.4))
        part = part + tab

    # ③ 底面防滑纹（-X 端三道细筋，方便拇指推开）
    for i in range(GRIP_N):
        gx = BATT_X - DOOR_L / 2 + 5.0 + i * 2.6
        part = part + Box(1.2, 14.0, 0.8, align=(Align.CENTER, Align.CENTER, Align.MIN)) \
            .translate((gx, 0, -0.4))

    return part

_parts = [make_back_shell(), make_front_shell(), make_keypad(), make_battery_door()]
result = Compound(children=[t.translate((PART_GAP * i, 0, 0)) for i, t in enumerate(_parts)])
