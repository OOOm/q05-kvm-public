"""
本地 Web 控制台：浏览器 <-> Python <-> USB KVM。

为什么不用原版 WebClient：那套依赖固件提供 WebUSB（BOS 描述符 + Platform Capability），
我们现在的固件只有厂商自定义接口类，没有 BOS。所以改成 Python 做 USB 后端。

    python -m q05kvm.web --port 8000
    open http://localhost:8000

没有 HDMI 输入时会把「无信号」画成占位图，不会 500。
"""

from __future__ import annotations

import argparse
import os
import base64
import io
import json
import secrets
import sys
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from . import keymap, placeholder, protocol as P, signal as signal_mod

HERE = Path(__file__).with_name("web_console.html")

# 只接受回环地址：v1 不支持远程访问（见 #1 / Q05-1-D2）。
LOOPBACK_NAMES = ("127.0.0.1", "localhost", "::1")

# 单帧上限：正常输入消息只有几十字节，64KiB 已经是宽容值。
WS_MAX_PAYLOAD = 64 * 1024


def _authority(name: str, port: int) -> str:
    """Host/Origin 里的 authority 部分；IPv6 要带方括号。"""
    return f"[{name}]:{port}" if ":" in name else f"{name}:{port}"


def check_bind_host(host: str) -> str | None:
    """返回错误信息，None 表示可以绑定。

    --host 0.0.0.0 曾经只是"暴露到局域网"，但输入接口等于键盘鼠标，
    所以 v1 直接不允许：要远程访问，先有持久令牌和 TLS（不在本批次）。
    """
    if host in LOOPBACK_NAMES:
        return None
    return (f"--host {host} 不是回环地址：v1 只允许本机访问（见 #1）。"
            "远程模式需要持久令牌，尚未实现。")

# 浏览器 event.key 里的特殊键 -> 我们 keymap 里的名字
SPECIAL = {
    "Enter": "enter", "Escape": "esc", "Tab": "tab", "Backspace": "backspace",
    "Delete": "delete", " ": "space",
    "ArrowUp": "up", "ArrowDown": "down", "ArrowLeft": "left", "ArrowRight": "right",
    "Home": "home", "End": "end", "PageUp": "pageup", "PageDown": "pagedown",
    "Insert": "insert", "CapsLock": "capslock",
    **{f"F{i}": f"f{i}" for i in range(1, 13)},
}

MOD_BITS = {
    "ctrl": P.MOD_LCTRL, "shift": P.MOD_LSHIFT,
    "alt": P.MOD_LALT, "meta": P.MOD_LGUI,
}

