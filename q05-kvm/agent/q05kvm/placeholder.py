"""
无信号时的占位画面。

为什么要这个：被控端一关机，MS2131 就自动输出 SMPTE 彩条——很丑，
而且会让人误以为画面出问题了。我们在 Mac 端识别出彩条，换成一张安静的提示图。

彩条是固件行为，改不了；能做的只是"接收端美化"。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

_CACHE: dict[tuple[int, int], np.ndarray] = {}

# macOS 自带的中文字体，PIL 能直接读
FONTS = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
]


def _font(size: int):
    from PIL import ImageFont

    for p in FONTS:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
    return ImageFont.load_default()


def make(width: int, height: int, title: str = "无信号",
         subtitle: str = "被控端已关机，或 HDMI 未连接") -> np.ndarray:
    """生成一张深色占位图（BGR）。同尺寸会缓存。"""
    key = (width, height)
    if key in _CACHE:
        return _CACHE[key]

    from PIL import Image, ImageDraw

    img = Image.new("RGB", (width, height), (18, 20, 24))
    d = ImageDraw.Draw(img)

    cx, cy = width // 2, height // 2

    # 一台显示器轮廓
    mw, mh = int(width * 0.16), int(height * 0.14)
    x0, y0 = cx - mw // 2, cy - mh - int(height * 0.06)
    x1, y1 = cx + mw // 2, y0 + mh
    d.rounded_rectangle([x0, y0, x1, y1], radius=10, outline=(58, 66, 78), width=3)
    d.line([cx, y1, cx, y1 + int(height * 0.035)], fill=(58, 66, 78), width=3)
    d.line([cx - mw // 4, y1 + int(height * 0.035),
            cx + mw // 4, y1 + int(height * 0.035)], fill=(58, 66, 78), width=3)

    f1 = _font(int(height * 0.045))
    f2 = _font(int(height * 0.026))
    d.text((cx, cy + int(height * 0.02)), title, font=f1,
           fill=(150, 160, 175), anchor="mm")
    d.text((cx, cy + int(height * 0.09)), subtitle, font=f2,
           fill=(92, 100, 114), anchor="mm")

    arr = np.array(img)[:, :, ::-1]        # RGB → BGR
    _CACHE[key] = np.ascontiguousarray(arr)
    return _CACHE[key]
