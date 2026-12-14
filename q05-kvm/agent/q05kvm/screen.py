"""
MS2131 HDMI 采集卡画面抓取（UVC，macOS 下表现为摄像头）。

依赖 opencv-python。macOS 首次运行会弹「允许访问摄像头」——必须允许，
否则拿不到画面（对象是运行 python 的终端/IDE 进程，不是 Python 本身）。
"""

from __future__ import annotations

import threading
import time

import cv2
import numpy as np


class ScreenError(RuntimeError):
    pass


class Screen:
    """持续打开的 UVC 采集源。"""

    def __init__(
        self,
        index: int = 0,
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
        fourcc: str = "MJPG",
    ) -> None:
        self.index = index
        self.width = width
        self.height = height
        self.fps = fps
        self.fourcc = fourcc
        self.cap: cv2.VideoCapture | None = None
        # 后台持续抓帧，只保留最新一帧。
        # 为什么必须这样：cap.read() 从队列里取最旧的一帧，
        # 如果只在有人要画面时才读，队列会越积越长——延迟能到几百毫秒。
        self._lock = threading.Lock()
        self._latest = None
        self._pump: threading.Thread | None = None
        self._running = False
        self._frames = 0
        self._seq = 0
        self._t_start = 0.0
        # 某些机器上实际输出分辨率与请求不同，用真实值覆盖
        self.real_width = width
        self.real_height = height

    def open(self) -> "Screen":
        cap = cv2.VideoCapture(self.index, cv2.CAP_AVFOUNDATION)
        if not cap.isOpened():
            raise ScreenError(
                f"打不开摄像头 #{self.index}。\n"
                "  1) 系统设置 → 隐私与安全性 → 摄像头，给终端/IDE 打勾\n"
                "  2) 确认 KVM 的 HDMI 已接到被控机且被控机有输出\n"
                "  3) 换 index 试试（0/1/2）"
            )
        # 顺序有讲究：先选 FOURCC，再设分辨率，最后设帧率。
        # 不指定 FOURCC 时 AVFoundation 可能挑 YUY2（1080p 只有 5~10fps），
        # 或者 MJPEG 但挑了 20fps 档 —— 那就会"一卡一卡"。
        if self.fourcc:
            # 传 None/"" 表示"别动，用 AVFoundation 已经设好的格式"
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*self.fourcc))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.real_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or self.width
        self.real_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or self.height
        self.fps_actual = float(cap.get(cv2.CAP_PROP_FPS) or 0)

        # OpenCV 打开时可能把格式重置回 MJPEG，这里记下最终真正生效的像素格式。
        # yuvs = 未压缩，420v = MJPEG 解码后。
        self.pixel_format = "?"
        try:
            from . import video as _video
            act = _video.active_format()
            if act:
                self.pixel_format = act.get("format", "?")
                self.active_w = act.get("width")
                self.active_h = act.get("height")
                self.active_fps = act.get("fps_now")
        except Exception:
            pass
        try:
            self.fourcc_actual = int(cap.get(cv2.CAP_PROP_FOURCC))
        except Exception:
            self.fourcc_actual = 0
        self.cap = cap
        # 预热：前几帧常是黑的
        for _ in range(5):
            cap.read()

        self._running = True
        self._t_start = time.monotonic()
        self._pump = threading.Thread(target=self._loop, daemon=True, name="uvc-pump")
        self._pump.start()

        # 等到真的有帧为止
        deadline = time.monotonic() + 5
        while self._latest is None and time.monotonic() < deadline:
            time.sleep(0.01)
        return self

    def _loop(self) -> None:
        while self._running:
            try:
                ok, f = self.cap.read()
            except Exception:
                break
            if ok:
                with self._lock:
                    self._latest = f
                    self._frames += 1
                    self._seq += 1
            else:
                time.sleep(0.005)

    def seq(self) -> int:
        """最新帧的序号。流循环靠它判断"有没有新帧"，不用再自己算节拍。"""
        return self._seq

    @property
    def fps_live(self) -> float:
        """后台线程实际抓到的帧率。"""
        span = time.monotonic() - self._t_start
        return round(self._frames / span, 1) if span > 0 else 0.0

    def close(self) -> None:
        self._running = False
        if self._pump is not None:
            self._pump.join(timeout=2)
            self._pump = None
        if self.cap is not None:
            self.cap.release()
            self.cap = None

    def __enter__(self) -> "Screen":
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()

    def grab(self, flush: int = 1) -> np.ndarray:
        """立刻返回后台线程最近抓到的一帧。

        不再阻塞等新帧——所以这个调用本身几乎零延迟。
        flush 参数保留只是为了兼容旧调用，现在没有意义。
        """
        if self.cap is None:
            raise ScreenError("Screen 未打开")
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            with self._lock:
                f = self._latest
            if f is not None:
                return f
            time.sleep(0.005)
        raise ScreenError("读不到画面。检查被控机是否黑屏/休眠，或 HDMI 是否松动。")

    def grab_png(self, scale: float = 1.0, quality_path: str | None = None) -> bytes:
        """抓一帧并编码成 PNG 字节（可直接塞给多模态模型）。"""
        frame = self.grab()
        if scale != 1.0:
            frame = cv2.resize(
                frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA
            )
        ok, buf = cv2.imencode(".png", frame)
        if not ok:
            raise ScreenError("PNG 编码失败")
        data = buf.tobytes()
        if quality_path:
            with open(quality_path, "wb") as fh:
                fh.write(data)
        return data

    def save(self, path: str, scale: float = 1.0) -> str:
        self.grab_png(scale=scale, quality_path=path)
        return path


def probe(indices: range = range(4)) -> list[tuple[int, int, int]]:
    """扫一遍可用摄像头，返回 [(index, width, height), ...]。"""
    found = []
    for i in indices:
        cap = cv2.VideoCapture(i, cv2.CAP_AVFOUNDATION)
        if cap.isOpened():
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            ok = cap.read()[0]
            if ok:
                found.append((i, w, h))
        cap.release()
        time.sleep(0.1)
    return found
