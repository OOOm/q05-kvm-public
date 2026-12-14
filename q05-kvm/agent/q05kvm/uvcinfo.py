"""
读出 MS2131 实际支持的采集模式（直接解 UVC 描述符，不问操作系统）。

为什么要自己解描述符：macOS 只告诉你"它是个摄像头"，不列模式；
OpenCV 更是直接替你挑一个。想看真实上限只能读设备自己声明的能力。

    python -m q05kvm.uvcinfo
"""

from __future__ import annotations

import sys

import usb.core

from .device import _BACKEND

VID, PID = 0x345F, 0x2131

# 帧间隔(100ns) -> fps，只列常见的，用于在描述符尾部反查
KNOWN_INTERVALS = {
    166666: 60, 200000: 50, 250000: 40, 333333: 30, 400000: 25,
    500000: 20, 666666: 15, 1000000: 10, 2000000: 5, 4000000: 2.5, 5000000: 2,
}


def _find():
    for d in usb.core.find(find_all=True, backend=_BACKEND):
        if (d.idVendor, d.idProduct) == (VID, PID):
            return d
    return None


def read_modes(d) -> dict[str, list[tuple[int, int, list[int], int]]]:
    """返回 {格式: [(宽, 高, [fps...], 单帧缓冲字节)]}"""
    blob = bytes(d.ctrl_transfer(0x80, 0x06, 0x0200, 0, 4096))
    blob = blob[: blob[2] | (blob[3] << 8)]

    out: dict[str, list] = {}
    i = 0
    cur = None
    while i + 2 <= len(blob):
        ln, typ = blob[i], blob[i + 1]
        if ln == 0:
            break
        if typ == 0x04 and i + 9 <= len(blob):
            cur = (blob[i + 5], blob[i + 6])          # class, subclass
        elif typ == 0x24 and cur == (0x0E, 0x02):     # VideoStreaming
            sub = blob[i + 2]
            if sub in (0x05, 0x07) and ln >= 9:
                fmt = "MJPEG" if sub == 0x07 else "YUY2"
                w = blob[i + 5] | (blob[i + 6] << 8)
                h = blob[i + 7] | (blob[i + 8] << 8)
                tail = blob[i + 9: i + ln]
                rates = []
                for off in range(len(tail) - 3):
                    v = int.from_bytes(tail[off: off + 4], "little")
                    if v in KNOWN_INTERVALS:
                        rates.append(KNOWN_INTERVALS[v])
                size = (int.from_bytes(blob[i + 21: i + 25], "little")
                        if fmt == "MJPEG" and ln >= 46 else 0)
                out.setdefault(fmt, []).append((w, h, sorted(set(rates), reverse=True), size))
        i += ln
    return out


def main(argv=None) -> int:
    d = _find()
    if d is None:
        print(f"没找到采集设备 {VID:04x}:{PID:04x}")
        return 1

    speed = {1: "Low", 2: "Full", 3: "High (480M)", 4: "Super"}.get(d.speed, d.speed)
    print(f"MS2131  速度={speed}")

    modes = read_modes(d)
    if not modes:
        print("没解析出任何采集模式（描述符格式可能变了）")
        return 1

    for fmt in ("MJPEG", "YUY2"):
        if fmt not in modes:
            continue
        print(f"\n=== {fmt} ===")
        print(f"{'分辨率':<14}{'帧率':<26}{'单帧缓冲':>10}")
        for w, h, rates, size in sorted(modes[fmt], key=lambda x: -x[0] * x[1]):
            rs = " / ".join(f"{r:g}" for r in rates) if rates else "?"
            sz = f"{size / 1024:.0f} KB" if size else "-"
            print(f"{w}x{h:<9}{rs:<26}{sz:>10}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
