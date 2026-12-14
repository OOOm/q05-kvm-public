#!/usr/bin/env python3
"""滚轮的两个 bug 的回归测试：

① 滚轮包把坐标写成 (0,0) —— 光标会被顺带挪到左上角
② 触控板一次轻扫产生几十个事件，每个都算一格 → 一下滑出去很远
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import protocol as P  # noqa: E402
from q05kvm.device import KVM  # noqa: E402

results: list[bool] = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


def fake_kvm():
    k = KVM.__new__(KVM)
    k.screen_w, k.screen_h = 1920, 1080
    k.key_delay = 0.0
    k.read_timeout_ms = 100
    k.dev = None
    k._pos = (0, 0)
    sent = []
    k._send = lambda pkt: sent.append(pkt)
    return k, sent


def parse(pkt):
    """拆出 (buttons, x, y, wheel)"""
    return pkt[2], pkt[3] | (pkt[4] << 8), pkt[5] | (pkt[6] << 8), pkt[7]


def main() -> int:
    print("① 滚轮不该挪动光标")
    k, sent = fake_kvm()
    k.move(960, 540)
    before = k._pos
    check("移动后记住位置", before != (0, 0), str(before))

    sent.clear()
    k.scroll(3)
    check("3 格一包发完", len(sent) == 1, str(len(sent)))
    coords = [(parse(p)[1], parse(p)[2]) for p in sent]
    check("坐标保持不动", all(c == before for c in coords), f"{coords} vs {before}")
    check("坐标不是 (0,0)", before != (0, 0) and all(c != (0, 0) for c in coords))

    wheels = [parse(p)[3] for p in sent]
    check("包里带着 3 格", all(w == 3 for w in wheels), str(wheels))

    print("\n①b 多格要分块，避免一帧跳太多")
    k, sent = fake_kvm()
    k.move(500, 500); sent.clear()
    import time as _t
    t0 = _t.time()
    k.scroll(9)
    dt = _t.time() - t0
    check("9 格分成 3 块", len(sent) == 3, str(len(sent)))
    check("每块不超过 3 格", all(abs(parse(p)[3] if parse(p)[3] < 128 else parse(p)[3]-256) <= 3
                          for p in sent), str([parse(p)[3] for p in sent]))
    check("块间有间隔", dt >= 0.020, f"{dt*1000:.0f}ms")

    print("\n② 向下滚方向正确")
    k, sent = fake_kvm()
    k.move(100, 100)
    sent.clear()          # move 自己也发了一包，别混进来
    k.scroll(-2)
    wheels = [parse(p)[3] for p in sent]
    check("向下滚 wheel=0xFE（-2）", all(w == 0xFE for w in wheels), str(wheels))

    print("\n③ 单次滚动量上限")
    k, sent = fake_kvm()
    k.move(500, 500)
    sent.clear()
    k.scroll(1000)
    def signed(b): return b - 256 if b > 127 else b
    check("总量被限制在 9 格", sum(abs(signed(parse(p)[3])) for p in sent) == 9,
          str([signed(parse(p)[3]) for p in sent]))
    check("最多 3 个包", len(sent) <= 3, str(len(sent)))
    check("坐标仍然没动", k._pos == k._to_abs(500, 500), str(k._pos))

    print("\n④ 滚轮不影响后续点击的位置")
    k, sent = fake_kvm()
    k.move(800, 600)
    k.scroll(1)
    sent.clear()
    k.click(800, 600)
    pts = [(parse(p)[0], parse(p)[1], parse(p)[2]) for p in sent]
    check("点击落在原位置", all((x, y) == k._to_abs(800, 600) for _, x, y in pts), str(pts))

    print("\n⑤ 0 不发送")
    k, sent = fake_kvm()
    k.scroll(0)
    check("amount=0 不发包", len(sent) == 0, str(len(sent)))

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
