#!/usr/bin/env python3
"""视觉原语的测试。用合成帧，不需要硬件。

重点钉死两件事：坐标换算（y 轴翻转最容易错）、等待语义（不能卡死）。
"""

from __future__ import annotations

import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import vision  # noqa: E402

W, H = 1280, 720
results: list[bool] = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


def canvas(*items) -> np.ndarray:
    """items: (text, x, y, scale)"""
    img = np.full((H, W, 3), 255, np.uint8)
    for text, x, y, s in items:
        cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, s, (0, 0, 0), 2, cv2.LINE_AA)
    return img


class FakeScreen:
    def __init__(self, frames):
        self.frames = list(frames)
        self.i = 0
        self.real_width, self.real_height = W, H

    def grab(self):
        if not self.frames:
            return canvas()
        f = self.frames[min(self.i, len(self.frames) - 1)]
        self.i += 1
        return f


def main() -> int:
    print("坐标换算（y 轴反转）")
    img = canvas(("Save", 400, 300, 1.2))
    box = vision.locate(img, "Save")
    check("能找到文字", box is not None, str(box))
    if box:
        cx, cy = box.center
        check("x 位置合理", 380 <= cx <= 520, f"cx={cx}")
        check("y 位置合理", 270 <= cy <= 330, f"cy={cy}")
        check("点击点落在框内", box.contains(cx, cy))

    img2 = canvas(("Save", 400, 600, 1.2))
    b2 = vision.locate(img2, "Save")
    check("靠下的文字 y 更大", b2 is not None and box is not None and b2.center[1] > box.center[1],
          f"{box.center if box else None} vs {b2.center if b2 else None}")

    print("\nROI 偏移")
    full = canvas(("Target", 700, 500, 1.2))
    region = (600, 420, 400, 160)
    b = vision.locate(full, "Target", region=region)
    check("ROI 内能定位", b is not None, str(b))
    b_abs = vision.locate(full, "Target")
    if b and b_abs:
        check("ROI 坐标映射回绝对坐标",
              abs(b.center[0] - b_abs.center[0]) <= 6 and abs(b.center[1] - b_abs.center[1]) <= 6,
              f"{b.center} vs {b_abs.center}")

    print("\n找不到的情况")
    check("没有该文字返回 None", vision.locate(canvas(("abc", 10, 50, 1.0)), "zzz") is None)

    print("\n帧差")
    a = canvas(("A", 100, 100, 1.0))
    check("同图差异为 0", vision.diff_ratio(a, a) == 0.0)
    b = a.copy()
    cv2.rectangle(b, (800, 500), (900, 560), (0, 0, 0), -1)
    r = vision.diff_ratio(a, b)
    check("有变化时 > 0", r > 0.0, f"{r:.5f}")
    check("变化比例很小", r < 0.05, f"{r:.5f}")
    cb = vision.changed_box(a, b)
    check("变化框覆盖改动处", cb is not None and cb.x0 <= 805 and cb.x1 >= 895
          and cb.y0 <= 505 and cb.y1 >= 555, str(cb))
    check("无变化返回 None", vision.changed_box(a, a) is None)
    check("尺寸不同按全变处理", vision.diff_ratio(a, a[:100]) == 1.0)

    print("\nwait_text")
    blank = canvas()
    withs = canvas(("Ready", 500, 300, 1.2))
    ws = vision.Watcher(FakeScreen([blank, blank, withs, withs]), poll=0.02)
    t0 = time.time()
    box = ws.wait_text("Ready", timeout=5)
    check("等到文字出现", box is not None, f"{time.time()-t0:.2f}s")
    check("超时会抛异常", _raises(lambda: vision.Watcher(FakeScreen([blank]), poll=0.02)
                              .wait_text("Nope", timeout=0.5)))
    check("wait_gone 生效",
          vision.Watcher(FakeScreen([withs, withs, blank]), poll=0.02)
          .wait_gone("Ready", timeout=5))

    print("\nwait_stable")
    f1 = canvas(("x1", 100, 100, 1.0))
    f2 = canvas(("x2", 100, 100, 1.0))
    ws = vision.Watcher(FakeScreen([f1, f2, f2, f2, f2, f2]), poll=0.02)
    t0 = time.time()
    ws.wait_stable(quiet=0.1, timeout=5)
    dt = time.time() - t0
    check("画面稳定后返回", dt < 4, f"{dt:.2f}s")
    t0 = time.time()
    vision.Watcher(FakeScreen([f1]), poll=0.02).wait_stable(quiet=0.05, timeout=0.3)
    check("稳定等待不会无限卡", time.time() - t0 < 2, f"{time.time()-t0:.2f}s")

    print("\nclick_text 组合")
    class FakeKVM:
        def __init__(self):
            self.clicks = []

        def click(self, x, y, button=1):
            self.clicks.append((x, y, button))

    kvm = FakeKVM()
    ws = vision.Watcher(FakeScreen([withs]), poll=0.02)
    box = ws.click_text("Ready", kvm, timeout=3)
    check("点了一次", len(kvm.clicks) == 1, str(kvm.clicks))
    check("点的是文字中心", kvm.clicks and kvm.clicks[0][:2] == box.center,
          f"{kvm.clicks and kvm.clicks[0]} vs {box.center}")

    print("\nwatch 自定义条件")
    red = canvas()
    red[:] = (0, 0, 255)
    ws = vision.Watcher(FakeScreen([withs, red]), poll=0.02)
    got = ws.watch(lambda f: f[0, 0, 2] > 200, timeout=3)
    check("像素条件成立即返回", got[0, 0, 2] > 200)

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败")
    return 1


def _raises(fn) -> bool:
    try:
        fn()
        return False
    except TimeoutError:
        return True


if __name__ == "__main__":
    raise SystemExit(main())
