#!/usr/bin/env python3
"""跑 q05-kvm/agent/tests/ 下所有离线测试，跑完再汇总。

    python3 tools/run_tests.py                 # 全部跑完再汇总
    python3 tools/run_tests.py --fail-fast     # 本地快循环
    python3 tools/run_tests.py --only test_web_auth --timeout 300
    python3 tools/run_tests.py --list
    python3 tools/run_tests.py --exclude test_link_sim.py   # 排除 flaky 用例
    python3 tools/run_tests.py --require-node  # CI：node 缺失按环境错误退出

退出码：0 = 全部通过；1 = 有失败或超时；2 = 环境/setup 错误。
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "q05-kvm" / "agent" / "tests"
DEFAULT_TIMEOUT = 180.0
TAIL_LINES = 30
COMPILE_PATHS = [
    "q05-kvm/agent/q05kvm",
    "q05-kvm/agent/tests",
    "q05-kvm/agent/run_agent.py",
    "q05-kvm/agent/run_bridge.py",
    "q05-kvm/agent/run_terminal.py",
    "q05-kvm/tools",
    "tools",
]


def discover() -> list[Path]:
    return sorted(TESTS.glob("test_*.py"))


def pick_python(explicit: str | None) -> Path:
    """--python > $Q05_PYTHON > agent/.venv/bin/python > 当前解释器。"""
    if explicit:
        return Path(explicit).expanduser()
    from_env = os.environ.get("Q05_PYTHON")
    if from_env:
        return Path(from_env).expanduser()
    venv = ROOT / "q05-kvm" / "agent" / ".venv" / "bin" / "python"
    if venv.exists():
        return venv
    return Path(sys.executable)


def select(tests: list[Path], patterns: list[str]) -> list[Path]:
    if not patterns:
        return tests
    picked = [t for t in tests
              if any(p in t.name or p in str(t) for p in patterns)]
    return sorted(picked)


def split_excluded(tests: list[Path], patterns: list[str]):
    """按 glob 拆出 (保留, [(被排除, 命中的 pattern)])。"""
    if not patterns:
        return tests, []
    kept: list[Path] = []
    excluded: list[tuple[Path, str]] = []
    for test in tests:
        hit = next((p for p in patterns
                    if fnmatch.fnmatch(test.name, p)
                    or fnmatch.fnmatch(str(test), p)), None)
        if hit is None:
            kept.append(test)
        else:
            excluded.append((test, hit))
    return kept, excluded


def compileall(python: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [str(python), "-m", "compileall", "-q", *COMPILE_PATHS],
        cwd=ROOT, capture_output=True, text=True, errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def tail(output: str, lines: int = TAIL_LINES) -> str:
    rows = output.rstrip().splitlines()
    return "\n".join(rows[-lines:])


def run_one(python: Path, test: Path, timeout: float) -> tuple[str, float, str]:
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [str(python), str(test)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        cost = time.monotonic() - start
        parts = []
        for stream in (exc.stdout, exc.stderr):
            if stream:
                parts.append(stream if isinstance(stream, str)
                             else stream.decode("utf-8", "replace"))
        return "TIMEOUT", cost, "".join(parts)
    cost = time.monotonic() - start
    status = "ok" if proc.returncode == 0 else "FAIL"
    return status, cost, (proc.stdout or "") + (proc.stderr or "")


def main() -> int:
    ap = argparse.ArgumentParser(description="跑 q05-kvm/agent/tests 下的离线测试")
    ap.add_argument("--fail-fast", action="store_true", help="第一个失败/超时就停")
    ap.add_argument("--only", action="append", default=[],
                    metavar="PATTERN", help="只跑文件名包含该子串的测试，可重复")
    ap.add_argument("--exclude", action="append", default=[],
                    metavar="GLOB", help="按 glob 排除测试（可重复），匹配文件名或路径")
    ap.add_argument("--list", action="store_true", help="只列出发现到的测试")
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                    metavar="SECONDS", help=f"单个脚本超时（默认 {DEFAULT_TIMEOUT:g}s）")
    ap.add_argument("--python", default=None, help="指定解释器")
    ap.add_argument("--require-node", action="store_true",
                    help="找不到 node 时按环境错误退出（CI 用）")
    args = ap.parse_args()

    if args.timeout <= 0:
        print("错误：--timeout 必须大于 0", file=sys.stderr)
        return 2

    tests = discover()
    if not tests:
        print(f"错误：在 {TESTS} 下没有发现 test_*.py", file=sys.stderr)
        return 2

    python = pick_python(args.python)
    if not python.exists():
        print(f"错误：解释器不存在：{python}", file=sys.stderr)
        return 2

    picked = select(tests, args.only)
    if not picked:
        print(f"错误：--only {args.only} 没有匹配到测试", file=sys.stderr)
        return 2

    picked, excluded = split_excluded(picked, args.exclude)
    if not picked:
        print(f"错误：--exclude {args.exclude} 把测试全部排除了", file=sys.stderr)
        return 2

    if args.list:
        for test in picked:
            print(f"{python} {test}")
        for test, pattern in excluded:
            print(f"# EXCLUDED (--exclude {pattern}) {test}")
        return 0

    if args.require_node and shutil.which("node") is None:
        print("错误：找不到 node（JS 门禁需要）。先跑："
              "cd q05-kvm/agent/windows && npm ci", file=sys.stderr)
        return 2

    if excluded:
        names = ", ".join(test.name for test, _ in excluded)
        print(f"排除 {len(excluded)} 个测试（--exclude）：{names}")
    print(f"发现 {len(picked)} 个测试"
          f"（排除 {len(excluded)} 个）；解释器 {python}；"
          f"单脚本超时 {args.timeout:g}s")
    passed = failed = timed_out = 0
    total_start = time.monotonic()

    for test in picked:
        status, cost, output = run_one(python, test, args.timeout)
        if status == "ok":
            passed += 1
        elif status == "TIMEOUT":
            timed_out += 1
        else:
            failed += 1
        print(f"{status:<7} {test.name} ({cost:.1f}s)")
        if status != "ok":
            print(f"--- {test.name} 输出末尾（{TAIL_LINES} 行）---")
            print(tail(output) or "(无输出)")
            print("---")
            if args.fail_fast:
                break

    compile_rc, compile_out = compileall(python)
    if compile_rc == 0:
        print("compileall OK")
    else:
        print("compileall FAIL")
        print(tail(compile_out))

    total = time.monotonic() - total_start
    print(f"\n{passed} passed, {failed} failed, {timed_out} timed out "
          f"in {total:.1f}s")
    if failed or timed_out or compile_rc:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
