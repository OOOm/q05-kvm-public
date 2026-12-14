#!/usr/bin/env python3
"""
q05kvm 命令行工具 —— 不写代码也能验证链路。

    python -m q05kvm.cli probe           # 看设备在不在
    python -m q05kvm.cli cam             # 扫摄像头
    python -m q05kvm.cli shot out.png    # 抓一张图
    python -m q05kvm.cli click 960 540   # 点一下
    python -m q05kvm.cli type "hello"
    python -m q05kvm.cli key ctrl+alt+delete
    python -m q05kvm.cli status
"""

from __future__ import annotations

import argparse
import sys

from .device import KVM, KVMError, list_wch_devices
from .screen import Screen, ScreenError, probe as probe_cams


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="q05kvm")
    ap.add_argument("--camera", type=int, default=0, help="摄像头 index，默认 0")
    ap.add_argument("--size", default="1920x1080", help="被控机分辨率，默认 1920x1080")
    sub = ap.add_subparsers(dest="cmd", required=True)

    for name, help_ in [
        ("probe", "列出 WCH 设备"),
        ("cam", "扫描可用摄像头"),
        ("status", "读键盘指示灯/KVM 状态"),
        ("usb-master", "把 USB-A 口接到 Mac（往 U 盘里拷东西）"),
        ("usb-target", "把 USB-A 口接到被控端（让 Windows 看到 U 盘）"),
        ("usb-status", "查询 USB-A 口当前路由"),
    ]:
        sub.add_parser(name, help=help_)

    p_shot = sub.add_parser("shot", help="抓一张图存盘")
    p_shot.add_argument("path", nargs="?", default="shot.png")
    p_shot.add_argument("--scale", type=float, default=1.0)

    p_click = sub.add_parser("click", help="在像素坐标点击")
    p_click.add_argument("x", type=int)
    p_click.add_argument("y", type=int)
    p_click.add_argument("--double", action="store_true")
    p_click.add_argument("--right", action="store_true")

    p_type = sub.add_parser("type", help="输入文本")
    p_type.add_argument("text")

    p_key = sub.add_parser("key", help="按组合键，如 ctrl+alt+delete")
    p_key.add_argument("combo")

    p_scroll = sub.add_parser("scroll", help="滚轮，正上负下")
    p_scroll.add_argument("amount", type=int)

    p_rgb = sub.add_parser("rgb", help="设置板载 WS2812B 灯的颜色/亮度")
    p_rgb.add_argument("r", type=int, help="红 0-255")
    p_rgb.add_argument("g", type=int, help="绿 0-255")
    p_rgb.add_argument("b", type=int, help="蓝 0-255")

    args = ap.parse_args(argv)

    if args.cmd == "probe":
        found = list(list_wch_devices())
        print("\n".join(found) if found else "没有发现 WCH 设备")
        return 0

    if args.cmd == "cam":
        cams = probe_cams()
        if not cams:
            print("没扫到可用摄像头（检查摄像头权限）")
            return 1
        for idx, w, h in cams:
            print(f"index={idx}  {w}x{h}")
        return 0

    w, h = (int(v) for v in args.size.lower().split("x"))

    if args.cmd in ("shot", "cam"):
        with Screen(index=args.camera) as sc:
            print(f"实际分辨率 {sc.real_width}x{sc.real_height}")
            if args.cmd == "shot":
                sc.save(args.path, scale=args.scale)
                print(f"已保存 {args.path}")
        return 0

    try:
        with KVM(screen_size=(w, h)) as kvm:
            if args.cmd == "status":
                st = kvm.status()
                print(st if st else "设备无响应")
            elif args.cmd == "click":
                if args.right:
                    kvm.right_click(args.x, args.y)
                elif args.double:
                    kvm.double_click(args.x, args.y)
                else:
                    kvm.click(args.x, args.y)
                print(f"已点击 ({args.x}, {args.y})")
            elif args.cmd == "type":
                kvm.ensure_caps_off()
                n = kvm.type_text(args.text)
                print(f"已输入 {n} 个字符")
            elif args.cmd == "key":
                kvm.combo(args.combo)
                print(f"已发送 {args.combo}")
            elif args.cmd == "scroll":
                kvm.scroll(args.amount)
                print(f"已滚动 {args.amount}")
            elif args.cmd == "rgb":
                kvm.set_rgb(args.r, args.g, args.b)
                print(f"灯色已设为 ({args.r}, {args.g}, {args.b})")
            elif args.cmd == "usb-master":
                kvm.usb_switch("master")
                print("USB-A 已接到 Mac —— 可以往里面拷文件了")
            elif args.cmd == "usb-target":
                kvm.usb_switch("target")
                print("USB-A 已接到被控端 —— Windows 那边应该能看到盘")
            elif args.cmd == "usb-status":
                print(kvm.usb_status() or "设备无响应")
    except (KVMError, ScreenError) as e:
        print(f"错误: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
