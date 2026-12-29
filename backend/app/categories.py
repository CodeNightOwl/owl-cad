# -*- coding: utf-8 -*-
"""产品分类：每类的名称、图标、欢迎语、默认示例脚本、是否支持外观方案确认流程。"""

DEFAULT_ENCLOSURE_CODE = '''from build123d import *
from cadlib import *

# ── 塑胶外壳尺寸参数（mm）──
LENGTH = 120.0      # 长（X）
WIDTH = 80.0        # 宽（Y）
HEIGHT = 45.0       # 高（Z）
WALL = 2.0          # 侧壁/底厚
CORNER_R = 6.0      # 外侧竖直圆角
BOSS_MARGIN = 8.5   # 螺丝柱中心到外形边距离
BOSS_OD = 6.5       # 螺丝柱外径
BOSS_HOLE = 2.5     # M3 自攻螺丝底孔
BOSS_H = 41.0       # 螺丝柱高度

result = shell(LENGTH, WIDTH, HEIGHT, wall=WALL, corner_r=CORNER_R)
result = result + corner_bosses(LENGTH, WIDTH, BOSS_H, margin=BOSS_MARGIN,
                                hole_d=BOSS_HOLE, boss_d=BOSS_OD)

# X=+LENGTH/2 端面：USB-C 开口（9.2×3.6mm）
usb = panel_cutouts(20, 10, WALL * 5, [("rect", 9.2, 3.6, 0, 0)],
                    x=LENGTH / 2, y=0, z=18, rotate_z=90)
result = result - usb

# Y=-WIDTH/2 侧面：散热格栅
vent = vent_grille(48, 20, cols=6, rows=1, slot_w=2.5, gap=3.5, depth=WALL * 5)
vent = vent.translate((0, -WIDTH / 2, 24))
result = result - vent
'''

DEFAULT_SHEET_CODE = '''from build123d import *
from sheetlib import *

# ── 钣金盒体尺寸参数（mm）──
LENGTH = 200.0      # 长（X，外轮廓）
WIDTH = 150.0       # 宽（Y，外轮廓）
HEIGHT = 80.0       # 高（Z，含底板厚度）
THICK = 2.0         # 板厚
BEND_R = 2.0        # 内折弯半径（默认 = 板厚）
K_FACTOR = 0.40     # 折弯系数（冷轧钢 0.40 / 铝 0.42 / 铜 0.44）

# 底板孔位（相对外形中心 XY，与零件坐标系一致）
BOT_HOLES = {"round": [(5.0, -70.0, 0.0), (5.0, 70.0, 0.0)]}   # (孔径, x, y)

result = sheet_box(LENGTH, WIDTH, HEIGHT, t=THICK, bend_r=BEND_R)

# 钣金展开图（供导出 DXF / SVG 下料）
flat, FLAT_INFO = sheet_box_flat(
    LENGTH, WIDTH, HEIGHT, t=THICK, bend_r=BEND_R, k_factor=K_FACTOR,
    holes=BOT_HOLES, return_dict=True)
'''

DEFAULT_MECH_CODE = '''from build123d import *
from mechlib import *
import gb

# ── 带颈法兰盘（mm）──
OD = 100.0          # 法兰外径
THK = 12.0          # 法兰厚度
BORE = 32.0         # 中心通孔
HUB_D = 58.0        # 颈部外径
HUB_H = 16.0        # 颈部高出法兰面的高度
PCD = 78.0          # 螺栓孔分布圆直径
NBOLT = 6           # 螺栓孔数量
BOLT_D = gb.clearance("M8")   # M8 螺栓过孔 Ø9.0

result = flange(OD, THK, BORE, pcd=PCD, n_bolts=NBOLT, bolt_d=BOLT_D,
                hub_d=HUB_D, hub_h=HUB_H, neck_r=4.0, outer_chamfer=1.5)
'''

DEFAULT_BRACKET_CODE = '''from build123d import *
from mechlib import *
import gb

# ── L 形安装支架（mm）──
W = 80.0            # 宽度（X）
D = 60.0            # 底板深度（Y）
H = 60.0            # 总高（Z，含底板厚度）
T = 6.0             # 板厚
HOLE = gb.clearance("M6")   # M6 通孔 Ø6.6

result = l_bracket(
    W, D, H, t=T, corner_r=4.0, gusset=True,
    base_holes=[(HOLE, -27.0, 0.0), (HOLE, 27.0, 0.0)],
    base_slots=[("slot", HOLE, 16.0, -27.0, -14.0, "y"), ("slot", HOLE, 16.0, 27.0, -14.0, "y")],
    wall_holes=[(HOLE, -27.0, 40.0), (HOLE, 27.0, 40.0)],
)
'''

