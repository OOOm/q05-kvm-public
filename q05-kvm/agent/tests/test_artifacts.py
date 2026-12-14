#!/usr/bin/env python3
"""薄包装：让 #10 的 runner 自动发现产物校验（#11a）。

真正实现是 q05-kvm/tools/verify_artifacts.py；这里断言干净树 exit 0，
并跑一次 --self-test，防止校验脚本本身被改坏。

    python tests/test_artifacts.py
"""

from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
Q05 = os.path.dirname(os.path.dirname(HERE))          # q05-kvm/
SCRIPT = os.path.join(Q05, "tools", "verify_artifacts.py")

results: list[bool] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


def main() -> int:
    print("产物清单校验")
    proc = subprocess.run(
        [sys.executable, SCRIPT],
        cwd=Q05, capture_output=True, text=True, timeout=120,
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    check("verify_artifacts.py exit 0", proc.returncode == 0,
          f"exit={proc.returncode}")
    check("清单覆盖 3 个产物", "3 个产物全部通过" in proc.stdout,
          proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else out[:120])

    st = subprocess.run(
        [sys.executable, SCRIPT, "--self-test"],
        cwd=Q05, capture_output=True, text=True, timeout=120,
    )
    check("verify_artifacts.py --self-test", st.returncode == 0,
          (st.stdout or st.stderr).strip().splitlines()[-1]
          if (st.stdout or st.stderr).strip() else f"exit={st.returncode}")

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败（共 {len(results)} 项）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
