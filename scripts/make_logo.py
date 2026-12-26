"""生成「微光 · 主动关怀」的图标。

用法::

    python scripts/make_logo.py

产出（写入仓库）：

- ``logo.svg``            矢量源文件（与脚本里的几何常量一致）
- ``logo.png``            512×512，插件市场与面板品牌位用
- ``docs/favicon.png``    128×128，GitHub Pages 站点图标

设计：一枚「在安静里亮起来的光」。暖墨渐变圆角方砖上，一颗带光晕的
四芒星（微光）斜斜挂在一道琥珀色轨道环上，右上角再跟一粒小星火。
星芒用「上亮下暖」的琥珀渐变，轨道环半透明，暗部与光晕都收在砖内。
配色与面板一致：琥珀 #F2A33C，深色底 #0F1013。
"""

from __future__ import annotations

import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS_DIR = os.path.join(REPO_ROOT, "docs")

GRID = 256
TILE_RADIUS = 57

ACCENT = (242, 163, 60)          # #F2A33C
SPARK_TOP = (255, 230, 160)      # 星芒亮部
SPARK_MID = (249, 180, 80)
SPARK_DEEP = (236, 139, 26)      # 星芒暗部
SMALL_STAR = (255, 224, 150)

# 主星芒：中心 (124,122)、外半径 64、四边内凹
STAR_CX, STAR_CY, STAR_R = 124.0, 122.0, 64.0
PINCH = 0.17                     # 控制点距中心的比例：越小越尖
# 小星火
MINI_CX, MINI_CY, MINI_R = 198.0, 60.0, 21.0
# 轨道环
RING_CX, RING_CY, RING_RX, RING_RY, RING_W, RING_TILT = 128.0, 128.0, 106.0, 38.0, 5.0, 28.0


def _spark_points(cx: float, cy: float, r: float, pinch: float = PINCH, steps: int = 28) -> list[tuple[float, float]]:
    """四芒星轮廓：四段二次贝塞尔，控制点收向中心形成内凹的边。"""
    pts: list[tuple[float, float]] = []
    c = pinch * r
    for q in range(4):
        a0 = math.radians(q * 90)
        a1 = math.radians((q + 1) * 90)
        p0 = (r * math.cos(a0), r * math.sin(a0))
        p2 = (r * math.cos(a1), r * math.sin(a1))
        px, py = c * math.cos(a0 + math.pi / 4), c * math.sin(a0 + math.pi / 4)
        for i in range(steps):
            t = i / steps
            u = 1 - t
            x = u * u * p0[0] + 2 * u * t * px + t * t * p2[0]
            y = u * u * p0[1] + 2 * u * t * py + t * t * p2[1]
            pts.append((cx + x, cy + y))
    return pts


def _path_d(cx: float, cy: float, r: float) -> str:
    c = PINCH * r
    out = []
    for q in range(4):
        a0 = math.radians(q * 90)
        a1 = math.radians((q + 1) * 90)
        p0 = (cx + r * math.cos(a0), cy + r * math.sin(a0))
        p2 = (cx + r * math.cos(a1), cy + r * math.sin(a1))
        pc = (cx + c * math.cos(a0 + math.pi / 4), cy + c * math.sin(a0 + math.pi / 4))
        if q == 0:
            out.append(f"M{p0[0]:.1f} {p0[1]:.1f}")
        out.append(f"Q{pc[0]:.1f} {pc[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}")
    out.append("Z")
    return " ".join(out)


SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256" role="img" aria-label="微光">
  <defs>
    <linearGradient id="w-bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#1B140B"/>
      <stop offset=".55" stop-color="#100F12"/>
      <stop offset="1" stop-color="#090A0E"/>
    </linearGradient>
    <radialGradient id="w-halo" cx=".66" cy=".24" r=".72">
      <stop offset="0" stop-color="#F2A33C" stop-opacity=".42"/>
      <stop offset=".55" stop-color="#F2A33C" stop-opacity=".10"/>
      <stop offset="1" stop-color="#F2A33C" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="w-halo2" cx=".08" cy=".96" r=".62">
      <stop offset="0" stop-color="#F2A33C" stop-opacity=".16"/>
      <stop offset="1" stop-color="#F2A33C" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="w-spark" x1=".3" y1="0" x2=".7" y2="1">
      <stop offset="0" stop-color="#FFE8A6"/>
      <stop offset=".5" stop-color="#F9B450"/>
      <stop offset="1" stop-color="#EC8B1A"/>
    </linearGradient>
    <filter id="w-glow" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="10"/>
    </filter>
    <filter id="w-glow-s" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="5"/>
    </filter>
  </defs>
  <rect x="1" y="1" width="254" height="254" rx="{TILE_RADIUS - 1}" fill="url(#w-bg)"/>
  <rect x="1" y="1" width="254" height="254" rx="{TILE_RADIUS - 1}" fill="url(#w-halo)"/>
  <rect x="1" y="1" width="254" height="254" rx="{TILE_RADIUS - 1}" fill="url(#w-halo2)"/>
  <g transform="rotate(-{RING_TILT} 128 128)">
    <ellipse cx="{RING_CX}" cy="{RING_CY}" rx="{RING_RX}" ry="{RING_RY}" fill="none" stroke="#F2A33C" stroke-opacity=".55" stroke-width="{RING_W}"/>
    <ellipse cx="{RING_CX}" cy="{RING_CY}" rx="{RING_RX}" ry="{RING_RY}" fill="none" stroke="#FFD27A" stroke-opacity=".35" stroke-width="1.4"/>
  </g>
  <path d="{_path_d(STAR_CX, STAR_CY, STAR_R)}" fill="#FFAE3D" opacity=".7" filter="url(#w-glow)"/>
  <path d="{_path_d(STAR_CX, STAR_CY, STAR_R)}" fill="url(#w-spark)"/>
  <path d="{_path_d(MINI_CX, MINI_CY, MINI_R)}" fill="#FFC66B" opacity=".8" filter="url(#w-glow-s)"/>
  <path d="{_path_d(MINI_CX, MINI_CY, MINI_R)}" fill="{('#%02X%02X%02X' % SMALL_STAR)}"/>
  <rect x="1" y="1" width="254" height="254" rx="{TILE_RADIUS - 1}" fill="none" stroke="#FFFFFF" stroke-opacity=".11" stroke-width="2"/>
