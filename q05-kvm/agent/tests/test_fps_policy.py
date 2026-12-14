#!/usr/bin/env python3
"""AVFoundation 帧率策略的纯函数测试（#8 / Q05-08）。

不 import AVFoundation，不需要摄像头。

    python tests/test_fps_policy.py
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import fps as F  # noqa: E402

results: list[bool] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


def choice(ranges, requested):
    return F.choose_frame_rate(ranges, requested)


def main() -> int:
    print("帧率策略")

    # P1/P2 精确命中两个端点。
    c = choice([(30, 60)], 30)
    check("P1 30 精确命中", c and c.fps == 30 and c.mode == "exact"
          and c.index == 0, str(c))
    c = choice([(30, 60)], 60)
    check("P2 60 精确命中", c and c.fps == 60 and c.mode == "exact", str(c))

    # P3 等距取低。
    c = choice([(30, 60)], 45)
    check("P3 45 等距取低到 30", c and c.fps == 30 and c.mode == "clamped_down",
          str(c))

    # P4 区间内取最近端点（向上）。
    c = choice([(30, 60)], 50)
    check("P4 50 取 60", c and c.fps == 60 and c.mode == "clamped_up", str(c))

    # P5/P6 越界 clamp。
    c = choice([(30, 60)], 15)
    check("P5 低于区间取 30", c and c.fps == 30 and c.mode == "clamped_up", str(c))
    c = choice([(30, 60)], 120)
    check("P6 高于区间取 60", c and c.fps == 60 and c.mode == "clamped_down", str(c))

    # P7 多区间：15 精确命中区间 0；20 取全局最近的 15。
    c = choice([(1, 15), (30, 60)], 15)
    ok15 = c and c.fps == 15 and c.index == 0 and c.mode == "exact"
    c = choice([(1, 15), (30, 60)], 20)
    ok20 = c and c.fps == 15 and c.index == 0 and c.mode == "clamped_down"
    check("P7 多区间选择", bool(ok15 and ok20), f"15={ok15} 20={ok20}")

    # P8 空列表。
    check("P8 空区间返回 None", choice([], 30) is None)

    # P9 时长端点：hi 用 minFrameDuration，lo 用 maxFrameDuration。
    c_hi = choice([(30, 60)], 60)
    c_lo = choice([(30, 60)], 30)
    c_same = choice([(60, 60)], 60)
    kinds = (F.duration_kind(c_hi, 30, 60), F.duration_kind(c_lo, 30, 60),
             F.duration_kind(c_same, 60, 60))
    check("P9 duration_kind", kinds == ("min", "max", "min"), str(kinds))

    # P10 阈值公式。
    ts = (F.health_threshold(30), F.health_threshold(60), F.health_threshold(5))
    check("P10 阈值", ts == (22.5, 45.0, 5.0), str(ts))

    # P11 健康判定。
    hs = (F.is_healthy(30, 30), F.is_healthy(22, 30),
          F.is_healthy(30, 60), F.is_healthy(45, 60))
    check("P11 is_healthy", hs == (True, False, False, True), str(hs))

    # P12 状态机：ok(0) → heal(1/2/3) → backoff(4) → healthy 回到 ok(0)。
    seq = []
    failures = 0
    for _ in range(4):
        d = F.watchdog_step(10, 30, failures)
        seq.append(d)
        failures = d.failures
    seq.append(F.watchdog_step(30, 30, failures))
    got = [(d.action, d.failures) for d in seq]
    want = [("heal", 1), ("heal", 2), ("heal", 3), ("backoff", 4), ("ok", 0)]
    check("P12 watchdog 状态机", got == want, str(got))

    # P13 两种失败模式：只有 60 区间请求 30、只有 30 区间请求 60。
    c1 = choice([(60, 60)], 30)
    c2 = choice([(30, 30)], 60)
    p13 = (c1 and c1.mode == "clamped_up"
           and F.watchdog_step(60, 60, 0).action == "ok"
           and F.watchdog_step(30, 60, 0).action == "heal"
           and c2 and c2.mode == "clamped_down"
           and F.watchdog_step(30, 30, 0).action == "ok")
    check("P13 两种失败模式", bool(p13),
          f"up={c1 and c1.mode} down={c2 and c2.mode}")

    # P14 状态字段与 JSON 可序列化。
    st = F.fps_status(30, 30, 30, 29.8)
    keys = {"fps_requested", "fps_effective", "fps_configured",
            "fps_actual", "fps_clamped"}
    ok14 = (set(st) == keys and st["fps_clamped"] is False
            and F.fps_status(30, 60, 60, 60)["fps_clamped"] is True)
    try:
        json.dumps(st)
    except TypeError:
        ok14 = False
    check("P14 fps_status 字段", ok14, str(st))

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败（共 {len(results)} 项）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
