#!/usr/bin/env python3
"""
run_bridge.py —— 让 Mac 上的 agent 跟 Windows 上的 agent 对话，全程不走网络。

底层只有两件事：Mac 往 USB 写键鼠 HID 包，Mac 从 UVC 读 HDMI 画面。

先做一步（找坐标）
------------------
    ./.venv/bin/python -m q05kvm.cli shot calib.png

打开 calib.png，量出 Windows 上那个 agent 的**输入框中心点**像素坐标，
填到 --input 里（原图分辨率，别缩放）。顺便量出聊天记录区的 x,y,w,h 填 --transcript，
只 OCR 这块能快 3～5 倍。

然后：
    ./.venv/bin/python run_bridge.py --input 960,1040 --transcript 0,100,1920,900 \
        "把刚才那份文档总结成三点"

探活：
    ./.venv/bin/python run_bridge.py --input 960,1040 --ping

或者作为 Python 模块用（给 Mac 上的 agent 挂进去）：

    from q05kvm import KVM, Screen, AgentLink, Layout
    with KVM(screen_size=(1920, 1080)) as kvm, Screen(0) as screen:
        link = AgentLink(kvm, screen, Layout(input_xy=(960, 1040)))
        print(link.ask("把周报总结成三点"))
"""

from __future__ import annotations

import argparse
import os
import sys

from q05kvm import AgentLink, KVM, Layout, LinkError, Screen


def parse_xy(s: str) -> tuple[int, int]:
    a, b = s.split(",")
    return int(a), int(b)


def parse_region(s: str | None):
    if not s:
        return None
    p = [int(v) for v in s.split(",")]
    if len(p) != 4:
        raise SystemExit("--transcript 需要 x,y,w,h 四个数")
    return tuple(p)  # type: ignore[return-value]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="*", help="要发给 Windows agent 的话")
    ap.add_argument("--input", required=True, help="输入框中心点像素坐标 x,y")
    ap.add_argument("--transcript", default=None, help="聊天记录区 x,y,w,h（可选，能大幅提速）")
    ap.add_argument("--size", default="1920x1080", help="被控机分辨率")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--timeout", type=float, default=180.0)
    ap.add_argument("--ping", action="store_true", help="只探活，确认对面有反应")
    ap.add_argument("--instruction", default=None, help="覆盖哨兵指令（必须含 {done}）")
    ap.add_argument("--done-min-count", type=int, default=2,
                    help="哨兵至少出现几次才算完成；目标端不显示你发的消息时设为 1")
    args = ap.parse_args()

    w, h = (int(v) for v in args.size.lower().split("x"))
    layout = Layout(input_xy=parse_xy(args.input), transcript=parse_region(args.transcript))

    kw = {}
    if args.instruction:
        kw["instruction"] = args.instruction

    try:
        with KVM(screen_size=(w, h)) as kvm, Screen(index=args.camera) as screen:
            link = AgentLink(
                kvm, screen, layout,
                default_timeout=args.timeout,
                done_min_count=args.done_min_count,
                shot_dir="./shots",
                **kw,
            )
            if args.ping:
                ok = link.ping(timeout=args.timeout)
                print("pong ✅ 对面是活的" if ok else "❌ 没反应，检查坐标/焦点/对方是否在运行")
                return 0 if ok else 1

            if not args.prompt:
                ap.error("要么给 --ping，要么给一句话")
            question = " ".join(args.prompt)
            print(f"→ 发送: {question}")
            answer = link.ask(question, timeout=args.timeout)
            print(f"← 收到: {answer}\n")
            print(f"（{len(answer)} 字符，全程只走了 USB HID + HDMI）")
            return 0
    except LinkError as e:
        print(f"失败: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # 设备/摄像头类错误
        print(f"错误: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
