"""探测采集格式：到底能不能拿到 1080p60 YUY2。

必须由有摄像头权限的终端来跑（通常是你自己的 Terminal 窗口）。
"""

from __future__ import annotations

import time


def speed_name(sp) -> str:
    return {3: "High 480M", 4: "Super 5G", 5: "Super+ 10G"}.get(sp, str(sp))


def try_open(title: str, fourcc: str | None, w: int, h: int, fps: int,
             force: bool) -> bool:
    import cv2

    from . import video

    print(f"\n\033[1m{title}\033[0m")

    if force:
        prefer = ("yuvs",) if (fourcc or "").upper() == "YUY2" else ("420v", "420f")
        forced = video.force_format(w, h, fps, prefer=prefer)
        if forced and forced.get("ok"):
            print(f"  AVFoundation 已指定 {forced['width']}x{forced['height']}"
                  f"@{forced['fps']:.0f} [{forced['format']}]"
                  f"（上限 {forced['max_supported']:.0f}）")
        else:
            print(f"  AVFoundation 指定失败: {forced}")

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("  ✗ 打不开摄像头（可能是权限问题）")
        return False

    if fourcc:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fourcc))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
    cap.set(cv2.CAP_PROP_FPS, fps)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    for _ in range(4):
        cap.read()

    gw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    gh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    gf = float(cap.get(cv2.CAP_PROP_FPS) or 0)

    t0 = time.monotonic()
    n = 0
    for _ in range(20):
        ok, _f = cap.read()
        if ok:
            n += 1
    dt = time.monotonic() - t0
    real = n / dt if dt > 0 else 0.0

    cap.release()

    good = (gw, gh) == (w, h) and real >= fps * 0.7
    mark = "\033[32m✅\033[0m" if good else "\033[33m⚠️ \033[0m"
    print(f"  {mark} 报告 {gw}x{gh} @ {gf:.0f}fps   实测 {real:.1f}fps")
    return good


def main() -> int:
    print("=" * 58)
    print(" 采集格式探测")
    print("=" * 58)

    sp = None
    try:
        import usb.core

        from .device import _BACKEND

        for d in usb.core.find(find_all=True, backend=_BACKEND):
            if (d.idVendor, d.idProduct) == (0x345f, 0x2131):
                sp = d.speed
                break
    except Exception:
        pass
    print(f"\n  USB 速度: {speed_name(sp)}")

    results = {}
    results["① 系统自协商 1080p"] = try_open(
        "① 不指定格式，让系统自己协商", None, 1920, 1080, 60, force=False)
    results["② YUY2 1080p60"] = try_open(
        "② 强制 YUY2 + 1080p60（native 模式用的）", "YUY2", 1920, 1080, 60, force=True)
    results["③ YUY2 1080p30"] = try_open(
        "③ 强制 YUY2 + 1080p30", "YUY2", 1920, 1080, 30, force=True)
    results["④ MJPEG 1080p60"] = try_open(
        "④ 强制 MJPEG + 1080p60", "MJPG", 1920, 1080, 60, force=True)
    results["⑤ OpenCV 自选 1080p"] = try_open(
        "⑤ OpenCV 自选（不碰 AVFoundation）", "MJPG", 1920, 1080, 60, force=False)

    print("\n" + "=" * 58)
    for k, v in results.items():
        print(f"  {'✅' if v else '  '} {k}")
    print("=" * 58)
    print(" 打 ✅ 的那一行就是能用的配置")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
