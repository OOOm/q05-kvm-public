"""
键盘摆渡：把文件改成「一行行敲进去」的形式。

为什么需要它
------------
KVM 没有文件通道，只有键盘。键盘能传字节，但速率是硬上限：

    每个字符 = 一次按下 + 一次松开 = 两次 USB 中断传输
    我们的 tap() 还有 type_interval 和固定 5ms 间隔
    再加上「每行敲完 OCR 校验一次」的成本

算下来大约 45~90 字符/秒。于是：

    850 KB 的 jar → base64 后 113 万字符 → 3.5 ~ 7 小时   ← 不可行
    15 KB 的源码 → 2 万字符         → 4 ~ 8 分钟         ← 可行

结论：键盘只能传 KB 级。真要靠它，就得把要传的东西做小。

协议
----
    echo <base64片段> >> C:\\mb\\payload.b64     ← 每行 ≤ chunk 个字符
    ...
    certutil -decode payload.b64 payload.bin     ← Windows 自带，不用装东西

certutil 会忽略换行，所以简单拼接是安全的。每行带序号，配合 OCR 校验可以断点续传。
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

# 键盘通道的默认代价模型（可在真机上校准后覆盖）
PER_CHAR_SEND = 0.012    # type_interval，按一次键的停留时间
PER_KEY_OVERHEAD = 0.005  # tap() 里松开后的固定间隔
PER_LINE_VERIFY = 0.30   # 每行一次截图 + OCR 校验


@dataclass
class Plan:
    source_bytes: int
    encoded_chars: int
    chunk_chars: int
    lines: list[str]
    eta_seconds: float
    feasible: bool


def _cps(type_interval: float, chunk_chars: int, line_verify: float) -> float:
    """有效字符/秒：包含打字和每行校验。"""
    per_line = chunk_chars * (type_interval + PER_KEY_OVERHEAD) + line_verify
    return chunk_chars / per_line


def estimate(encoded_chars: int, type_interval: float = PER_CHAR_SEND,
             chunk_chars: int = 200, line_verify: float = PER_LINE_VERIFY) -> float:
    return encoded_chars / _cps(type_interval, chunk_chars, line_verify)


def plan_file(path: str | Path, target_dir: str = "C:\\mb",
              chunk_chars: int = 200, type_interval: float = PER_CHAR_SEND,
              line_verify: float = PER_LINE_VERIFY, start: int = 0) -> Plan:
    """把一个文件拆成要敲的命令行。

    一律走 base64，不做"直接敲源码"——因为 cmd 的 echo 会把
    & | < > % ^ 这些字符吃掉，而 Java 源码里泛型和运算符全是这些。
    base64 只有字母数字 + / =，是安全的。

    start 用来断点续传：从第几行开始接着敲（行是确定性的，重算即可）。
    """
    data = Path(path).read_bytes()
    payload = base64.b64encode(data).decode("ascii")

    tdir = target_dir.rstrip("\\")
    b64_path = f"{tdir}\\payload.b64"
    all_lines = []
    for i in range(0, len(payload), chunk_chars):
        chunk = payload[i:i + chunk_chars]
        all_lines.append(f"echo {chunk} >> {b64_path}")

    remaining = all_lines[start:]
    eta = estimate(len(payload) - start * chunk_chars, type_interval, chunk_chars, line_verify)
    return Plan(len(data), len(payload), chunk_chars, remaining, eta, _is_feasible(eta))


def _is_feasible(eta: float) -> bool:
    return eta <= 1800  # 半小时以内算可行


def decode_lines(lines: list[str]) -> bytes:
    """把 'echo X >> file' 这些行「模拟执行」一遍，还原出原始字节。

    测试用：证明这套生成/拼接/解码是闭环的，不用真上硬件。
    """
    buf: list[str] = []
    for line in lines:
        if not line.startswith("echo "):
            continue
        rest = line[len("echo "):]
        chunk = rest.split(" >> ")[0]
        buf.append(chunk)
    return base64.b64decode("".join(buf))


def fmt_duration(sec: float) -> str:
    if sec < 60:
        return f"{sec:.0f} 秒"
    if sec < 3600:
        return f"{sec / 60:.1f} 分钟"
    return f"{sec / 3600:.1f} 小时"


def report(p: Plan) -> str:
    out = [
        f"源文件        {p.source_bytes:,} B",
        f"编码后        {p.encoded_chars:,} 字符",
        f"每行          {p.chunk_chars} 字符",
        f"行数          {len(p.lines):,}",
        f"预计耗时      {fmt_duration(p.eta_seconds)}",
        f"结论          {'✅ 可行' if p.feasible else '❌ 不现实，换 USB 摆渡'}",
    ]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="q05kvm.kbdferry", description="键盘传输可行性评估")
    ap.add_argument("path", help="要传的文件")
    ap.add_argument("--chunk", type=int, default=200)
    ap.add_argument("--target", default="C:\\mb")
    ap.add_argument("--type-interval", type=float, default=PER_CHAR_SEND)
    ap.add_argument("--no-verify", action="store_true", help="不做每行 OCR 校验（更快但可能出错）")
    ap.add_argument("--emit", action="store_true", help="把命令行打印出来")
    args = ap.parse_args(argv)

    line_verify = 0.0 if args.no_verify else PER_LINE_VERIFY
    p = plan_file(args.path, args.target, args.chunk, args.type_interval, line_verify)
    print(report(p))
    if args.emit:
        print("\n--- 要敲的行 ---")
        for line in p.lines[:5]:
            print(line)
        if len(p.lines) > 5:
            print(f"... 还有 {len(p.lines) - 5:,} 行")
    return 0 if p.feasible else 1


if __name__ == "__main__":
    raise SystemExit(main())
