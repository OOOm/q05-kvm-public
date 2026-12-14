#!/usr/bin/env python3
"""键盘摆渡的闭环测试：生成 -> 模拟敲入 -> 解码 -> 比对原始字节。

不需要硬件：把 "echo X >> f" 这些行当成已被执行，把片段拼回去再解码。
"""

from __future__ import annotations

import os
import secrets
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import kbdferry  # noqa: E402

results: list[bool] = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


def main() -> int:
    tmp = tempfile.mkdtemp()

    print("往返一致性")
    for size in (0, 1, 137, 200, 201, 5000):
        path = os.path.join(tmp, f"f{size}.bin")
        data = secrets.token_bytes(size)
        with open(path, "wb") as fh:
            fh.write(data)
        p = kbdferry.plan_file(path, chunk_chars=200)
        got = kbdferry.decode_lines(p.lines)
        check(f"{size}B 往返一致", got == data, f"{len(got)}B")

    print("\n命令行格式")
    path = os.path.join(tmp, "x.bin")
    with open(path, "wb") as fh:
        fh.write(b"hello world" * 50)
    p = kbdferry.plan_file(path, target_dir="C:\\mb", chunk_chars=64)
    check("用 >> 追加", all(">>" in ln for ln in p.lines))
    check("路径正确", all("C:\\mb\\payload.b64" in ln for ln in p.lines))
    check("行长度不超限", all(len(ln) <= 64 + 40 for ln in p.lines),
          str(max(len(ln) for ln in p.lines)))
    check("base64 字符安全", all(c.isalnum() or c in "+/=" for ln in p.lines
                                for c in ln.split(" >> ")[0].replace("echo ", "")),
          "")

    print("\n断点续传")
    full = kbdferry.plan_file(path, chunk_chars=64)
    part = kbdferry.plan_file(path, chunk_chars=64, start=2)
    check("续传行数变少", len(part.lines) == len(full.lines) - 2,
          f"{len(full.lines)} -> {len(part.lines)}")
    check("续传内容对齐", part.lines == full.lines[2:])
    # 前 2 行 + 剩下的，拼回来必须还是原文件
    stitched = kbdferry.decode_lines(full.lines[:2] + part.lines)
    check("拼接后仍完整", stitched == open(path, "rb").read())

    print("\n代价模型")
    eta_jar = kbdferry.estimate(1_132_392)
    eta_src = kbdferry.estimate(20_000)
    check("850KB 判定为不可行", eta_jar > 1800, kbdferry.fmt_duration(eta_jar))
    check("15KB 判定为可行", eta_src <= 1800, kbdferry.fmt_duration(eta_src))
    check("大块更快", kbdferry.estimate(100000, chunk_chars=500)
          < kbdferry.estimate(100000, chunk_chars=50))
    check("关掉校验更快", kbdferry.estimate(100000, line_verify=0.0)
          < kbdferry.estimate(100000, line_verify=0.3))
    check("格式化合理", kbdferry.fmt_duration(30).endswith("秒")
          and "分钟" in kbdferry.fmt_duration(120)
          and "小时" in kbdferry.fmt_duration(7200))

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
