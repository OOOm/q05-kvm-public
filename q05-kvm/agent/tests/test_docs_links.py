#!/usr/bin/env python3
"""JS 语法门禁 + 归档前端不再被当成支持路径（#4 的验收测试）。

- 仓库里所有被跟踪的 .js 都要能过 `node --check`（包括 attic 里的归档）；
- 主 README 只能把旧 WebUSB 客户端描述成归档/不支持，不能再给"快速开始"；
- 除 attic 自身外，没有文档把 `webclient/js/...` 当可用路径引用。

    python tests/test_docs_links.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))   # 仓库根

results: list[bool] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(cond)


def tracked() -> list[str]:
    out = subprocess.run(["git", "-C", ROOT, "ls-files"],
                         capture_output=True, text=True, check=True).stdout
    return [p for p in out.splitlines() if p]


def main() -> int:
    print("JS 门禁与文档链接")

    files = tracked()
    js = [f for f in files if f.endswith(".js")]
    node = shutil.which("node")
    if node is None:
        check("node 可用（缺失时跳过语法检查）", True, "node not found")
    else:
        bad = []
        for f in js:
            proc = subprocess.run([node, "--check", os.path.join(ROOT, f)],
                                  capture_output=True, text=True)
            if proc.returncode != 0:
                bad.append(f)
        check("所有跟踪的 .js 通过 node --check", not bad, f"{len(js)} 个文件, 失败 {bad}")
        check("归档 JS 也在门禁里",
              not any(f.startswith("q05-kvm/attic/") and f.endswith(".js") for f in bad),
              "attic 缺省不排除")

    readme = os.path.join(ROOT, "q05-kvm", "README.md")
    text = open(readme, encoding="utf-8").read()
    check("主 README 指向 attic 归档说明", "attic/webclient-webusb" in text)
    bad_lines = [ln for ln in text.splitlines()
                 if "webclient" in ln and "attic" not in ln]
    check("主 README 不再给旧客户端的快速开始", not bad_lines, str(bad_lines[:2]))
    check("主 README 不再出现本机绝对路径", "/Users/" not in text and "Desktop/siu" not in text)

    archive_readme = os.path.join(ROOT, "q05-kvm", "attic", "webclient-webusb", "README.md")
    atext = open(archive_readme, encoding="utf-8").read()
    check("归档 README 标明不支持", "不支持" in atext and "node --check" in atext)

    offenders = []
    for f in files:
        if not (f.endswith(".md") or f.endswith(".html")):
            continue
        if f.startswith("q05-kvm/attic/"):
            continue
        body = open(os.path.join(ROOT, f), encoding="utf-8", errors="replace").read()
        for line in body.splitlines():
            if "webclient/js/" in line and "attic" not in line:
                offenders.append(f)
                break
    check("没有文档把 webclient/js 当可用路径", not offenders, str(offenders[:3]))

    # ---- 文档链接门禁（Q05-DOCS-01 / PACKET §2.3）----
    # strict-only：22 个文件必须齐全、0 断链、0 缺锚点；self-test 防「空门禁」。
    gate = os.path.join(ROOT, "tools", "check_docs_links.py")
    scan = subprocess.run([sys.executable, gate],
                          capture_output=True, text=True, timeout=120)
    self_test = subprocess.run([sys.executable, gate, "--self-test"],
                               capture_output=True, text=True, timeout=120)
    check("文档链接门禁（严格扫描 + self-test）",
          scan.returncode == 0 and self_test.returncode == 0,
          f"scan={scan.returncode} self-test={self_test.returncode}")

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败（共 {len(results)} 项）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())