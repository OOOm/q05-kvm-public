"""绕开 OpenCV 的采集实现。

为什么需要：OpenCV 的 AVFoundation 后端在 `VideoCapture(0)` 打开设备时会把
activeFormat 重置成 MJPEG（420v），我们事先设好的未压缩 YUY2 会被覆盖。
USB3 下线其实完全跑得动 1080p60 未压缩（249MB/s），所以直接用
AVCaptureSession 自己管格式。

关键点：
  * sessionPreset 必须用 AVCaptureSessionPresetInputPriority，
    否则会话会按预设重新挑格式，把我们的选择覆盖掉。
  * alwaysDiscardsLateVideoFrames = True，丢晚到的帧而不是排队——这是低延迟的关键。
  * CVPixelBuffer 在回调返回后就会失效，必须立刻 copy 出来。
"""

from __future__ import annotations

import threading
import time

import numpy as np

from . import fps as fps_policy

# 供 OpenCV 之外的使用者判断是否可用
AVAILABLE = True
try:
    import AVFoundation as AVF  # noqa: F401
    import CoreMedia
    import Quartz
    from Foundation import NSObject
    import objc
except Exception:  # pragma: no cover
    AVAILABLE = False


class AVFError(RuntimeError):
    pass


if AVAILABLE:

    class _Delegate(NSObject):
        """接收视频帧的回调对象。"""

        def init(self):
            self = objc.super(_Delegate, self).init()
            if self is None:
                return None
            self._latest = None
            self._seq = 0
            self._lock = threading.Lock()
            self.dropped = 0
            return self

        def captureOutput_didOutputSampleBuffer_fromConnection_(self, output, sbuf, conn):
            try:
                pb = CoreMedia.CMSampleBufferGetImageBuffer(sbuf)
                if pb is None:
                    return
                Quartz.CVPixelBufferLockBaseAddress(pb, 0)
                try:
                    w = int(Quartz.CVPixelBufferGetWidth(pb))
                    h = int(Quartz.CVPixelBufferGetHeight(pb))
                    bpr = int(Quartz.CVPixelBufferGetBytesPerRow(pb))
                    base = Quartz.CVPixelBufferGetBaseAddress(pb)
                    if not base or w == 0 or h == 0:
                        return
                    # BGRA，每像素 4 字节；bpr 可能大于 w*4，先按 bpr 还原再裁掉右侧填充
                    raw = np.frombuffer(base.as_buffer(bpr * h), np.uint8)
                    frame = raw.reshape(h, bpr // 4, 4)[:, :w, :3].copy()
                finally:
                    Quartz.CVPixelBufferUnlockBaseAddress(pb, 0)
                with self._lock:
                    self._latest = frame
                    self._seq += 1
            except Exception:
                self.dropped += 1


class AVFCapture:
    """用 AVFoundation 直接采集，格式完全由调用方决定。"""

    def __init__(self, width: int = 1920, height: int = 1080, fps: float = 60.0,
                 fourcc: str = "yuvs") -> None:
        if not AVAILABLE:
            raise AVFError("pyobjc 的 AVFoundation 不可用")
        self.width, self.height, self.fps, self.fourcc = width, height, fps, fourcc
        self.session = None
        self.output = None
        self.delegate = None
        self.dev = None          # 保留设备引用，看门狗要用它重设帧率
        self._wd = None          # 看门狗线程
        self.heals = 0           # 自愈次数（观测用）
        self._running = False
        self.real_width = self.real_height = 0
        self.pixel_format = "?"
        self.fps_now = 0.0
        # 帧率策略的观测字段：requested 是调用方请求，effective 是算法选中的
        # 端点，configured 是设置后从设备回读到的实际时长。
        self.fps_requested = float(fps)
        self.fps_effective = 0.0
        self.fps_configured = 0.0
        self.fps_clamped = False
        self.fps_mode = "exact"
        self.fps_actual = 0.0
        self.watchdog_state = "ok"
        self._wd_failures = 0
        self._marks: list[tuple[float, int]] = []

    # ---------- 打开 ----------
    def open(self) -> "AVFCapture":
        dev = None
        for d in AVF.AVCaptureDevice.devicesWithMediaType_(AVF.AVMediaTypeVideo):
            if "Oray" in d.localizedName() or "Q0.5" in d.localizedName():
                dev = d
                break
        if dev is None:
            raise AVFError("找不到采集设备（Oray Q0.5）")

        # 1) 选格式并锁定设备
        target = self._pick_format(dev)
        if target is None:
            raise AVFError(f"{self.width}x{self.height}@{self.fps} 没有匹配格式")

        fmt, rate, choice = target
        self.fps_effective = choice.fps
        self.fps_mode = choice.mode
        self.fps_clamped = choice.mode != "exact"
        lo, hi = float(rate.minFrameRate()), float(rate.maxFrameRate())
        kind = fps_policy.duration_kind(choice, lo, hi)
        dur = rate.minFrameDuration() if kind == "min" else rate.maxFrameDuration()
        r = dev.lockForConfiguration_(None)
        if isinstance(r, tuple) and not r[0]:
            raise AVFError(f"拿不到独占配置权: {r[1]}")
        try:
            dev.setActiveFormat_(fmt)
            self._set_durations(dev, dur)
        finally:
            try:
                dev.unlockForConfiguration()
            except Exception:
                pass

        # 2) 建会话
        #    注意：AVCaptureSessionPresetInputPriority 在这个会话上不被支持
        #    （canSetSessionPreset_ 返回 False）。而且**启动前**设好的格式会被
        #    会话启动过程覆盖回默认的 420v@20fps。
        #    实测唯一有效的顺序是：先用 High 启动，再在运行中切 activeFormat。
        inp, err = AVF.AVCaptureDeviceInput.deviceInputWithDevice_error_(dev, None)
        if inp is None:
            raise AVFError(f"建立输入失败: {err}")

        sess = AVF.AVCaptureSession.alloc().init()
        sess.beginConfiguration()
        if sess.canSetSessionPreset_(AVF.AVCaptureSessionPresetHigh):
            sess.setSessionPreset_(AVF.AVCaptureSessionPresetHigh)
        if not sess.canAddInput_(inp):
            raise AVFError("会话无法添加输入")
        sess.addInput_(inp)

        out = AVF.AVCaptureVideoDataOutput.alloc().init()
        out.setAlwaysDiscardsLateVideoFrames_(True)
        out.setVideoSettings_({
            Quartz.kCVPixelBufferPixelFormatTypeKey: Quartz.kCVPixelFormatType_32BGRA,
        })
        dlg = _Delegate.alloc().init()
        import dispatch as _dispatch
        queue = _dispatch.dispatch_queue_create(b"q05.uvc", None)
        out.setSampleBufferDelegate_queue_(dlg, queue)
        if not sess.canAddOutput_(out):
            raise AVFError("会话无法添加输出")
        sess.addOutput_(out)
        sess.commitConfiguration()

        self.session, self.output, self.delegate = sess, out, dlg

        # startRunning 会阻塞到真正开始，放后台线程
        self._running = True
        threading.Thread(target=sess.startRunning, daemon=True,
                         name="avf-start").start()

        # 等第一帧
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            with dlg._lock:
                if dlg._latest is not None:
                    break
            time.sleep(0.02)

        # 3) 会话已经在跑了，这时再切格式才会真正生效
        self._apply_format_while_running(dev, fmt, rate, choice)
        time.sleep(0.35)

        act = dev.activeFormat()
        desc = act.formatDescription()
        dims = AVF.CMVideoFormatDescriptionGetDimensions(desc)
        self.real_width, self.real_height = int(dims.width), int(dims.height)
        sub = AVF.CMFormatDescriptionGetMediaSubType(desc)
        self.pixel_format = "".join(chr((sub >> (8 * i)) & 0xFF) for i in range(4))[::-1]
        d = dev.activeVideoMinFrameDuration()
        self.fps_now = (d.timescale / d.value) if getattr(d, "value", 0) else 0.0
        self.fps_configured = self.fps_now or self.fps_effective
        self.fps_actual = self.fps_now
        if self.fps_now and abs(self.fps_now - self.fps_effective) > 0.5:
            print(f"[采集] 帧率回读 {self.fps_now:.1f} 与选择 "
                  f"{self.fps_effective:.1f} 不一致，以回读为准", flush=True)
        self.dev = dev
        self._start_watchdog()
        return self

    # ---------- 看门狗 ----------
    # macOS 会把后台进程的摄像头采集悄悄降到 30fps（实测跑十几分钟后 60→30），
    # 而 activeVideoMinFrameDuration 未必跟着变。这里定期实测出帧率，
    # 掉下来就把 60fps 的帧时长重新压回设备，不用重启整个服务。
    def _start_watchdog(self) -> None:
        if self._wd is not None and self._wd.is_alive():
            return
        self._wd = threading.Thread(target=self._watchdog_loop,
                                    daemon=True, name="avf-wd")
        self._wd.start()

    def _watchdog_loop(self) -> None:
        wait = 8.0
        while self._running:
            time.sleep(wait)
            if not self._running:
                return
            try:
                s0 = self.delegate._seq
                t0 = time.monotonic()
                time.sleep(2)
                s1 = self.delegate._seq
                t1 = time.monotonic()
                if not self._running:
                    return
                measured = (s1 - s0) / max(t1 - t0, 1e-6)
                configured = self.fps_configured or self.fps_effective or self.fps
                decision = fps_policy.watchdog_step(
                    measured, configured, self._wd_failures)
                self._wd_failures = decision.failures
                if decision.action == "heal":
                    # 掉帧但还没到退避线：重设一次格式，继续按 8s 观察。
                    self.watchdog_state = "ok"
                    self._reassert_format()
                    self.heals += 1
                    wait = 8.0
                elif decision.action == "backoff":
                    # 连续 3 次自愈仍不健康：不再重设，60s 后再看，避免
                    # "每 10 秒自愈一次"的假故障刷屏。
                    self.watchdog_state = "backoff"
                    wait = 60.0
                else:
                    self.watchdog_state = "ok"
                    wait = 8.0
            except Exception:
                pass

    def _reassert_format(self) -> None:
        """按同一套策略把帧时长重新设回设备。"""
        dev = self.dev
        if dev is None:
            return
        picked = self._pick_format(dev)
        if picked is None:
            return
        fmt, rate, choice = picked
        self._apply_format_while_running(dev, fmt, rate, choice)

    def _set_durations(self, dev, dur) -> None:
        """设置 min/max 帧时长；个别固件拒绝 max 时回落到 min。"""
        dev.setActiveVideoMinFrameDuration_(dur)
        try:
            dev.setActiveVideoMaxFrameDuration_(dur)
        except Exception as exc:
            print(f"[采集] 设置 maxFrameDuration 失败"
                  f"（{type(exc).__name__}: {exc}），回落到 minFrameDuration",
                  flush=True)

    def _apply_format_while_running(self, dev, fmt, rate, choice) -> None:
        lo, hi = float(rate.minFrameRate()), float(rate.maxFrameRate())
        kind = fps_policy.duration_kind(choice, lo, hi)
        dur = rate.minFrameDuration() if kind == "min" else rate.maxFrameDuration()
        r = dev.lockForConfiguration_(None)
        if isinstance(r, tuple) and not r[0]:
            raise AVFError(f"切格式时拿不到锁: {r[1]}")
        try:
            dev.setActiveFormat_(fmt)
            self._set_durations(dev, dur)
        finally:
            try:
                dev.unlockForConfiguration()
            except Exception:
                pass
        self.fps_effective = choice.fps
        self.fps_mode = choice.mode
        self.fps_clamped = choice.mode != "exact"
        # 以设备回读为准：个别固件会拒绝我们设的时长。
        d = dev.activeVideoMinFrameDuration()
        configured = (d.timescale / d.value) if getattr(d, "value", 0) else 0.0
        self.fps_configured = configured or choice.fps
        if configured and abs(configured - choice.fps) > 0.5:
            print(f"[采集] 帧率回读 {configured:.1f} 与选择 "
                  f"{choice.fps:.1f} 不一致，以回读为准", flush=True)

    def _pick_format(self, dev):
        best = None
        for fmt in dev.formats():
            desc = fmt.formatDescription()
            dims = AVF.CMVideoFormatDescriptionGetDimensions(desc)
            if (int(dims.width), int(dims.height)) != (self.width, self.height):
                continue
            sub = AVF.CMFormatDescriptionGetMediaSubType(desc)
            code = "".join(chr((sub >> (8 * i)) & 0xFF) for i in range(4))[::-1]
            if code != self.fourcc:
                continue
            raw = fmt.videoSupportedFrameRateRanges()
            ranges = [(float(r.minFrameRate()), float(r.maxFrameRate()))
                      for r in raw]
            choice = fps_policy.choose_frame_rate(ranges, self.fps)
            if choice is None or not (0 <= choice.index < len(raw)):
                continue
            rate = raw[choice.index]
            # 优先精确命中，其次离请求最近；等距取低端。
            score = (0 if choice.mode == "exact" else 1,
                     abs(choice.fps - self.fps), choice.fps)
            if best is None or score < best[0]:
                best = (score, fmt, rate, choice)
        return (best[1], best[2], best[3]) if best else None

    # ---------- 取帧 ----------
    def latest(self):
        with self.delegate._lock:
            return self.delegate._latest, self.delegate._seq

    def grab(self, flush: int = 1):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            frame, _seq = self.latest()
            if frame is not None:
                return frame
            time.sleep(0.005)
        raise AVFError("等不到画面")

    def seq(self) -> int:
        return self.delegate._seq

    @property
    def _frames(self) -> int:
        return self.delegate._seq

    @property
    def fps_live(self) -> float:
        now = time.monotonic()
        seq = self.delegate._seq
        self._marks.append((now, seq))
        cutoff = now - 1.5
        self._marks = [(t, s) for t, s in self._marks if t >= cutoff]
        if len(self._marks) < 2:
            return 0.0
        t0, s0 = self._marks[0]
        span = now - t0
        return round((seq - s0) / span, 1) if span > 0 else 0.0

    def close(self):
        self._running = False
        if self.session is not None:
            try:
                self.session.stopRunning()
            except Exception:
                pass
            self.session = None
