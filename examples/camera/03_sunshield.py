from build123d import *
from cadlib import *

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

result = part
