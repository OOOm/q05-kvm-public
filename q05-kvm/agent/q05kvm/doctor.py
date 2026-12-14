"""
一键体检：硬件到货那天，先跑这个。

    python -m q05kvm.doctor
    python -m q05kvm.doctor --terminal-click 960,540

它按链路顺序逐段验证，**每段独立**——所以哪怕 KVM 还没插，
你也能知道注册表、摄像头权限、OCR 引擎这些是不是已经就绪。

设计原则：任何一项失败都给出"下一步该干什么"，而不是只丢一个异常。
"""

from __future__ import annotations

import sys
import time

OK, FAIL, SKIP = "ok", "fail", "skip"
_ICON = {OK: "✅", FAIL: "❌", SKIP: "⏭ "}


class Report:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str]] = []   # name, status, detail
        self.hints: list[str] = []

    def add(self, name: str, status: str, detail: str = "", hint: str = "") -> None:
        self.rows.append((name, status, detail))
        if hint and status in (FAIL, SKIP):
            self.hints.append(hint)

    @staticmethod
    def _w(text: str) -> int:
        """终端显示宽度：CJK 算 2 列，否则对不齐。"""
        import unicodedata

        return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)

    def render(self) -> int:
        width = max((self._w(n) for n, _, _ in self.rows), default=10) + 2
        for name, status, detail in self.rows:
            pad = " " * (width - self._w(name))
            print(f"{_ICON[status]} {name}{pad}{detail}")
        failed = sum(1 for _, s, _ in self.rows if s == FAIL)
        print()
        if self.hints:
            print("下一步：")
            for i, h in enumerate(self.hints, 1):
                print(f"  {i}. {h}")
            print()
        if failed:
            print(f"{failed} 项未通过")
        else:
            print("全部通过 —— 可以开始用了")
        return 1 if failed else 0


def _deps(r: Report) -> dict:
    mods = {}
    for name, label in [("usb.core", "pyusb"), ("cv2", "opencv"),
                        ("numpy", "numpy"), ("Vision", "pyobjc-Vision"),
                        ("AVFoundation", "pyobjc-AVFoundation"),
                        ("CoreMedia", "pyobjc-CoreMedia"),
                        ("PIL", "Pillow"), ("qrcode", "qrcode")]:
        try:
            __import__(name)
            mods[name] = True
        except Exception as e:  # noqa: BLE001
            mods[name] = False
            r.add(f"依赖 {label}", FAIL, f"{type(e).__name__}",
                  "cwd 到 agent 目录后跑：./.venv/bin/pip install -r requirements.lock.txt")
    if all(mods.values()):
        r.add("依赖", OK,
              "pyusb / opencv / numpy / Vision / AVFoundation / CoreMedia / Pillow / qrcode")
    return mods


def _usb(r: Report) -> object | None:
    try:
        import usb.core
        from .device import _BACKEND
    except Exception:
        r.add("USB 总线", SKIP, "pyusb 不可用")
        return None

    kvm_dev = None
    isp = False
    try:
        for d in usb.core.find(find_all=True, backend=_BACKEND):
            if (d.idVendor, d.idProduct) == (0x413D, 0x2107):
                kvm_dev = d
            elif d.idVendor in (0x4348, 0x1A86) and d.idProduct == 0x55E0:
                isp = True
    except Exception as e:  # noqa: BLE001
        r.add("USB 枚举", FAIL, str(e)[:60], "检查 libusb-package 是否装好")
        return None

    if isp:
        r.add("ISP 模式", FAIL, "设备处于刷机模式（4348:55e0）",
              "拔掉 USB 重新插（不要按 BOOT），或先完成刷机：./tools/wchisp flash firmware/KVM-Card-Mini-WebUSB.hex")
    if kvm_dev is None:
        r.add("KVM 设备", FAIL, "没找到 413d:2107",
              "KVM 的『主控』口要插到 Mac；确认刷的是 WebUSB 固件；浏览器 WebClient 开着会占用设备")
        return None

    r.add("KVM 设备", OK, "413d:2107 已识别")
    return kvm_dev


def _device(r: Report, dev: object | None) -> None:
    if dev is None:
        r.add("设备通信", SKIP, "设备不可用")
        return
    try:
        from .device import KVM

        with KVM() as kvm:
            st = kvm.status()
            if st is None:
                r.add("设备通信", FAIL, "发了状态查询但没回包",
                      "按住 BOOT 重新插一次看看；或换根数据线")
            elif st.get("flags", 0) == 0:
                # 1.x HID 版固件只有基础回包（命令码 + 灯状态），没有扩展状态位。
                # 回包本身就是"芯片活着"的证据，不能因为它没报状态位就判失败。
                r.add("设备通信", OK, "有回包（此版固件不提供扩展状态位）")
            else:
                r.add("设备通信", OK,
                      f"MCU 就绪, USB2={'已连接' if st.get('usb2_ok') else '未连接'}, "
                      f"CapsLock={'on' if st['caps_lock'] else 'off'}")
                if not st.get("usb2_ok"):
                    r.add("被控端连接", FAIL, "『被控』Type-C 没接或被控机没开",
                          "把 KVM 的『被控』Type-C 接到 Windows，并确认 Windows 开着")
    except Exception as e:  # noqa: BLE001
        r.add("设备通信", FAIL, f"{type(e).__name__}: {e}"[:70],
              "别的程序可能占着设备（关掉浏览器 WebClient 标签页）")


