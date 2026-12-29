from build123d import *
from cadlib import *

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

result = part
