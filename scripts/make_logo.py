"""生成「微光 · 主动关怀」的极简图标。

用法::

    python scripts/make_logo.py

产出（写入仓库）：

- ``logo.svg``            矢量源文件（与脚本里的几何常量一致）
- ``logo.png``            512×512，插件市场与面板品牌位用
- ``docs/favicon.png``    128×128，GitHub Pages 站点图标

设计：一枚「安静下来时仍亮着的光点」。墨色圆角方砖上只有一个暖色圆环
（右上留一道缺口，像刚亮起来的一瞬）和一个实心光点；没有渐变、没有
光晕、没有多余装饰。配色与面板一致：底色 #0F1013，琥珀 #F2A33C。
"""

from __future__ import annotations

import math
import os

from PIL import Image, ImageDraw

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS_DIR = os.path.join(REPO_ROOT, "docs")

GRID = 256                      # 设计网格（SVG viewBox 与绘制坐标共用）
TILE_RADIUS = 56
INK = (15, 16, 19)              # #0F1013
ACCENT = (242, 163, 60)         # #F2A33C
BORDER = (255, 255, 255, 20)    # 极淡内描边，亮色背景上也能看清砖形

RING_R = 66
RING_W = 12
RING_START = 350                # 圆环起笔角度（0°=3 点方向，顺时针）
RING_END = 270                  # 收笔角度：350°→270° 顺时针 280°，缺口在右上
DOT_R = 26

ARC_LEN = 2 * math.pi * RING_R * ((RING_END - RING_START) % 360) / 360
GAP_LEN = 2 * math.pi * RING_R - ARC_LEN

SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256" role="img" aria-label="微光">
  <rect x="1" y="1" width="254" height="254" rx="{TILE_RADIUS - 1}" fill="#0F1013" stroke="#FFFFFF" stroke-opacity="0.08" stroke-width="2"/>
  <circle cx="128" cy="128" r="{RING_R}" fill="none" stroke="#F2A33C" stroke-width="{RING_W}"
          stroke-linecap="round" stroke-dasharray="{ARC_LEN:.2f} {GAP_LEN:.2f}"
          transform="rotate({RING_START} 128 128)"/>
  <circle cx="128" cy="128" r="{DOT_R}" fill="#F2A33C"/>
</svg>
"""


def render(size: int) -> Image.Image:
    """在 size×size 的透明画布上绘制图标（4 倍超采样后缩小）。"""
    ss = 4
    s = size * ss
    k = s / GRID

    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 圆角方砖 + 极淡内描边
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=TILE_RADIUS * k, fill=INK + (255,))
    inset = 1 * k
    d.rounded_rectangle(
        [inset, inset, s - 1 - inset, s - 1 - inset],
        radius=(TILE_RADIUS - 1) * k,
        outline=BORDER,
        width=max(1, round(2 * k)),
    )

    cx = cy = 128 * k
    r = RING_R * k
    w = RING_W * k

    # 圆环（右上留缺口）：Pillow 的 arc 从 start 顺时针画到 end
    start, end = RING_START, RING_END
    if end < start:
        end += 360
    box = [cx - r, cy - r, cx + r, cy + r]
    d.arc(box, start=start, end=end, fill=ACCENT + (255,), width=round(w))
    # 圆头端点
    cap = w / 2
    for ang in (start, end):
        px = cx + r * math.cos(math.radians(ang))
        py = cy + r * math.sin(math.radians(ang))
        d.ellipse([px - cap, py - cap, px + cap, py + cap], fill=ACCENT + (255,))

    # 中心光点
    dr = DOT_R * k
    d.ellipse([cx - dr, cy - dr, cx + dr, cy + dr], fill=ACCENT + (255,))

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