def _camera(r: Report) -> object | None:
    try:
        from .screen import Screen
    except Exception:
        r.add("摄像头", SKIP, "opencv 不可用")
        return None
    screen = None
    try:
        screen = Screen(index=0).open()
        frame = screen.grab()
        h, w = frame.shape[:2]
        blank = float(frame.std()) < 1.0
        if blank:
            r.add("摄像头", FAIL, f"拿到 {w}x{h} 但画面全黑",
                  "Windows 没输出？HDMI 没插好？或者被控端休眠了")
        else:
            r.add("摄像头", OK, f"{w}x{h}, 有画面")
        return screen
    except Exception as e:  # noqa: BLE001
        r.add("摄像头", FAIL, f"{type(e).__name__}: {e}"[:70],
              "系统设置 → 隐私与安全性 → 摄像头，给终端 / iTerm / VS Code 打勾")
        return None


def _ocr(r: Report, screen: object | None) -> None:
    try:
        import cv2
        import numpy as np

        from . import ocr
    except Exception:
        r.add("OCR 引擎", SKIP, "依赖缺失")
        return

    img = np.full((160, 640, 3), 255, np.uint8)
    cv2.putText(img, "L001|deadbeef|hello world", (16, 60),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2, cv2.LINE_AA)
    cv2.putText(img, "KVMDONE7", (16, 120),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2, cv2.LINE_AA)
    try:
        text = ocr.normalize(ocr.recognize_text(img))
    except Exception as e:  # noqa: BLE001
        r.add("OCR 引擎", FAIL, f"{type(e).__name__}: {e}"[:70],
              "pyobjc 装了吗：./.venv/bin/pip install pyobjc-framework-Vision pyobjc-framework-Quartz")
        return

    has_line = "hello world" in text
    has_sentinel = "KVMDONE7" in text.replace(" ", "")
    if has_line and has_sentinel:
        r.add("OCR 引擎", OK, "合成图识别正确（含哨兵）")
    else:
        r.add("OCR 引擎", FAIL, f"识别不全：{text[:60]!r}",
              "先确认 pip 依赖完整；若只是个别符号不稳，可接受（有哈希兜底）")

    # 有画面就顺便测一下真实终端的可读性
    if screen is not None:
        try:
            frame = screen.grab()
            boxes = ocr.recognize(frame, fast=True)
            r.add("真实画面可读性", OK, f"识别到 {len(boxes)} 个文本框")
        except Exception as e:  # noqa: BLE001
            r.add("真实画面可读性", FAIL, str(e)[:60])


def _terminal(r: Report, click: tuple[int, int] | None) -> None:
    if click is None:
        r.add("终端通道", SKIP, "没传 --terminal-click，跳过",
              "Windows 上跑起 kvm_repl.py 后，用 --terminal-click x,y 再测一次")
        return
    try:
        from .device import KVM
        from .screen import Screen
        from .terminal import TerminalLink

        with KVM() as kvm, Screen(index=0) as screen:
            link = TerminalLink(kvm, screen, click_xy=click)
            t0 = time.time()
            if link.handshake(timeout=20):
                r.add("终端通道", OK, f"PING/PONG 通了（{time.time() - t0:.1f}s）")
            else:
                r.add("终端通道", FAIL, "没看到 PONG",
                      "kvm_repl.py 在跑吗？窗口在最前面吗？字体够大吗？坐标对吗？")
    except Exception as e:  # noqa: BLE001
        r.add("终端通道", FAIL, f"{type(e).__name__}: {e}"[:70])


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="q05kvm.doctor")
    ap.add_argument("--terminal-click", default=None, help="终端窗口内一个像素坐标 x,y")
    ap.add_argument("--no-camera", action="store_true", help="跳过摄像头（避免弹权限框）")
    ap.add_argument("--no-terminal", action="store_true", help="跳过终端通道")
    args = ap.parse_args(argv)

    click = None
    if args.terminal_click:
        a, b = args.terminal_click.split(",")
        click = (int(a), int(b))

    print("Q0.5 KVM 链路体检\n")
    r = Report()
    mods = _deps(r)
    dev = _usb(r)
    _device(r, dev)
    if args.no_camera:
        r.add("摄像头", SKIP, "已跳过（--no-camera）")
        screen = None
    else:
        screen = _camera(r)
        _ocr(r, screen)
    _terminal(r, None if args.no_terminal else click)
    if screen is not None:
        try:
            screen.close()
        except Exception:
            pass
    print()
    return r.render()


if __name__ == "__main__":
    raise SystemExit(main())
