"""
快速判断当前 HDMI 信号状态。改完被控端设置后跑一下就知道通没通。

    python -m q05kvm.signal
"""

from __future__ import annotations

import sys
import urllib.request

import numpy as np
import cv2


def grab(url: str = "http://127.0.0.1:8000/frame.jpg") -> np.ndarray | None:
    try:
        data = urllib.request.urlopen(url, timeout=5).read()
        return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    except Exception:
        return None


def is_colorbars(img: np.ndarray) -> bool:
    """判断是不是 MS2131 的无信号彩条。

    采集芯片在没有 HDMI 信号时，会自己输出一张 SMPTE 彩条。它有三个
    稳定特征，同时满足才算：

      1. **竖直方向完全一致** —— 彩条每一行都一样。真实画面做不到
         （任务栏、图标、文字、渐变，随便哪个都会破坏）
      2. 横向是 5~14 个**大色块**（按"边缘"计数，不是按变化的像素计数）
      3. 每个色块都是高饱和色

    注意：判错成"有信号"只是没换上占位图，不影响使用；
    判错成"无信号"却会把真实画面盖掉，所以宁可漏判。
    """
    if img is None or img.size == 0:
        return False
    h, w = img.shape[:2]
    if h < 64 or w < 64:
        return False

    # --- 1) 竖直方向一致（用中位数行做基准，抗噪）---
    rows = [h // 8, h // 4, h // 2, (3 * h) // 4, h - 1 - h // 8]
    band = np.median(img[rows].astype(np.int16), axis=0)
    for r in rows:
        if int(np.abs(img[r].astype(np.int16) - band).max()) > 14:
            return False

    # --- 2) 横向色块数：按"边缘段"计数，抗渐变过渡 ---
    row = img[h // 2].astype(np.int16)
    changed = np.abs(np.diff(row, axis=0)).sum(axis=1) > 24
    # 把连续为 True 的一段算作一条边缘
    edges = int(np.sum(changed[1:] & ~changed[:-1])) + int(changed[0])
    blocks = edges + 1
    if not (5 <= blocks <= 14):
        return False

    # --- 3) 每个色块都是高饱和色 ---
    seg = max(1, w // blocks)
    for i in range(blocks):
        a, b = i * seg, min(w, (i + 1) * seg)
        if b - a < 8:
            continue
        med = np.median(row[a:b], axis=0)
        mx, mn = float(med.max()), float(med.min())
        # 彩条里既有高饱和色，也有纯白和纯黑两档。
        # 只要求"要么很艳，要么很白/很黑"，否则就是普通画面。
        saturated = (mx - mn) >= 90
        pure = (mn >= 190) or (mx <= 60)
        if not (saturated or pure):
            return False
    return True


def classify(img: np.ndarray) -> str:
    h, w = img.shape[:2]
    row = img[h // 2]
    # 统计横向颜色跳变
    q = (row // 48).astype(np.int16)
    jumps = int((np.abs(np.diff(q, axis=0)).sum(axis=1) > 0).sum())
    col = img[: h // 4, w // 2]
    vertical_uniform = float(col.std(axis=0).max())
    std = float(img.std())

    if jumps >= 6 and vertical_uniform < 8:
        return "COLORBARS"
    if std < 4:
        if img.mean() < 40:
            return "BLACK"
        return "FLAT"
    return "LIVE"


def main(argv=None) -> int:
    img = grab()
    if img is None:
        print("取不到画面 —— 控制台没在跑？先 ./start.sh")
        return 1

    h, w = img.shape[:2]
    kind = classify(img)
    msg = {
        "COLORBARS": ("❌ 无信号", "MS2131 在放内建彩条，HDMI 上没有有效信号"),
        "BLACK": ("❌ 无信号", "全黑，可能是源没输出或被 HDCP 挡住"),
        "FLAT": ("⚠️ 单色画面", "有信号但画面是纯色（源在显示纯色？）"),
        "LIVE": ("✅ 有画面", "看起来是真实的桌面内容"),
    }.get(kind, ("?", ""))

    print(f"分辨率 {w}x{h}")
    print(f"{msg[0]} — {msg[1]}")
    if kind in ("COLORBARS", "BLACK"):
        print("\n排查顺序：")
        print("  1. Windows 上按 Win+P，选「复制」或「扩展」")
        print("  2. 设置 → 系统 → 显示，看有没有第二块屏")
        print("  3. 把输出分辨率设为 1920x1080（MS2131 输入上限是 4K30，4K60 锁不住）")
        print("  4. 换一根 HDMI 线 / 换一个口")
    return 0 if kind == "LIVE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