# 物理按键位置（KeyboardEvent.code）-> HID Usage ID。
#
# 为什么不按 event.key（字符）转发：
#   中文输入法开着的时候，Shift+/ 给出的 event.key 是全角的 "？"（U+FF1F），
#   而不是 "?"；日文/德文布局同理。KVM 的职责是转发**物理按键**，
#   让被控端的输入法和布局决定最终打出什么字符。
CODE_TO_HID = {
    **{f"Key{c}": 0x04 + i for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")},
    **{f"Digit{d}": 0x1E + i for i, d in enumerate("123456789")},
    "Digit0": 0x27,
    "Enter": 0x28, "NumpadEnter": 0x58, "Escape": 0x29, "Backspace": 0x2A,
    "Tab": 0x2B, "Space": 0x2C, "CapsLock": 0x39,
    "Minus": 0x2D, "Equal": 0x2E,
    "BracketLeft": 0x2F, "BracketRight": 0x30, "Backslash": 0x31,
    "Semicolon": 0x33, "Quote": 0x34, "Backquote": 0x35,
    "Comma": 0x36, "Period": 0x37, "Slash": 0x38, "IntlHash": 0x32,
    "IntlBackslash": 0x64, "IntlRo": 0x87, "IntlYen": 0x89,
    **{f"F{i}": 0x3A + i - 1 for i in range(1, 13)},
    "PrintScreen": 0x46, "ScrollLock": 0x47, "Pause": 0x48,
    "Insert": 0x49, "Home": 0x4A, "PageUp": 0x4B,
    "Delete": 0x4C, "End": 0x4D, "PageDown": 0x4E,
    "ArrowRight": 0x4F, "ArrowLeft": 0x50, "ArrowDown": 0x51, "ArrowUp": 0x52,
    "NumLock": 0x53,
    "NumpadDivide": 0x54, "NumpadMultiply": 0x55,
    "NumpadSubtract": 0x56, "NumpadAdd": 0x57,
    **{f"Numpad{d}": 0x59 + i for i, d in enumerate("123456789")},
    "Numpad0": 0x62, "NumpadDecimal": 0x63,
    "ContextMenu": 0x65,
}

# 浏览器里按修饰键会单独触发一次 keydown(key="Control"/"Shift"/"Alt"/"Meta")。
# 这些不能当普通键发——修饰状态已经由其它按键的 ctrlKey/shiftKey 标志带上了。
MODIFIER_KEYS = {"Control", "Shift", "Alt", "Meta", "OS", "AltGraph"}


def resolve_key(name: str) -> tuple[int, int]:
    """返回 (usage_id, 额外的修饰位)。shift 由字符本身决定。"""
    if name in SPECIAL:
        return keymap.NAMED[SPECIAL[name]], 0
    if len(name) == 1:
        code, need_shift = keymap.char_to_hid(name)
        return code, (P.MOD_LSHIFT if need_shift else 0)
    low = name.lower()
    if low in keymap.NAMED:
        return keymap.NAMED[low], 0
    raise ValueError(f"不认识的键: {name!r}")


def placeholder_frame(w: int, h: int, text: str = "NO SIGNAL") -> np.ndarray:
    """没有 HDMI 输入时显示的占位图。让人一眼看出是没信号，不是程序坏了。"""
    img = np.full((h, w, 3), 24, np.uint8)
    cv2.putText(img, text, (int(w * 0.28), int(h * 0.46)),
                cv2.FONT_HERSHEY_SIMPLEX, 1.6, (70, 70, 70), 3, cv2.LINE_AA)
    cv2.putText(img, "check HDMI", (int(w * 0.36), int(h * 0.56)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (55, 55, 55), 2, cv2.LINE_AA)
    return img


class Console:
    """把 KVM 和画面包装成 Web 能用的东西。设备/画面可以是假的，方便测试。"""

    def __init__(self, kvm: Any, screen: Any | None, size=(1920, 1080)):
        self.kvm = kvm
        self.screen = screen
        self.w, self.h = size
        self.lock = threading.Lock()
        self.events = 0
        self.last_error: str | None = None
        self._sent: list[float] = []      # 最近发出去的帧的时间戳，用来算实时 fps
        self._sent_lock = threading.Lock()  # 视频线程写、/status 线程读，必须加锁
        self.no_signal: bool = False      # 当前是否处于"无信号"状态
        self._bars_streak: int = 0        # 连续检测到彩条的帧数
        self.bars_replace: bool = True    # 是否用占位图替换彩条
        self.write_ms: float = 0.0        # 最近写 socket 的平均耗时（含反压等待）
        self.target_fps: float = 50.0     # 发送节拍目标（不等于采集帧率）
        self._mods = 0            # 当前已生效的修饰键位
        self._down_at = 0.0       # 上一次按下的时刻
        self.min_hold = 0.03      # 最少按住多久，否则被控端可能轮询不到
        self._btn_down_at = 0.0   # 鼠标按下的时刻
        self.min_btn_hold = 0.035 # 鼠标也要保证按住时长
        # ---- 原始 YUY2 广播 ----
        # 多个标签页会各开一条 /raw。若每个连接各自 cvtColor 一次，5 条就是
        # 5 倍转换开销，GIL 争用会把采集线程饿死（实测 60fps → 20fps）。
        # 改成只编码一次：后台线程产出最新帧，所有连接共享同一份字节。
        self._raw_lock = threading.Lock()
        self._raw_clients = 0
        self._raw_feeder: threading.Thread | None = None
        self._raw_seq = -1
        self._raw_payload: bytes | None = None
        # ---- 防锁屏：定时给被控端发空格 ----
        self.keepalive = False
        self.keepalive_sent = 0     # 已发送次数，前端用它证明"真的在发"
        self._keepalive_stop = threading.Event()
        self._keepalive_thread: threading.Thread | None = None

    # ---------------------------------------------------------------- 画面
    _cap_lock = None

    def frame(self) -> np.ndarray:
        if self._cap_lock is None:
            self._cap_lock = threading.Lock()
        if self.screen is None:
            return placeholder_frame(self.w, self.h, "NO CAMERA")
        try:
            with self._cap_lock:
                f = self.screen.grab()
            if f is None or f.size == 0:
                raise ValueError("空帧")
            # 被控端关机时采集芯片会放 SMPTE 彩条，识别出来换成安静的占位图。
            #
            # 为什么要求连续 3 帧才切换：单帧误判会把正常画面盖掉，
            # 这个代价比"彩条多显示 100ms"大得多。恢复则是立刻的。
            if self.bars_replace and signal_mod.is_colorbars(f):
                self._bars_streak += 1
                if self._bars_streak >= 3:
                    self.no_signal = True
                    return placeholder.make(f.shape[1], f.shape[0])
                return f                      # 还没确认，先照常显示
            self._bars_streak = 0
            self.no_signal = False
            return f
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
            return placeholder_frame(self.w, self.h)

    def encode(self, quality: int = 60, max_width: int = 1280,
               sharpen: bool = False, fmt: str = "jpg") -> bytes:
        """把当前帧编码成可发送的图片。

        fmt="png" 是**无损**的：配合 YUY2 采集，像素能一路原样送到浏览器。
        1080p PNG 约 1~2 MB/帧，只在 10fps 的 YUY2 模式下划算。
        """
        img = self.frame()
        if sharpen:
            # 锐化半径要小。sigma=1.0 时边缘会出现明显的白色光晕，
            # 反而比不锐化更糊；0.6 才能在"更利"和"不产生光晕"之间平衡。
            sigma, amount = (0.6, 1.25) if sharpen == 1 else (0.85, 1.55)
            blur = cv2.GaussianBlur(img, (0, 0), sigma)
            img = cv2.addWeighted(img, amount, blur, 1.0 - amount, 0)
        h, w = img.shape[:2]
        if max_width and w > max_width:
            nw = max_width
            nh = int(round(h * nw / w))
            img = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)

        if fmt == "png":
            # 压缩级别 1：编码快（~25ms），体积约为级别的 1.5 倍，本地无所谓
            ok, buf = cv2.imencode(".png", img, [cv2.IMWRITE_PNG_COMPRESSION, 1])
        else:
            # 用 PIL 而不是 cv2 编码 JPEG，因为要控制色度抽样：
            # 源是 YUY2（4:2:2），而 cv2 的 imencode 固定 4:2:0，
            # 会在最后一步把色度的垂直分辨率再砍一半。
            # subsampling=1 → 4:2:2，和源完全一致，等于这一步零损失。
            # 实测耗时与 cv2 相同（约 7ms），体积反而小 40%。
            try:
                from PIL import Image
                bio = io.BytesIO()
                Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).save(
                    bio, "JPEG", quality=int(quality), subsampling=1)
                data = bio.getvalue()
                ok, buf = True, data
            except Exception:
                ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if ok:
            now = time.monotonic()
            with self._sent_lock:
                self._sent.append(now)
                if len(self._sent) > 60:
                    del self._sent[:-60]
        if not ok:
            return b""
        return buf if isinstance(buf, (bytes, bytearray)) else buf.tobytes()

    def jpeg(self, quality: int = 60, max_width: int = 1280, sharpen: bool = False) -> bytes:
        return self.encode(quality=quality, max_width=max_width, sharpen=sharpen, fmt="jpg")
        """预览用的 JPEG。

        刻意**缩小到 1280 宽**：1080p 编一次要十几毫秒、235KB 一帧，
        而浏览器显示区域本来也没那么大。预览降一档，延迟立刻下来。
        OCR 走的是 Screen 原图，不受这里影响。
        """
    def seq(self) -> int:
        """最新帧序号。拿不到就退化成毫秒时间戳，保证流不会卡住。"""
        if self.screen is None:
            return 0
        fn = getattr(self.screen, "seq", None)
        if callable(fn):
            try:
                return int(fn())
            except Exception:
                pass
        return time.monotonic_ns() // 1_000_000

    def fps(self) -> float:
        """最近这一秒左右实际发出的帧率。

        必须先在锁里拷一份快照再算——边遍历边被追加/裁剪会抛
        "list changed size during iteration"，那样 /status 直接 500，
        前端只能一直显示 -- fps。
        """
        now = time.monotonic()
        with self._sent_lock:
            snapshot = list(self._sent)
        recent = [t for t in snapshot if now - t <= 1.5]
        if len(recent) < 2:
            return 0.0
        span = recent[-1] - recent[0]
        return round((len(recent) - 1) / span, 1) if span > 0 else 0.0

    # -------------------------------------------------------- 原始帧广播
    def raw_attach(self) -> None:
        """一条 /raw 连接接入；第一条会拉起编码线程。"""
        with self._raw_lock:
            self._raw_clients += 1
            if self._raw_feeder is None or not self._raw_feeder.is_alive():
                self._raw_feeder = threading.Thread(
                    target=self._raw_feed_loop, daemon=True, name="raw-feed")
                self._raw_feeder.start()

    def raw_detach(self) -> None:
        with self._raw_lock:
            self._raw_clients = max(0, self._raw_clients - 1)

    def _raw_feed_loop(self) -> None:
        """持续把最新帧转成 YUY2 放槽里。没有连接时空转（0.1s 一次）。"""
        while True:
            if self._raw_clients <= 0:
                time.sleep(0.1)
                continue
            try:
                seq = self.seq()
                if seq == self._raw_seq:
                    time.sleep(0.002)
                    continue
                img = self.frame()
                if img is None or img.size == 0:
                    time.sleep(0.005)
                    continue
                payload = cv2.cvtColor(img, cv2.COLOR_BGR2YUV_YUY2).tobytes()
            except Exception:
                time.sleep(0.01)
                continue
            with self._raw_lock:
                self._raw_payload = payload
                self._raw_seq = seq

    def raw_latest(self) -> tuple[int, bytes | None]:
        """最近一份编码好的 (seq, payload)。"""
        with self._raw_lock:
            return self._raw_seq, self._raw_payload

    # ------------------------------------------------------------ 防锁屏
    # 被控端空闲一段时间会自动锁屏。每秒敲一个空格能让系统认为"有人在操作"，
    # 从而不进入锁屏。注意：如果当前焦点在输入框，空格会真的打进去。
    def start_keepalive(self) -> None:
        if self._keepalive_thread is not None and self._keepalive_thread.is_alive():
            self.keepalive = True
            return
        self.keepalive = True
        self._keepalive_stop.clear()
        self._keepalive_thread = threading.Thread(
            target=self._keepalive_loop, daemon=True, name="keepalive")
        self._keepalive_thread.start()

    def stop_keepalive(self) -> None:
        self.keepalive = False
        self._keepalive_stop.set()

    def _keepalive_loop(self) -> None:
        while not self._keepalive_stop.is_set():
            try:
                with self.lock:
                    # 用 ScrollLock 而不是空格：它同样算"有键盘输入"能重置空闲
                    # 计时器，但不会往当前输入框里插字符。按住 30ms，被控端轮询
                    # 1ms，太短会抓不到这一下。
                    self.kvm.tap(keymap.NAMED["scrolllock"], hold=0.03)
                    self.events += 1
                    self.keepalive_sent += 1
                if self.last_error:
                    self.last_error = None
            except Exception as e:
                self.last_error = f"{type(e).__name__}: {e}"
            self._keepalive_stop.wait(1.0)

    # ---------------------------------------------------------------- 输入
    def handle_input(self, msg: dict) -> dict:
        kind = msg.get("kind")
        with self.lock:
            try:
                if kind == "key":
                    self._key(msg)
                elif kind == "click":
                    self.kvm.click(int(msg["x"]), int(msg["y"]),
                                   button=int(msg.get("button", 1)))
                elif kind == "move":
                    self.kvm.move(int(msg["x"]), int(msg["y"]),
                                  buttons=int(msg.get("buttons", 0)))
                elif kind == "down":
                    self.kvm.button_down(int(msg["x"]), int(msg["y"]),
                                         int(msg.get("button", 1)))
                    self._btn_down_at = time.monotonic()
                elif kind == "up":
                    # down/up 是两次独立的 HTTP 请求，多线程服务端不保证顺序。
                    # 间隔太短时 up 可能先被处理，等于什么都没发生。
                    gap = time.monotonic() - self._btn_down_at
                    if gap < self.min_btn_hold:
                        time.sleep(self.min_btn_hold - gap)
                    self.kvm.button_up(int(msg["x"]), int(msg["y"]))
                elif kind == "scroll":
                    self.kvm.scroll(int(msg["amount"]))
                elif kind == "hscroll":
                    self.kvm.hscroll(int(msg["amount"]))
                elif kind == "keepalive":
                    on = bool(msg.get("on"))
                    if on:
                        self.start_keepalive()
                    else:
                        self.stop_keepalive()
                    return {"ok": True, "keepalive": on}
                elif kind == "release":
                    # 松开所有修饰键和主键：网页失焦时 keyup 收不到，
                    # 被控端会以为某个键一直按着并自动重复。
                    self.kvm.set_modifiers(0)
                elif kind == "combo":
                    kw = {}
                    if "hold" in msg:
                        kw["hold"] = max(0.004, float(msg["hold"]))
                    if "settle" in msg:
                        kw["settle"] = max(0.003, float(msg["settle"]))
                    self.kvm.combo(str(msg["combo"]), **kw)
                elif kind == "reset":
                    self.kvm.reset_mcu()
                    self.kvm = type(self.kvm)(screen_size=(self.w, self.h))
                    try:
                        self.kvm.open()
                        self.kvm.usb_switch("target")
                    except Exception as e:
                        return {"ok": False, "error": f"复位后重连失败: {e}"}
                elif kind == "usbswitch":
                    self.kvm.usb_switch(str(msg.get("mode", "target")))
                elif kind == "usbstatus":
                    return {"ok": True, "status": self.kvm.usb_status()}
                elif kind == "rgb":
                    self.kvm.set_rgb(int(msg["r"]), int(msg["g"]), int(msg["b"]))
                else:
                    return {"ok": False, "error": f"未知类型 {kind}"}
                self.events += 1
                if self.last_error:
                    self.last_error = None   # 自愈成功后不要一直挂着旧错误
                return {"ok": True}
            except Exception as e:
                self.last_error = f"{type(e).__name__}: {e}"
                return {"ok": False, "error": self.last_error}

    def _key(self, msg: dict) -> None:
        name = str(msg.get("key", ""))
        mods = 0
        for k, bit in MOD_BITS.items():
            if msg.get(k):
                mods |= bit

        if name in MODIFIER_KEYS:
            # 修饰键单独按下/抬起时必须真的发一个"只有修饰位"的报告。
            # 原来这里直接 return，导致 Windows 根本不知道 Ctrl 被按住——
            # 表现就是 Ctrl+点击 无法多选文件（鼠标事件里没有键盘修饰位）。
            # 真实键盘也是这么发的：先一个只带修饰位的报告，再跟主键。
            self.kvm.set_modifiers(mods)
            self._mods = mods
            return

        physical = CODE_TO_HID.get(str(msg.get("code") or ""))
        if physical is not None:
            # 有物理键位就以它为准：shift 完全由浏览器的 shiftKey 标志决定，
            # 不再根据字符反推（否则全角/半角、不同布局都会打架）
            code, extra = physical, 0
        else:
            # 兜底：只能拿到字符时，按字符反推（只支持半角 ASCII）
            code, extra = resolve_key(name)
        mods |= extra
        if msg.get("down", True):
            # 修饰键必须先单独注册，再带主键——合并发送会被忽略
            if mods != self._mods:
                self.kvm.set_modifiers(mods)
                time.sleep(0.02)
                self._mods = mods
            self.kvm.key_down(code, mods)
            self._down_at = time.monotonic()
        else:
            # 两次 HTTP 请求可能只隔 2ms，被控端 1ms 轮询 + 缓冲很容易错过
            gap = time.monotonic() - self._down_at
            if gap < self.min_hold:
                time.sleep(self.min_hold - gap)
            # 只松开主键，仍按着的 Ctrl/Shift 要保留，否则 Ctrl+点击 会失效
            self.kvm.key_up(self._mods)
            self._mods = 0


