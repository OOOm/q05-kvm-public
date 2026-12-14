"""直接通过 AVFoundation 指定采集格式。

为什么需要：macOS 自己协商出来的格式往往是 MJPEG（420v），而设备在 USB3 下
支持未压缩的 YUY2 1080p60。OpenCV 的 CAP_PROP_FOURCC 在 AVFoundation 后端
基本无效，只能绕过它去设 `AVCaptureDevice.activeFormat`。

踩过的两个坑，都写在这里：
  1. 方法名——`-unlockForConfiguration` 在 pyobjc 里没有下划线，
     `-setActiveFormat:` 也没有 error 版本。
  2. 帧时长——设备只接受它自己 listed 的那几个精确值，
     自己算 `CMTimeMake(1001, 60060)` 会被拒绝（差百万分之四）。
     必须直接用 `videoSupportedFrameRateRanges` 里的 minFrameDuration。
"""

from __future__ import annotations

from . import fps as fps_policy

FOURCC_NAMES = {
    "420v": "NV12（MJPEG 解码后）",
    "420f": "NV12 全范围",
    "yuvs": "YUY2（未压缩 4:2:2）",
    "2vuy": "UYVY（未压缩）",
    "BGRA": "BGRA",
}


def _subtype(desc) -> str:
    import AVFoundation as AVF

    sub = AVF.CMFormatDescriptionGetMediaSubType(desc)
    return "".join(chr((sub >> (8 * i)) & 0xFF) for i in range(4))[::-1]


def _device(name_hint: tuple[str, ...] = ("Oray", "Q0.5")):
    import AVFoundation as AVF

    for d in AVF.AVCaptureDevice.devicesWithMediaType_(AVF.AVMediaTypeVideo):
        if any(h in d.localizedName() for h in name_hint):
            return d
    return None


def _info(fmt) -> dict:
    import AVFoundation as AVF

    desc = fmt.formatDescription()
    dims = AVF.CMVideoFormatDescriptionGetDimensions(desc)
    ranges = fmt.videoSupportedFrameRateRanges()
    return {
        "width": int(dims.width),
        "height": int(dims.height),
        "min_fps": min((r.minFrameRate() for r in ranges), default=0),
        "max_fps": max((r.maxFrameRate() for r in ranges), default=0),
        "format": _subtype(desc),
    }


def describe() -> list[dict]:
    """列出设备支持的所有格式。"""
    out = []
    for d in _all_devices():
        for f in d.formats():
            row = _info(f)
            row["device"] = d.localizedName()
            out.append(row)
    return out


def _all_devices():
    import AVFoundation as AVF

    return list(AVF.AVCaptureDevice.devicesWithMediaType_(AVF.AVMediaTypeVideo))


def active_format() -> dict | None:
    """当前实际生效的格式（不需要独占权即可读取）。"""
    d = _device()
    if d is None:
        return None
    fmt = d.activeFormat()
    row = _info(fmt)
    dur = d.activeVideoMinFrameDuration()
    row["fps_now"] = (dur.timescale / dur.value) if getattr(dur, "value", 0) else 0
    return row


def force_format(width: int = 1920, height: int = 1080, fps: float = 60.0,
                 prefer: tuple[str, ...] = ("yuvs",)) -> dict:
    """把设备切到指定分辨率 + 帧率的格式。失败返回 ok=False，不抛异常。"""
    try:
        import AVFoundation as AVF
    except ImportError:
        return {"ok": False, "reason": "没装 pyobjc-framework-AVFoundation"}

    d = _device()
    if d is None:
        return {"ok": False, "reason": "没找到设备"}

    # ---- 选格式（与 avf.py 共用 fps.choose_frame_rate）----
    best = None
    for f in d.formats():
        info = _info(f)
        if (info["width"], info["height"]) != (width, height):
            continue
        raw = f.videoSupportedFrameRateRanges()
        ranges = [(float(r.minFrameRate()), float(r.maxFrameRate())) for r in raw]
        choice = fps_policy.choose_frame_rate(ranges, fps)
        if choice is None:
            continue
        score = (0 if info["format"] in prefer else 1,
                 0 if choice.mode == "exact" else 1,
                 abs(choice.fps - fps), choice.fps)
        if best is None or score < best[0]:
            best = (score, f, info, raw, choice)
    if best is None:
        return {"ok": False, "reason": f"{width}x{height}@{fps} 没有匹配的格式"}

    _, fmt, info, raw, choice = best

    # ---- 拿独占锁 ----
    # lockForConfiguration_ 返回 (True, None) 这样的元组，不是裸 bool
    locked = False
    reason = ""
    try:
        r = d.lockForConfiguration_(None)
        if isinstance(r, tuple):
            locked = bool(r[0])
            reason = str(r[1]) if len(r) > 1 and r[1] else ""
        else:
            locked = r is None or bool(r)
    except Exception as e:
        return {"ok": False, "reason": f"锁失败: {type(e).__name__}: {e}"}
    if not locked:
        return {"ok": False,
                "reason": reason or "拿不到独占配置权——多半有别的程序"
                                    "（控制台服务）正在使用摄像头，先停掉再试"}

    err = None
    try:
        d.setActiveFormat_(fmt)

        # 帧时长必须用设备列出的精确 CMTime，自己算会被拒。
        rate = raw[choice.index]
        lo, hi = float(rate.minFrameRate()), float(rate.maxFrameRate())
        kind = fps_policy.duration_kind(choice, lo, hi)
        dur = rate.minFrameDuration() if kind == "min" else rate.maxFrameDuration()
        d.setActiveVideoMinFrameDuration_(dur)
        try:
            d.setActiveVideoMaxFrameDuration_(dur)
        except Exception as exc:
            # 个别固件只接受一个时长；不因此让整个切换失败。
            print(f"[格式] 设置 maxFrameDuration 失败"
                  f"（{type(exc).__name__}: {exc}），回落到 minFrameDuration",
                  flush=True)
        info["fps_set"] = choice.fps
        info["fps_requested"] = float(fps)
        info["fps_mode"] = choice.mode
    except Exception as e:
        err = f"{type(e).__name__}: {e}"
    finally:
        try:
            # 注意：没有下划线
            d.unlockForConfiguration()
        except Exception:
            pass

    if err:
        return {"ok": False, "reason": f"设置失败: {err}"}

    info.update({"ok": True, "device": d.localizedName(),
                 "max_supported": info["max_fps"]})
    return info


def main(argv=None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="q05kvm.video")
    ap.add_argument("--list", action="store_true", help="列出所有格式")
    ap.add_argument("--active", action="store_true", help="看当前生效的格式")
    ap.add_argument("--set", default=None, help="如 1920x1080@60")
    args = ap.parse_args(argv)

    if args.active:
        print(active_format())
        return 0

    if args.list or not args.set:
        rows = describe()
        print(f"{'分辨率':<13}{'帧率':<13}格式")
        for r in sorted(rows, key=lambda x: (-x["width"] * x["height"], -x["max_fps"])):
            if r["width"] < 1280:
                continue
            print(f"{r['width']}x{r['height']:<7}{r['min_fps']:.0f}~{r['max_fps']:.0f} fps{'':<3}"
                  f"{r['format']} {FOURCC_NAMES.get(r['format'], '')}")
        return 0

    res, _, f = args.set.partition("@")
    w, _, h = res.partition("x")
    r = force_format(int(w), int(h), float(f) if f else 60)
    print(r)
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