DEFAULT_GENERAL_CODE = '''from build123d import *
from cadlib import *

# ── 桌面手机支架（mm）──
W = 80.0          # 宽度（X）
D = 76.0          # 底座深度（Y）
T = 6.0           # 底座厚度
CORNER_R = 8.0    # 底座圆角
LIP_H = 14.0      # 前挡边高度
LIP_T = 6.0       # 前挡边厚度
BACK_H = 72.0     # 靠背长度
BACK_T = 6.0      # 靠背厚度
TILT = 18.0       # 靠背后仰角度（度）

base = rounded_box(W, D, T, corner_r=CORNER_R, z0=0)
lip = rounded_box(W, LIP_T, LIP_H, corner_r=4.0, z0=0).translate((0, -D / 2 + LIP_T / 2, T - 1))
back = rounded_box(W, BACK_T, BACK_H, corner_r=4.0, z0=0)
back = back.rotate(Axis.X, -TILT).translate((0, 14.0, T - 2))
result = base + lip + back

# 底部两个充电线过线缺口
for sx in (-22.0, 22.0):
    result = result - Box(14, LIP_T + 2, 10).translate((sx, -D / 2 + LIP_T / 2, T + 2))
'''

CATEGORIES = {
    "plastic_enclosure": {
        "name": "塑胶外壳",
        "icon": "box",
        "color": "#60a5fa",
        "desc": "注塑/3D 打印电子产品外壳：圆角造型、均匀壁厚、螺丝柱、加强筋、散热格栅、接口开孔、顶盖止口",
        "welcome": "你好！我是塑胶外壳建模助手。直接描述你的外壳需求，例如：“做一个 120×80×45mm 的壁挂外壳，壁厚 2.5mm，R6 圆角，四角 M3 螺丝柱，侧面加散热格栅，端面开 USB-C 口”。\n"
                   "支持「先出外观方案 → 确认后再出结构模型」，改好后可下载 STL / STEP / 2D 工程图。",
        "placeholder": "说说需求或要怎么改，例如：高度改成 80mm，加 4 个 M3 螺丝柱",
        "chips": ["加一个顶盖", "四角加 M3 螺丝柱", "侧面加散热格栅", "端面开 USB-C 口", "壁厚改成 2.5mm", "出外观方案"],
        "note": "默认示例：120×80×45mm 圆角塑胶外壳，壁厚 2mm，四角 M3 螺丝柱，端面 USB 开口，侧面散热格栅",
        "code": DEFAULT_ENCLOSURE_CODE,
        "supports_concept": True,
        "concept_hint": "先出外观方案（多视图 + PCB 尺寸图），确认后生成结构模型",
    },
    "sheet_metal": {
        "name": "钣金外壳",
        "icon": "layers",
        "color": "#fbbf24",
        "desc": "冷轧钢/不锈钢/铝板折弯件：盒体、支架、机箱、电控箱、盖板，自动生成展开图 DXF 与折弯参数",
        "welcome": "你好！我是钣金外壳建模助手。可以设计钣金盒体、机箱、盖板、折弯支架等，例如：“做一个 300×200×120mm 的钣金电控箱，板厚 1.5mm，底板开四个 Ø6 安装孔，两侧开散热百叶”。\n"
                   "钣金件会自动生成展开图（DXF/SVG）和折弯参数，方便直接下料折弯。",
        "placeholder": "描述钣金件需求，例如：板厚改成 2mm，底板开 4 个 Ø6 孔",
        "chips": ["板厚改成 2mm", "底板加 4 个 Ø6 孔", "高度改成 100mm", "侧面加散热槽", "做一个 L 形折弯件", "出外观方案"],
        "note": "默认示例：200×150×80mm 钣金盒体，板厚 2mm，内折弯半径 R2，底板 2×Ø5 孔（含展开图）",
        "code": DEFAULT_SHEET_CODE,
        "supports_concept": True,
        "concept_hint": "先出外观方案确认整体尺寸与开孔，再生成可展开的钣金结构",
    },
    "mechanical": {
        "name": "机械零件",
        "icon": "gear",
        "color": "#34d399",
        "desc": "机加工/标准件：法兰、轴、轴套、齿轮、皮带轮、联轴器、轴承座、散热片、螺母、L 形支架；内置 GB 标准孔表",
        "welcome": "你好！我是机械零件建模助手。可以设计法兰、阶梯轴、齿轮、皮带轮、联轴器、轴承座、散热片、轴套等机加工/标准零件，例如：“做一个模数 2、24 齿、齿宽 16 的直齿轮，中心孔 Ø12 带轮毂”。\n"
                   "当前默认示例是带颈法兰盘，直接在下方输入修改要求即可，改好后可下载 STL / STEP / 2D 工程图。",
        "placeholder": "例如：螺栓孔改成 6 个，中心孔改成 Ø30，加一个键槽",
        "chips": ["螺栓孔改成 8 个", "中心孔改成 Ø30", "颈部加高 8mm", "外径改成 120mm", "改成阶梯轴", "重置"],
        "note": "默认示例：Ø100×28mm 带颈法兰盘，法兰厚 12mm，中心通孔 Ø32，Ø78 分布圆上 6×Ø9（M8）通孔，颈部与法兰面 R4 过渡",
        "code": DEFAULT_MECH_CODE,
        "supports_concept": False,
    },
    "bracket": {
        "name": "支架 / 结构件",
        "icon": "wrench",
        "color": "#a78bfa",
        "desc": "L 形 / U 形安装支架、壁挂板、电机座、加强角码、可调支架",
        "welcome": "你好！我是支架建模助手。可以设计 L 形/U 形支架、安装板、加强角码、电机/传感器安装座等，例如：“做一个 100×70mm 的 U 形电机支架，板厚 4mm，两侧开 Ø5.5 电机安装孔”。\n"
                   "当前默认示例是带三角加强筋的 L 形安装支架，直接在下方输入修改要求即可。",
        "placeholder": "例如：板厚改成 4mm，立板再加两个孔",
        "chips": ["板厚改成 4mm", "立板再加两个孔", "加三角形加强筋", "做成 U 形支架", "高度改成 80mm", "重置"],
        "note": "默认示例：80×60×60mm L 形安装支架，板厚 6mm，中间三角加强筋，底板 2×Ø6.6 通孔 + 2 个长圆调节孔，立板 2×Ø6.6 通孔",
        "code": DEFAULT_BRACKET_CODE,
        "supports_concept": False,
    },
    "general": {
        "name": "通用零件",
        "icon": "cube",
        "color": "#f472b6",
        "desc": "手机支架、治具、工装夹具、旋钮手柄、收纳件、摆件等任何其他零件",
        "welcome": "你好！我是通用 3D 建模助手。外壳、机械件、支架以外的产品都可以在这里做：手机支架、治具、工装夹具、旋钮手柄、收纳件、摆件等，例如：“做一个长 90mm、宽 60mm、高 20mm 的收纳托盘，隔成 3 格”。\n"
                   "当前默认示例是桌面手机支架，直接描述你想改的地方即可。",
        "placeholder": "描述你想做的零件，例如：做成 3 格收纳托盘",
        "chips": ["靠背加高 15mm", "后仰角度改成 25°", "宽度改成 100mm", "底座加一个圆孔", "做成壁挂式", "重置"],
        "note": "默认示例：80×76×73mm 桌面手机支架，6mm 底座 + 前挡边 + 后仰 18° 靠背，底部两个充电线过线缺口",
        "code": DEFAULT_GENERAL_CODE,
        "supports_concept": False,
    },
}
CATEGORY_ORDER = ["plastic_enclosure", "sheet_metal", "mechanical", "bracket", "general"]
DEFAULT_CATEGORY = "plastic_enclosure"


def get_category(key):
    return CATEGORIES.get(key) or CATEGORIES[DEFAULT_CATEGORY]


def category_list():
    out = []
    for k in CATEGORY_ORDER:
        c = CATEGORIES[k]
        out.append({
            "key": k, "name": c["name"], "icon": c["icon"], "color": c["color"], "desc": c["desc"],
            "welcome": c["welcome"], "placeholder": c["placeholder"], "chips": c["chips"],
            "note": c["note"], "supports_concept": c["supports_concept"],
            "concept_hint": c.get("concept_hint", ""),
        })
    return out
