#!/usr/bin/env python3
"""组合键的报文序列测试：不需要硬件，只验证"发出去的顺序对不对"。

这条测试是被真机问题逼出来的：原来把修饰键和主键塞进同一个报告，
Windows 直接忽略，所有组合键都不生效。
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import keymap, protocol as P  # noqa: E402
from q05kvm.device import KVM  # noqa: E402

results: list[bool] = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


def fake_kvm() -> tuple[KVM, list[bytes]]:
    """造一个不发 USB、只记录报文的 KVM。"""
    k = KVM.__new__(KVM)
    k.screen_w, k.screen_h = 1920, 1080
    k.key_delay = 0.0
    k.read_timeout_ms = 100
    k.dev = None
    sent: list[bytes] = []
    k._send = lambda pkt: sent.append(pkt)          # type: ignore[method-assign]
    return k, sent


def report_of(pkt: bytes) -> bytes:
    """取出 8 字节 HID 键盘报告（跳过命令码和保留字节）。"""
    return pkt[2:]


def main() -> int:
    print("组合键的报文顺序")

    k, sent = fake_kvm()
    k.combo("ctrl+alt+delete")

    check("一共发了 4 个报告", len(sent) == 4, f"{len(sent)} 个")
    reps = [report_of(p) for p in sent]
    check("① 只按修饰键", reps[0] == bytes([0x05, 0, 0, 0, 0, 0, 0, 0]), reps[0].hex(" "))
    check("② 修饰键 + 主键", reps[1] == bytes([0x05, 0, 0x4C, 0, 0, 0, 0, 0]), reps[1].hex(" "))
    check("③ 松开主键（修饰键仍按着）",
          reps[2] == bytes([0x05, 0, 0, 0, 0, 0, 0, 0]), reps[2].hex(" "))
    check("④ 全部松开", reps[3] == bytes(8), reps[3].hex(" "))

    print("\nwin+r")
    k, sent = fake_kvm()
    k.combo("win+r")
    reps = [report_of(p) for p in sent]
    check("Win 先单独按下", reps[0] == bytes([0x08, 0, 0, 0, 0, 0, 0, 0]), reps[0].hex(" "))
    check("再按 R", reps[1] == bytes([0x08, 0, 0x15, 0, 0, 0, 0, 0]), reps[1].hex(" "))
    check("最后全松", reps[-1] == bytes(8))

    print("\n无修饰键的组合")
    k, sent = fake_kvm()
    k.combo("enter")
    check("单键只有按下+松开 2 个报告", len(sent) == 2, f"{len(sent)} 个")
    check("按下的是回车", report_of(sent[0])[2] == 0x28)
    check("然后松开", report_of(sent[1]) == bytes(8))

    print("\n只按修饰键（单独的 win）")
    k, sent = fake_kvm()
    k.combo("win")
    check("2 个报告", len(sent) == 2, f"{len(sent)} 个")
    check("按下 Win", report_of(sent[0]) == bytes([0x08, 0, 0, 0, 0, 0, 0, 0]))
    check("松开", report_of(sent[1]) == bytes(8))

    print("\n三键组合 ctrl+shift+esc")
    k, sent = fake_kvm()
    k.combo("ctrl+shift+esc")
    reps = [report_of(p) for p in sent]
    check("修饰键位 0x03", reps[0] == bytes([0x03, 0, 0, 0, 0, 0, 0, 0]), reps[0].hex(" "))
    check("主键 ESC", reps[1][2] == 0x29, reps[1].hex(" "))

    print("\n报文长度与命令码")
    k, sent = fake_kvm()
    k.combo("alt+tab")
    check("每包 10 字节", all(len(p) == 10 for p in sent))
    check("命令码都是 0x01", all(p[0] == 0x01 for p in sent))

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
