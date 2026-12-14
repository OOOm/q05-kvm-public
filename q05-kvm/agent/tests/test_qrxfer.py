#!/usr/bin/env python3
"""光学通道测试：真二维码、真 JPEG 退化、真解码。不碰硬件。"""

from __future__ import annotations

import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import qrxfer  # noqa: E402

results: list[bool] = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


def show(payloads, grid=2, q=75):
    """渲染 + 模拟采集 + 解码，返回条目。"""
    frame = qrxfer.render_frame(payloads, grid=grid)
    return qrxfer.decode_frame(qrxfer.simulate_capture(frame, quality=q))


def main() -> int:
    rnd = random.Random(42)

    print("协议解析")
    m = qrxfer.parse_payload(qrxfer.build_manifest(10, 450, 4000, "b" * 64))
    check("清单可解析", m and m["kind"] == "manifest" and m["chunks"] == 10)
    d = qrxfer.parse_payload(qrxfer.build_data(3, b"abc"))
    check("数据块可解析", d and d["data"] == b"abc")
    check("垃圾载荷被拒", qrxfer.parse_payload("hello world") is None)
    check("坏 base64 被拒", qrxfer.parse_payload("Q5D0000100000000!!!") is None)
    good = qrxfer.build_data(1, b"payload")
    bad = good[:9] + "00000000" + good[17:]
    check("CRC 不符被拒", qrxfer.parse_payload(bad) is None)

    print("\n网格几何一致（渲染端/解码端必须同一套）")
    cells = qrxfer.grid_cells((1080, 1920), 2)
    check("四个格子", len(cells) == 4)
    check("格子是正方形", all(c[4] == cells[0][4] for c in cells), str(cells[0][4]))
    check("整体居中", cells[0][2] == (1080 - cells[0][4] * 2) // 2, f"y0={cells[0][2]}")

    print("\n清单单独一帧")
    data = bytes(rnd.getrandbits(8) for _ in range(800))   # CHUNK=400 -> 正好 2 块
    manifest, chunks = qrxfer.plan_frames(data)
    check("拆成 2 块", len(chunks) == 2)
    entries = show([manifest], grid=1)
    check("清单能解出来", len(entries) == 1, f"{len(entries)} 条")

    print("\n2x2 数据帧（关键：一帧四码都要解出）")
    got = show([chunks[0], chunks[1], chunks[1], chunks[0]])
    check("四码全解出", len(got) == 2, f"{len(got)} 个不同块")
    check("两个块都到了", {e["idx"] for e in got} == {0, 1}, str([e["idx"] for e in got]))

    r = qrxfer.Reassembler()
    r.fill_from(entries)
    r.fill_from(got)
    check("收齐", r.complete, f"{r.have}/{r.total}")
    check("重组正确", r.assemble() == data)

    print("\n丢帧后靠循环播放补回来")
    r2 = qrxfer.Reassembler()
    r2.fill_from(show([manifest], grid=1))
    r2.fill_from(show([chunks[0], chunks[0], chunks[0], chunks[0]]))   # 只播了第 0 块
    check("此时不完整", not r2.complete, f"{r2.have}/{r2.total}")
    check("缺的是第 1 块", r2.missing() == [1], str(r2.missing()))
    r2.fill_from(show([chunks[1], chunks[1], chunks[1], chunks[1]]))   # 下一轮补上
    check("补回后收齐", r2.complete and r2.assemble() == data)

    print("\n重复帧不重复计")
    before = len(r2.chunks)
    r2.fill_from(show([chunks[0], chunks[1], chunks[0], chunks[1]]))
    check("重复块被忽略", len(r2.chunks) == before, str(before))

    print("\n整体 sha256 能抓住内容错误")
    r3 = qrxfer.Reassembler()
    r3.add(qrxfer.parse_payload(manifest))
    r3.chunks[0] = b"\x00" * 450
    r3.chunks[1] = b"\x00" * 450
    try:
        r3.assemble()
        check("坏内容被拒", False, "竟然通过了")
    except ValueError as e:
        check("坏内容被拒", "校验失败" in str(e))

    print("\n按真实节奏拼 8 块（发送端循环重播）")
    big = bytes(rnd.getrandbits(8) for _ in range(3200))   # 8 块
    mf, ch = qrxfer.plan_frames(big)
    r4 = qrxfer.Reassembler()
    r4.fill_from(show([mf], grid=1))
    frames = 1
    t0 = time.time()
    # 真实发送端是**循环播放**的：收不齐就一直重播，所以允许丢帧
    for _pass in range(5):
        for i in range(0, len(ch), 4):
            group = ch[i: i + 4]
            while len(group) < 4:
                group = group + group
            r4.fill_from(show(group[:4]))
            frames += 1
        if r4.complete:
            break
    dt = time.time() - t0
    check("8 块收齐", r4.complete, f"{r4.have}/{r4.total}")
    check("内容完全正确", r4.assemble() == big)
    check("耗时合理（含重播）", dt < 25, f"{dt:.1f}s / {frames} 帧")

    print("\n速率推算")
    for fps in (10, 20):
        bpf = qrxfer.CHUNK * qrxfer.GRID * qrxfer.GRID
        eta = 850 * 1024 / (bpf * fps)
        print(f"    {fps} fps → {bpf*fps/1024:.1f} KB/s → 850KB 约 {eta:.0f} 秒")
    check("远超键盘通道", qrxfer.CHUNK * 4 * 10 / 1024 > 10)

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