def _open_screen(w: int, h: int, args):
    """按后端打开采集源。

    auto 会优先试 AVFoundation 原生实现——只有它能拿到未压缩的 YUY2，
    OpenCV 那条路打开时会把格式重置成 MJPEG。
    """
    from .screen import Screen
    if args.backend in ("auto", "avf"):
        try:
            from .avf import AVFCapture, AVFError

            fourcc = "yuvs" if args.fourcc.upper() == "YUY2" else "420v"
            cap = AVFCapture(w, h, args.fps, fourcc).open()
            fps_note = (f"{cap.fps_requested:.0f}→{cap.fps_effective:.0f}fps")
            if getattr(cap, "fps_clamped", False):
                fps_note += f"（{getattr(cap, 'fps_mode', 'clamped')}）"
            print(f"[采集] AVFoundation 后端  {cap.real_width}x{cap.real_height}  "
                  f"{fps_note}  像素格式={cap.pixel_format}", flush=True)
            return cap
        except Exception as e:
            if args.backend == "avf":
                raise
            print(f"[采集] AVFoundation 后端不可用（{type(e).__name__}: {e}），回退 OpenCV",
                  flush=True)

    # 回退 OpenCV（会丢掉未压缩，只能 MJPEG）
    forced = None
    if not args.no_force_format:
        try:
            from . import video
            prefer = ("yuvs",) if args.fourcc.upper() == "YUY2" else ("420v", "420f")
            forced = video.force_format(w, h, args.fps, prefer=prefer)
            if forced and forced.get("ok"):
                got = forced.get("fps_set") or forced.get("max_supported") or 0
                fps_note = (f"{forced.get('fps_requested', 0):.0f}→{got:.0f}fps")
                if forced.get("fps_mode") not in (None, "exact"):
                    fps_note += f"（{forced['fps_mode']}）"
                print(f"[格式] 已切到 {forced.get('width')}x{forced.get('height')}"
                      f"@{got:.0f} [{forced.get('format')}]  {fps_note}", flush=True)
        except Exception as e:
            print(f"[格式] 跳过: {e}", flush=True)

    return Screen(index=args.camera,
                  fps=int(args.fps),
                  fourcc=None if (forced and forced.get("ok")) else args.fourcc).open()


