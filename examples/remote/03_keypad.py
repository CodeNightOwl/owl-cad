from build123d import *
from cadlib import *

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

result = part
