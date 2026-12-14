"""
让 KVM 的"看"从「截一张图交给模型猜」升级成可编程原语。

为什么要这一层
--------------
实测（1920x1080、20 行文字）：

    整屏 OCR        806 ms
    底部 3 行 ROI   166 ms      → 5x
    帧差判定        6.8 ms      → 118x

所以正确做法不是"每次都快照+OCR"，而是：

    用帧差（6.8ms）判断画面有没有变
      → 变了才 OCR
      → 只 OCR 变化的区域

再加上 `wait_text` / `click_text` 这类原语，agent 就不必"看截图估坐标"，
而是"等某个文字出现，然后点它"——**这是可控性的分水岭**。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

import cv2
import numpy as np

from . import ocr


@dataclass
class Box:
    """像素坐标，原点左上。"""

    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def center(self) -> tuple[int, int]:
        return ((self.x0 + self.x1) // 2, (self.y0 + self.y1) // 2)

    @property
    def w(self) -> int:
        return self.x1 - self.x0

    @property
    def h(self) -> int:
        return self.y1 - self.y0

    def contains(self, x: int, y: int) -> bool:
        return self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1


def to_pixels(tb: ocr.TextBox, w: int, h: int) -> Box:
    """Vision 的归一化坐标（原点**左下**）→ 像素坐标（原点左上）。

    这里最容易错：y 要翻转。写测试就是为了钉死它。
    """
    return Box(
        x0=int(round(tb.x0 * w)),
        y0=int(round((1.0 - tb.y1) * h)),
        x1=int(round(tb.x1 * w)),
        y1=int(round((1.0 - tb.y0) * h)),
    )


def crop(frame: np.ndarray, region: tuple[int, int, int, int] | None) -> tuple[np.ndarray, int, int]:
    if region is None:
        return frame, 0, 0
    x, y, w, h = region
    return frame[y: y + h, x: x + w], x, y


def locate(
    frame: np.ndarray,
    needle: str,
    region: tuple[int, int, int, int] | None = None,
    fast: bool = True,
) -> Box | None:
    """在一帧里找包含 needle 的文字框，返回像素坐标。找不到返回 None。"""
    sub, ox, oy = crop(frame, region)
    if sub.size == 0:
        return None
    h, w = sub.shape[:2]
    for tb in ocr.recognize(sub, fast=fast):
        if needle in tb.text:
            b = to_pixels(tb, w, h)
            return Box(b.x0 + ox, b.y0 + oy, b.x1 + ox, b.y1 + oy)
    return None


def locate_all(
    frame: np.ndarray,
    region: tuple[int, int, int, int] | None = None,
    fast: bool = True,
) -> list[tuple[str, Box]]:
    sub, ox, oy = crop(frame, region)
    if sub.size == 0:
        return []
    h, w = sub.shape[:2]
    out = []
    for tb in ocr.recognize(sub, fast=fast):
        b = to_pixels(tb, w, h)
        out.append((tb.text, Box(b.x0 + ox, b.y0 + oy, b.x1 + ox, b.y1 + oy)))
    return out


def diff_ratio(a: np.ndarray, b: np.ndarray, thresh: int = 25) -> float:
    """两帧的差异比例（0~1）。比 OCR 快两个数量级。"""
    if a.shape != b.shape:
        return 1.0
    d = cv2.absdiff(a, b).max(axis=2)
    return float((d > thresh).mean())


def changed_box(a: np.ndarray, b: np.ndarray, thresh: int = 25) -> Box | None:
    """两帧之间变化区域的包围盒。没变化返回 None。"""
    if a.shape != b.shape:
        return None
    d = cv2.absdiff(a, b).max(axis=2)
    ys, xs = np.where(d > thresh)
    if len(xs) == 0:
        return None
    return Box(int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))


class Watcher:
    """在 Screen 上做"等条件成立"，而不是"截一张图猜"。

    所有等待都是轮询 + 超时，绝不无限阻塞——agent 最怕卡死。
    """

    def __init__(self, screen: Any, poll: float = 0.1):
        self.screen = screen
        self.poll = poll
        self.last: np.ndarray | None = None

    # ---------------------------------------------------------------- 抓帧
    def grab(self) -> np.ndarray:
        self.last = self.screen.grab()
        return self.last

    # ---------------------------------------------------------------- 稳定
    def wait_stable(
        self,
        quiet: float = 0.3,
        timeout: float = 10.0,
        thresh: int = 25,
        min_delta: float = 0.001,
    ) -> np.ndarray:
        """等画面连续 quiet 秒没有明显变化，返回最后一帧。

        比"连续两帧 OCR 文本相同"快得多，也更灵敏（文字没变但光标在闪也能分辨）。
        """
        deadline = time.monotonic() + timeout
        prev = self.grab()
        still_since = time.monotonic()

        while time.monotonic() < deadline:
            time.sleep(self.poll)
            cur = self.grab()
            if diff_ratio(prev, cur, thresh) < min_delta:
                if time.monotonic() - still_since >= quiet:
                    return cur
            else:
                still_since = time.monotonic()
            prev = cur
        return prev

    # ---------------------------------------------------------------- 等文字
    def wait_text(
        self,
        needle: str,
        region: tuple[int, int, int, int] | None = None,
        timeout: float = 20.0,
        fast: bool = True,
        interval: float = 0.2,
    ) -> Box:
        """等某段文字出现，返回它的位置。超时抛 TimeoutError。"""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            frame = self.grab()
            box = locate(frame, needle, region, fast)
            if box is not None:
                return box
            time.sleep(interval)
        raise TimeoutError(f"等 {needle!r} 超时（{timeout:.0f}s）")

    def wait_gone(
        self,
        needle: str,
        region: tuple[int, int, int, int] | None = None,
        timeout: float = 20.0,
        fast: bool = True,
        interval: float = 0.2,
    ) -> bool:
        """等某段文字消失（比如"处理中…"这种提示）。"""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if locate(self.grab(), needle, region, fast) is None:
                return True
            time.sleep(interval)
        return False

    # ---------------------------------------------------------------- 组合
    def click_text(
        self,
        needle: str,
        kvm: Any,
        region: tuple[int, int, int, int] | None = None,
        timeout: float = 15.0,
        button: int = 1,
        verify: str | None = None,
        verify_timeout: float = 10.0,
    ) -> Box:
        """找到文字 → 点它中心 → 可选地验证某个结果出现。

        这是"可控"和"盲点"的区别：点完之后知道到底成没成功。
        """
        box = self.wait_text(needle, region, timeout)
        kvm.click(*box.center, button=button)
        if verify:
            self.wait_text(verify, region, verify_timeout)
        return box

    def watch(
        self,
        predicate: Callable[[np.ndarray], bool],
        timeout: float = 30.0,
        interval: float = 0.3,
    ) -> np.ndarray:
        """等任意自定义条件（比如"某个像素变绿了"）。"""
        deadline = time.monotonic() + timeout
        frame = self.grab()
        while time.monotonic() < deadline:
            frame = self.grab()
            if predicate(frame):
                return frame
            time.sleep(interval)
        raise TimeoutError(f"条件在 {timeout:.0f}s 内未成立")
