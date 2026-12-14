#!/usr/bin/env python3
"""
run_terminal.py —— 通过终端跟 Windows 上的 CLI agent 交互（帧协议版）。

前置：Windows 那边已经跑起来了 `windows/kvm_repl.py`，窗口在最前面。

    # 探活
    ./.venv/bin/python run_terminal.py --click 960,540 --ping

    # 跑一条命令，拿回它的输出
    ./.venv/bin/python run_terminal.py --click 960,540 \
        "workbuddy ask --prompt 'summarize the Q3 report'"

`--click` 是终端窗口正文区域的一个像素坐标（点一下把焦点抢过来）。
不填就假设焦点已经在那个窗口上——不建议，容易打错地方。
"""

from __future__ import annotations

import argparse
import sys

from q05kvm import KVM, Screen, TerminalLink
from q05kvm.terminal import FrameError


def parse_xy(s: str) -> tuple[int, int]:
    a, b = s.split(",")
    return int(a), int(b)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", nargs="*", help="要在 Windows 上执行的命令")
    ap.add_argument("--click", default=None, help="终端窗口内的一个像素坐标 x,y")
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--timeout", type=float, default=300.0)
    ap.add_argument("--ping", action="store_true")
    ap.add_argument("--ask", default=None,
                    help="作为任务发给 Windows 上的 CLI agent（用它 --agent-argv-json / --agent-cmd 的模板）")
    args = ap.parse_args()

    w, h = (int(v) for v in args.size.lower().split("x"))
    click = parse_xy(args.click) if args.click else None

    try:
        with KVM(screen_size=(w, h)) as kvm, Screen(index=args.camera) as screen:
            link = TerminalLink(kvm, screen, click_xy=click,
                                default_timeout=args.timeout)

            if args.ping:
                ok = link.handshake()
                print("pong ✅ REPL 活着" if ok else "❌ 没看到 PONG，检查窗口焦点/字体大小")
                return 0 if ok else 1

            if args.ask:
                print(f"→ ASK: {args.ask}")
                out = link.ask(args.ask, timeout=args.timeout)
                print("--- 回答 ---")
                print(out)
                print(f"--- {len(out.splitlines())} 行 ---")
                return 0

            if not args.command:
                ap.error("要么给 --ping / --ask，要么给一条命令")

            cmd = " ".join(args.command)
            print(f"→ RUN: {cmd}")
            out = link.run(cmd, timeout=args.timeout)
            print("--- 输出 ---")
            print(out)
            print(f"--- {len(out.splitlines())} 行 ---")
            return 0

    except FrameError as e:
        print(f"帧错误: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001
        print(f"错误: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