def make_server(console: Console, port: int, host: str = "127.0.0.1",
                token: str | None = None,
                ws_idle_timeout: float = 300.0,
                ws_max_payload: int = WS_MAX_PAYLOAD) -> ThreadingHTTPServer:
    """起 HTTP 服务。

    token 是本进程的控制令牌：页面从 GET / 拿到 HttpOnly cookie，
    之后所有输入、画面、状态接口都必须带上它。测试可以注入固定值。
    """
    token = token or secrets.token_urlsafe(32)
    ws_slot = threading.Lock()
    fallback = b"<h1>web_console.html missing</h1>"

    def read_html() -> bytes:
        """每次请求都重新读。

        之前是在启动时读一次存起来，结果改前端必须重启服务——刷新浏览器没用，
        排查了半天才发现发的是旧页面。6KB 的文件，每次读毫无压力。
        """
        try:
            return HERE.read_bytes()
        except OSError:
            return fallback


    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):   # 别把每个请求都刷屏
            pass

        # ------------------------------------------------------ 安全边界
        # 见 #1 / Q05-1-D2：挡住"用户浏览器里另一个页面"打 127.0.0.1。
        # 这不是 OS 级边界：本机同用户进程仍能读终端里的令牌。
        def _port(self) -> int:
            return self.server.server_address[1]

        def _host_reason(self) -> str | None:
            # get_all 才能看到重复的 Host 头；get() 只会返回第一个。
            hosts = self.headers.get_all("Host") or []
            if len(hosts) != 1:
                return "bad_host"
            allowed = {_authority(h, self._port()) for h in LOOPBACK_NAMES}
            return None if hosts[0].strip() in allowed else "bad_host"

        def _origin_reason(self) -> str | None:
            origin = self.headers.get("Origin")
            if origin is None:
                return "no_origin"
            if origin == "null":                 # 沙箱 iframe / 重定向
                return "null_origin"
            allowed = {"http://" + _authority(h, self._port()) for h in LOOPBACK_NAMES}
            return None if origin in allowed else "bad_origin"

        def _cookie_state(self) -> str:
            raw = self.headers.get("Cookie") or ""
            try:
                jar = SimpleCookie(raw)
            except CookieError:
                return "no_cookie"
            morsel = jar.get("q05_token")
            if morsel is None:
                return "no_cookie"
            return "ok" if secrets.compare_digest(morsel.value, token) else "stale_cookie"

        def _deny(self, code: int, reason: str, close: bool = False,
                  extra: dict | None = None) -> None:
            """只回原因码：不回显 Cookie / Origin / Host / token。"""
            print(f"[安全] 拒绝 {code}: {reason}", file=sys.stderr, flush=True)
            self._send(code, "application/json",
                       json.dumps({"ok": False, "error": reason}).encode(),
                       close=close, extra=extra)

        def _drain_body(self) -> None:
            """把已声明的请求体读掉再关闭连接。

            不读就 close，客户端可能收到 RST 而不是我们刚写出去的响应，
            表现成"服务端没回话"——排障时非常误导。
            超大 body 例外：那正是要拒绝的东西，直接关。
            """
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except (TypeError, ValueError):
                return
            if 0 < n <= WS_MAX_PAYLOAD:
                try:
                    self.rfile.read(n)
                except OSError:
                    pass

        def _guard(self, need_origin: bool) -> tuple[int, str] | None:
            """返回 None 表示放行，否则是 (状态码, 原因码)。

            顺序：Host -> Origin -> Cookie。
            need_origin=True 用在 POST 和 WebSocket 上——浏览器在这两种请求里
            一定会带 Origin；而 <img>/<video> 的同源 GET 根本不带，
            对它们强制要求 Origin 会把正常页面挡在外面（那一层靠 SameSite=Strict）。
            """
            reason = self._host_reason()
            if reason:
                return 400, reason
            reason = self._origin_reason()
            if reason == "no_origin" and not need_origin:
                reason = None
            if reason:
                return 403, reason
            state = self._cookie_state()
            if state != "ok":
                return 401, state
            return None

        def _serve_index(self) -> None:
            """唯一免令牌的入口：无条件发一张新 cookie，服务重启后旧页面靠它恢复。

            Host 仍然要校验：否则 DNS rebinding 可以让 evil.com 指到 127.0.0.1，
            拿到一张绑定在 evil.com 上的 cookie。
            """
            reason = self._host_reason()
            if reason:
                self._deny(400, reason)
                return
            body = read_html()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            # 威胁模型边界：这张 Cookie 只校验 Host，不校验来源进程/用户。
            # 因此同一台机器上的其他本地账号也能拿到 Cookie 并控制 KVM。
            # OS 级隔离（钥匙串/系统授权/0600 令牌文件）不在当前范围，
            # 需要时另开 issue。
            self.send_header("Set-Cookie",
                             f"q05_token={token}; HttpOnly; SameSite=Strict; Path=/")
            self.end_headers()
            self.wfile.write(body)

        def _send(self, code: int, ctype: str, body: bytes, cache: bool = False,
                  close: bool = False, extra: dict | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            if close:
                # 请求体可能没读：直接关连接，避免下一个请求从半截 body 开始解析。
                self.send_header("Connection", "close")
                self.close_connection = True
            if not cache:
                # 不发这个头的话，浏览器会把旧页面缓存起来，
                # 改了前端刷新也看不到——已经在这上面栽过一次。
                self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
                self.send_header("Pragma", "no-cache")
                self.send_header("Expires", "0")
            self.end_headers()
            self.wfile.write(body)

        def _quality(self) -> tuple[int, int, bool, str]:
            """从查询串取预览宽度和 JPEG 质量：?w=1920&q=80"""
            qs = parse_qs(urlparse(self.path).query)
            try:
                w = int(qs.get("w", ["0"])[0])
            except ValueError:
                w = 0
            try:
                q = int(qs.get("q", ["60"])[0])
            except ValueError:
                q = 60
            sv = qs.get("sharp", ["0"])[0].lower()
            sharp = 0 if sv in ("0", "false", "off", "") else (1 if sv in ("1", "true", "on") else 2)
            fmt = "png" if qs.get("fmt", ["jpg"])[0].lower() == "png" else "jpg"
            return max(0, w), max(30, min(100, q)), sharp, fmt

        def do_GET(self):
            path = urlparse(self.path).path

            # 引导页：唯一免令牌入口。
            if path in ("/", "/index.html"):
                self._serve_index()
                return

            # 两条 WebSocket 通道。浏览器发起 WS 一定会带 Origin，所以这里必须校验；
            # /ws 只允许一个连接（第二个直接 429），避免令牌泄露后无限占资源。
            if path in ("/ws", "/raw"):
                denied = self._guard(need_origin=True)
                if denied:
                    self._deny(*denied)
                    return
                if path == "/ws":
                    if not ws_slot.acquire(blocking=False):
                        self._deny(429, "too_many_ws")
                        return
                    try:
                        self._websocket()
                    finally:
                        ws_slot.release()
                else:
                    self._rawstream()
                return

            # 画面 / 状态：同源 GET 不带 Origin（<img> 就是如此），靠 cookie 判定。
            denied = self._guard(need_origin=False)
            if denied:
                self._deny(*denied)
                return

            if path == "/frame.jpg":
                w, q, sh, fm = self._quality()
                data = console.encode(quality=q, max_width=w, sharpen=sh, fmt=fm)
                ctype = "image/png" if fm == "png" else "image/jpeg"
                self._send(200, ctype, data)
            elif path == "/stream.mjpg":
                self._stream()
            elif path == "/status":
                try:
                    cur_fps = console.fps()
                except Exception:
                    cur_fps = -1.0
                body = json.dumps({
                    "events": console.events,
                    "last_error": console.last_error,
                    "size": [console.w, console.h],
                    "fps": cur_fps,
                    "no_signal": console.no_signal,
                    "write_ms": round(console.write_ms, 1),
                    "raw_clients": console._raw_clients,
                    "keepalive": console.keepalive,
                    "keepalive_sent": console.keepalive_sent,
                    "capture": {
                        "width": getattr(console.screen, "real_width", None),
                        "height": getattr(console.screen, "real_height", None),
                        "fps": getattr(console.screen, "fps_live", None)
                              or getattr(console.screen, "fps_actual", None),
                        "fps_requested": getattr(console.screen, "fps_requested", None),
                        "fps_effective": getattr(console.screen, "fps_effective", None),
                        "fps_configured": getattr(console.screen, "fps_configured", None),
                        "fps_actual": getattr(console.screen, "fps_live", None)
                                      or getattr(console.screen, "fps_actual", None),
                        "fps_clamped": getattr(console.screen, "fps_clamped", None),
                        "watchdog": getattr(console.screen, "watchdog_state", None),
                        "frames": getattr(console.screen, "_frames", None),
                        "pixel_format": getattr(console.screen, "pixel_format", None),
                        "fourcc": getattr(console.screen, "fourcc_actual", None),
                        "heals": getattr(console.screen, "heals", None),
                    },
                }).encode()
                self._send(200, "application/json", body)
            else:
                self._send(404, "text/plain", b"not found")

        def _ws_accept(self):
            """完成 WebSocket 握手，返回 True 表示成功。"""
            import base64
            import hashlib

            upgrade = (self.headers.get("Upgrade") or "").lower()
            connection = (self.headers.get("Connection") or "").lower()
            if upgrade != "websocket" or "upgrade" not in connection:
                self._deny(400, "bad_upgrade")
                return False
            key = self.headers.get("Sec-WebSocket-Key")
            if not key:
                self._deny(400, "no_ws_key")
                return False
            accept = base64.b64encode(
                hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11")
                             .encode()).digest()).decode()
            self.send_response(101, "Switching Protocols")
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", accept)
            self.end_headers()
            try:
                self.wfile.flush()
            except Exception:
                return False
            return True

        def _rawstream(self):
            """原始 YUY2 帧流：不做任何编码，像素原样发给浏览器。

            每帧 4,147,200 字节（1920x1080x2），60fps 就是 249 MB/s。
            浏览器收到后直接当纹理上传，由 GPU 的着色器做 YUV→RGB。
            这条路径里不存在任何压缩环节。
            """
            import struct

            if not self._ws_accept():
                return
            sock = self.connection
            # 发送超时：客户端不读（标签被后台节流/已关闭但连接没断）时，
            # sendall 会永久阻塞并把线程钉死，连接数越堆越多。超时就断开。
            try:
                sock.settimeout(3.0)
            except Exception:
                pass
            console.raw_attach()
            last = -1
            try:
                while True:
                    seq, payload = console.raw_latest()
                    if payload is None or seq == last:
                        time.sleep(0.001)
                        continue
                    last = seq
                    n = len(payload)
                    if n > 65535:
                        hdr = bytes([0x82, 127]) + struct.pack(">Q", n)
                    elif n > 125:
                        hdr = bytes([0x82, 126]) + struct.pack(">H", n)
                    else:
                        hdr = bytes([0x82, n])
                    sock.sendall(hdr + payload)
            except (ConnectionResetError, BrokenPipeError, OSError):
                pass
            except Exception:
                pass
            finally:
                console.raw_detach()

        def _websocket(self):
            """输入专用长连接。

            为什么不用 HTTP POST：每个鼠标事件一个请求，100Hz 就是每秒 100 个，
            而且按下/松开可能被多线程打乱顺序（双指右键失效就是这个原因）。
            """
            import base64
            import hashlib
            import struct

            if not self._ws_accept():
                return

            sock = self.connection
            # 空闲超时：不设这个，一个不发数据的客户端就能占住一个线程到进程结束。
            try:
                sock.settimeout(ws_idle_timeout)
            except OSError:
                pass

            def read_exact(n):
                buf = b""
                while len(buf) < n:
                    try:
                        chunk = sock.recv(n - len(buf))
                    except OSError:
                        return None
                    if not chunk:
                        return None
                    buf += chunk
                return buf

            try:
                while True:
                    hdr = read_exact(2)
                    if hdr is None:
                        break
                    opcode = hdr[0] & 0x0F
                    masked = hdr[1] & 0x80
                    ln = hdr[1] & 0x7F
                    if ln == 126:
                        ext = read_exact(2)
                        if ext is None:
                            break
                        ln = struct.unpack(">H", ext)[0]
                    elif ln == 127:
                        ext = read_exact(8)
                        if ext is None:
                            break
                        ln = struct.unpack(">Q", ext)[0]
                    if ln > ws_max_payload:
                        # 1009 = message too big；超限直接关，不分配内存。
                        sock.sendall(bytes([0x88, 0x02]) + struct.pack(">H", 1009))
                        break
                    mask = read_exact(4) if masked else b"\x00" * 4
                    if mask is None:
                        break
                    payload = read_exact(ln) if ln else b""
                    if payload is None:
                        break
                    if masked:
                        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))

                    if opcode == 0x8:
                        break
                    if opcode == 0x9:
                        sock.sendall(bytes([0x8A, len(payload)]) + payload)
                        continue
                    if opcode not in (0x1, 0x0):
                        continue
                    try:
                        msg = json.loads(payload or b"{}")
                    except json.JSONDecodeError:
                        continue
                    res = console.handle_input(msg)
                    if not res.get("ok"):
                        out = json.dumps({"type": "error",
                                          "msg": res.get("error", "")}).encode()
                        sock.sendall(bytes([0x81, len(out)]) + out)
            except (ConnectionResetError, BrokenPipeError, OSError):
                pass

        def _stream(self):
            self.send_response(200)
            self.send_header("Content-Type",
                             "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            w, q, sh, fm = self._quality()
            is_png = fm == "png"
            # PNG 无损在真实桌面内容上约 55ms/帧（压缩级别 1），约 18fps。
            # 只适合看静态内容，不适合日常操作。
            fps_target = 18.0 if is_png else max(10.0, console.target_fps)
            target = 1.0 / fps_target
            last_seq = -1
            last_send = 0.0
            try:
                while True:
                    t0 = time.monotonic()
                    # 有新帧才发。原来是死睡到 1/50 秒，但后台线程每帧要拷
                    # 6.2MB，sleep 经常睡过头，累积起来只能跑到 44fps。
                    # 改成跟着采集的节奏走，采集多快就发多快。
                    seq = console.seq()
                    if seq == last_seq:
                        # 采集没给新帧就不发。之前这里是"兜到 20ms 就重发一帧"，
                        # 结果和采集的节拍撞车，抖一下就把旧帧又发了一次，
                        # 显示成 53fps——比真实帧率还高，纯属虚报。
                        # 只在长时间没新帧（采集卡住）时才补发，避免画面冻死。
                        if (t0 - last_send) < 0.5:
                            time.sleep(0.002)
                            continue
                    last_seq = seq
                    last_send = t0
                    jpg = console.encode(quality=q, max_width=w, sharpen=sh, fmt=fm)
                    if not jpg:
                        break
                    ct = b"image/png" if is_png else b"image/jpeg"
                    tw = time.monotonic()
                    self.wfile.write(b"--frame\r\nContent-Type: " + ct + b"\r\n")
                    self.wfile.write(f"Content-Length: {len(jpg)}\r\n\r\n".encode())
                    self.wfile.write(jpg)
                    self.wfile.write(b"\r\n")
                    # 这一步的耗时反映"客户端消化能力"：如果 Chrome 来不及解码，
                    # TCP 缓冲区会满，write 就会阻塞，帧率自然掉下来。
                    wms = (time.monotonic() - tw) * 1000
                    console.write_ms = console.write_ms * 0.8 + wms * 0.2
                    # PNG 编码慢，仍然要按时间压一压；JPEG 走采集节奏
                    if is_png:
                        left = target - (time.monotonic() - t0)
                        if left > 0:
                            time.sleep(left)
            except (BrokenPipeError, ConnectionResetError):
                return

        def do_POST(self):
            path = urlparse(self.path).path
            if path != "/input":
                self._deny(404, "not_found")
                return
            denied = self._guard(need_origin=True)
            if denied:
                self._deny(*denied)
                return
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype != "application/json":
                self._drain_body()
                self._deny(415, "bad_content_type", close=True)
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                self._deny(400, "bad_length", close=True)
                return
            if n < 0:
                # 负数长度会让 rfile.read(n) 读成"读到 EOF"
                self._deny(400, "bad_length", close=True)
                return
            if n > WS_MAX_PAYLOAD:
                # 不读 body 就必须关连接，否则残留字节会被当成下一个请求
                self._deny(413, "too_large", close=True)
                return
            raw = self.rfile.read(n) if n else b"{}"
            try:
                msg = json.loads(raw or b"{}")
            except json.JSONDecodeError:
                self._send(400, "application/json", b'{"ok":false,"error":"bad json"}')
                return
            result = console.handle_input(msg)
            self._send(200 if result.get("ok") else 400,
                       "application/json",
                       json.dumps(result).encode())

        # 其它方法一律显式 405：http.server 默认会给 501，那等于把"没实现"
        # 暴露成"方法不存在"，排障时看不出是设计如此。
        def _method_not_allowed(self) -> None:
            self._drain_body()
            self._deny(405, "bad_method", close=True,
                       extra={"Allow": "GET, POST"})

        do_PUT = _method_not_allowed
        do_DELETE = _method_not_allowed
        do_PATCH = _method_not_allowed
        do_OPTIONS = _method_not_allowed
        do_TRACE = _method_not_allowed
        do_HEAD = _method_not_allowed

    class QuietServer(ThreadingHTTPServer):
        """浏览器关闭视频流时会产生 ConnectionReset，这不是错误，不该刷屏。"""

        daemon_threads = True

        def handle_error(self, request, client_address):
            import sys
            exc = sys.exc_info()[1]
            if isinstance(exc, (ConnectionResetError, BrokenPipeError)):
                return
            super().handle_error(request, client_address)

    return QuietServer((host, port), Handler)


def main(argv=None) -> int:
    from .device import KVM
    from .screen import Screen

    ap = argparse.ArgumentParser(prog="q05kvm.web")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--fps", type=float, default=float(os.environ.get("Q05_FPS", "50")),
                    help="目标帧率（MJPEG 路径 1080p 最高 50，YUY2 只有 10）")
    ap.add_argument("--no-bars", action="store_true",
                    help="不把无信号的彩条替换成占位图")
    ap.add_argument("--no-force-format", action="store_true",
                    help="不主动指定 AVFoundation 格式，让系统自己协商")
    ap.add_argument("--backend", default=os.environ.get("Q05_BACKEND", "auto"),
                    choices=["auto", "opencv", "avf"],
                    help="auto=优先用 AVFoundation 原生采集（能拿到未压缩 YUY2）")
    ap.add_argument("--fourcc", default=os.environ.get("Q05_FOURCC", "MJPG"),
                    help="MJPG（30fps，有压缩）或 YUY2（10fps，无压缩更清晰）")
    ap.add_argument("--no-camera", action="store_true",
                    help="不打开摄像头（先看输入能不能用）")
    args = ap.parse_args(argv)

    bad_host = check_bind_host(args.host)
    if bad_host:
        print(bad_host, file=sys.stderr, flush=True)
        return 2

    # 关掉 App Nap / 空闲休眠：macOS 会把"后台"进程的摄像头采集悄悄降频
    # （实测跑十几分钟从 60fps 掉到 30fps）。NSActivityUserInitiated 是
    # 官方"我现在在干正事，别给我降频"的声明。
    try:
        from Foundation import NSProcessInfo
        NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
            0x00FFFFFF | (1 << 20), "q05 KVM capture")
    except Exception:
        pass


    w, h = (int(v) for v in args.size.lower().split("x"))
    kvm = KVM(screen_size=(w, h))
    kvm.open()

    # 启动时把 USB-A 口切到"接被控端"。
    # 刷机/断电后这个复用器会被复位，键盘鼠标的链路就断了——
    # 表现是"画面正常但按键没反应"，排查时极易误判成固件刷坏了。
    try:
        # 先断开再接上，强制 Windows 重新枚举 HID 设备。
        # 刷固件改了描述符之后，Windows 不会主动重读，必须让它看到一次"拔插"。
        kvm.usb_switch("float")
        time.sleep(0.5)
        kvm.usb_switch("target")
        st = kvm.usb_status()
        print(f"[USB口] 已切到被控端: {st}", flush=True)
    except Exception as e:
        print(f"[USB口] 切换失败: {e}", flush=True)

    screen = None
    if not args.no_camera:
        screen = _open_screen(w, h, args)

    console = Console(kvm, screen, size=(w, h))
    console.target_fps = args.fps
    console.bars_replace = not args.no_bars
    # 令牌只存在于进程内存里，通过 GET / 的 HttpOnly cookie 下发。
    # 绝不打印：./kvm 会把 stdout 重定向进 logs/webconsole.log。
    token = secrets.token_urlsafe(32)
    srv = make_server(console, args.port, args.host, token=token)
    print(f"控制台已启动: http://{args.host}:{args.port}")
    print("输入区按 Esc 释放键盘焦点；Ctrl+C 退出")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n退出")
    finally:
        srv.server_close()
        kvm.close()
        if screen:
            screen.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