</svg>
"""


# --------------------------------------------------------------------------
# 位图渲染（与上面的 SVG 同一套几何）
# --------------------------------------------------------------------------

def _lin_gradient(size: int, angle_deg: float, stops: list[tuple[float, tuple[int, int, int]]]) -> Image.Image:
    """线性渐变，0° = 自上而下，顺时针为正。"""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    a = math.radians(angle_deg)
    dx, dy = math.sin(a), -math.cos(a)
    t = (xx - size / 2) * dx + (yy - size / 2) * dy
    t = (t - t.min()) / max(float(t.max() - t.min()), 1e-6)
    out = np.zeros((size, size, 4), np.float32)
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        f = np.clip((t - p0) / max(p1 - p0, 1e-6), 0, 1)[..., None]
        seg = ((t >= p0) & (t <= p1))[..., None]
        col = np.array(c0, np.float32) * (1 - f) + np.array(c1, np.float32) * f
        out[..., :3] = np.where(seg, col, out[..., :3])
    out[..., 3] = 255
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def _radial(size: int, fx: float, fy: float, fr: float, color: tuple[int, int, int], alpha: float) -> Image.Image:
    """径向光晕：中心 (fx, fy) 为比例坐标，fr 为半径比例。"""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    d = np.sqrt((xx - fx * size) ** 2 + (yy - fy * size) ** 2) / (fr * size)
    a = np.clip(1 - d, 0, 1) ** 2 * alpha
    out = np.zeros((size, size, 4), np.float32)
    out[..., 0], out[..., 1], out[..., 2] = color
    out[..., 3] = a * 255
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def _tint(mask: Image.Image, color: tuple[int, int, int], strength: float = 1.0) -> Image.Image:
    a = mask.point(lambda v: min(255, int(v * strength)))
    layer = Image.new("RGBA", mask.size, color + (0,))
    layer.putalpha(a)
    return layer


def _poly_mask(size: int, pts: list[tuple[float, float]]) -> Image.Image:
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    return m


def render(size: int) -> Image.Image:
    """在 size×size 的透明画布上绘制图标（4 倍超采样后缩小）。"""
    ss = 4
    s = size * ss
    k = s / GRID

    # 圆角方砖底：暖墨渐变 + 两处琥珀氛围光
    tile = _lin_gradient(s, 135, [(0.0, (27, 20, 11)), (0.55, (16, 15, 18)), (1.0, (9, 10, 14))])
    tile = Image.alpha_composite(tile, _radial(s, 0.66, 0.24, 0.72, ACCENT, 0.42))
    tile = Image.alpha_composite(tile, _radial(s, 0.08, 0.96, 0.62, ACCENT, 0.16))
    tile_mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(tile_mask).rounded_rectangle([0, 0, s - 1, s - 1], radius=TILE_RADIUS * k, fill=255)
    tile.putalpha(tile_mask)

    # 轨道环：椭圆先水平绘制，再逆时针斜 28°
    ring = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    cx = cy = 128 * k
    rx, ry = RING_RX * k, RING_RY * k
    rd.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=ACCENT + (140,), width=max(1, round(RING_W * k)))
    rd.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=(255, 210, 122, 90), width=max(1, round(1.4 * k)))
    ring = ring.rotate(RING_TILT, resample=Image.BICUBIC, center=(cx, cy))

    # 主星芒：光晕 + 渐变填充
    main_pts = [(x * k, y * k) for x, y in _spark_points(STAR_CX, STAR_CY, STAR_R)]
    main_mask = _poly_mask(s, main_pts)
    glow = main_mask.filter(ImageFilter.GaussianBlur(10 * k))
    grad = _lin_gradient(s, 115, [(0.0, SPARK_TOP), (0.5, SPARK_MID), (1.0, SPARK_DEEP)])
    main = Image.composite(grad, Image.new("RGBA", (s, s), (0, 0, 0, 0)), main_mask)

    # 小星火
    mini_pts = [(x * k, y * k) for x, y in _spark_points(MINI_CX, MINI_CY, MINI_R)]
    mini_mask = _poly_mask(s, mini_pts)
    mini_glow = mini_mask.filter(ImageFilter.GaussianBlur(5 * k))
    mini = _tint(mini_mask, SMALL_STAR)

    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    img = Image.alpha_composite(img, tile)
    img = Image.alpha_composite(img, ring)
    img = Image.alpha_composite(img, _tint(glow, (255, 174, 61), 0.7))
    img = Image.alpha_composite(img, main)
    img = Image.alpha_composite(img, _tint(mini_glow, (255, 198, 107), 0.8))
    img = Image.alpha_composite(img, mini)

    # 内描边：让砖形在亮色背景上也有边
    rim = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle(
        [k, k, s - 1 - k, s - 1 - k],
        radius=(TILE_RADIUS - 1) * k,
        outline=(255, 255, 255, 28),
        width=max(1, round(2 * k)),
    )
    img = Image.alpha_composite(img, rim)

    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    svg_path = os.path.join(REPO_ROOT, "logo.svg")
    with open(svg_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(SVG)
    print(f"logo.svg  -> {svg_path}")

    logo = render(512)
    logo_path = os.path.join(REPO_ROOT, "logo.png")
    logo.save(logo_path, "PNG")
    print(f"logo.png  -> {logo_path}")

    os.makedirs(DOCS_DIR, exist_ok=True)
    favicon = render(128)
    favicon_path = os.path.join(DOCS_DIR, "favicon.png")
    favicon.save(favicon_path, "PNG")
    print(f"favicon   -> {favicon_path}")


if __name__ == "__main__":
    main()
