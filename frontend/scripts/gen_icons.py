# -*- coding: utf-8 -*-
"""生成 CADForge 的 PWA 图标（PNG）与 favicon.svg。

用法：在 frontend 目录下执行  python scripts/gen_icons.py
依赖 Pillow + numpy（本地 .venv 已安装）。输出到 public/icons/。
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "icons"
SS = 4  # 超采样倍数

# 与 src/components/Icon.vue 的 box 图标同一路径（viewBox 24×24）
TOP = [(21, 8), (12, 3), (3, 8), (12, 13)]
LEFT = [(3, 8), (12, 13), (12, 21), (3, 16)]
RIGHT = [(21, 8), (12, 13), (12, 21), (21, 16)]
LINES = [
    [(21, 8), (12, 3), (3, 8), (12, 13), (21, 8)],
    [(21, 8), (21, 16), (12, 21), (3, 16), (3, 8)],
    [(12, 13), (12, 21)],
]


def background(n: int) -> Image.Image:
    """135° 蓝紫渐变 + 左上角柔光"""
    ys, xs = np.mgrid[0:n, 0:n].astype(np.float32) / (n - 1)
    t = np.clip((xs + ys) / 2.0, 0, 1)[..., None]
    c0 = np.array([59, 130, 246], np.float32)
    c1 = np.array([79, 70, 229], np.float32)
    rgb = c0 * (1 - t) + c1 * t
    glow = np.exp(-(((xs - 0.12) ** 2 + (ys - 0.08) ** 2) / 0.06))[..., None]
    rgb = rgb + (255 - rgb) * glow * 0.22
    arr = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), np.full((n, n), 255, np.uint8)])
    return Image.fromarray(arr, "RGBA")


def cube_layer(size: int, frac: float) -> Image.Image:
    """立方体线框层（透明底）；frac = 立方体包围盒占画布边长的比例"""
    s = size * frac / 18.0          # 24 单位坐标 → 像素
    cx = cy = size / 2.0

    def pt(p):
        return (cx + (p[0] - 12) * s, cy + (p[1] - 12) * s)

    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.polygon([pt(p) for p in TOP], fill=(255, 255, 255, 64))
    d.polygon([pt(p) for p in LEFT], fill=(255, 255, 255, 30))
    d.polygon([pt(p) for p in RIGHT], fill=(255, 255, 255, 12))
    w = max(2, int(round(size * 0.05)))
    for line in LINES:
        pts = [pt(p) for p in line]
        d.line(pts, fill=(255, 255, 255, 255), width=w, joint="curve")
        for x, y in pts:  # 圆头端点
            d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=(255, 255, 255, 255))
    return layer


def render(size: int, frac: float, rounded: bool) -> Image.Image:
    n = size * SS
    img = background(n)
    img.alpha_composite(cube_layer(n, frac))
    if rounded:
        mask = Image.new("L", (n, n), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, n - 1, n - 1], radius=int(n * 0.225), fill=255)
        img.putalpha(mask)
    return img.resize((size, size), Image.LANCZOS)


SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#3b82f6"/>
      <stop offset="1" stop-color="#4f46e5"/>
    </linearGradient>
  </defs>
  <rect width="64" height="64" rx="14" fill="url(#g)"/>
  <g transform="translate(32 32) scale(2.13) translate(-12 -12)" fill="none" stroke="#fff" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round">
    <path d="M21 8l-9-5-9 5 9 5 9-5z" fill="#ffffff" fill-opacity=".25"/>
    <path d="M3 8l9 5v8l-9-5z" fill="#ffffff" fill-opacity=".12"/>
    <path d="M21 8l-9 5v8l9-5z" fill="#ffffff" fill-opacity=".05"/>
    <path d="M21 8l-9-5-9 5 9 5 9-5zm0 0v8l-9 5-9-5V8m9 5v8"/>
  </g>
</svg>
"""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [
        ("icon-192.png", 192, 0.60, True),            # 常规图标（圆角透明底）
        ("icon-512.png", 512, 0.60, True),
        ("icon-maskable-192.png", 192, 0.46, False),  # 可裁剪图标：满底 + 安全区
        ("icon-maskable-512.png", 512, 0.46, False),
        ("apple-touch-icon.png", 180, 0.56, False),   # iOS 自行裁圆角，不接受透明
    ]
    for name, size, frac, rounded in jobs:
        img = render(size, frac, rounded)
        img.save(OUT / name, optimize=True)
        print("wrote", OUT / name, img.size)
    (OUT / "favicon.svg").write_text(SVG, encoding="utf-8")
    print("wrote", OUT / "favicon.svg")


if __name__ == "__main__":
    main()
