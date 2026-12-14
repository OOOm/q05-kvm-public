#!/usr/bin/env python3
"""校验 q05-kvm 的可刷写产物：哈希、缺失、清单完整性。

    cd q05-kvm && python3 tools/verify_artifacts.py
    python3 tools/verify_artifacts.py --root /path/to/q05-kvm --quiet
    python3 tools/verify_artifacts.py --self-test

退出码：0 全部通过；1 哈希不符；2 文件缺失；3 清单问题
（格式坏、路径逃逸、重复条目、清单未覆盖的已跟踪产物、清单条目未被跟踪）。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

MANIFEST = "firmware/SHA256.txt"
LINE_RE = re.compile(r"^([0-9a-fA-F]{64})  (.+)$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_manifest(root: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """返回 ([(path, sha256)], 问题列表)。"""
    manifest = root / MANIFEST
    problems: list[str] = []
    entries: list[tuple[str, str]] = []
    if not manifest.is_file():
        return [], [f"清单不存在: {MANIFEST}"]

    seen: set[str] = set()
    for lineno, raw in enumerate(
            manifest.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.rstrip()
        if not line.strip():
            continue
        match = LINE_RE.fullmatch(line)
        if match is None:
            problems.append(f"{MANIFEST}:{lineno} 格式应为 `<sha256>  <相对路径>`")
            continue
        expected, rel = match.group(1).lower(), match.group(2)
        path = Path(rel)
        if (path.is_absolute() or rel.startswith(("/", "\\"))
                or ".." in path.parts or rel in (".", "")):
            problems.append(f"{MANIFEST}:{lineno} 路径逃逸或非法: {rel}")
            continue
        if rel in seen:
            problems.append(f"{MANIFEST}:{lineno} 重复条目: {rel}")
            continue
        seen.add(rel)
        entries.append((rel, expected))
    if not entries and not problems:
        problems.append(f"{MANIFEST} 没有任何条目")
    return entries, problems


def tracked_files(root: Path) -> set[str] | None:
    proc = subprocess.run(["git", "-C", str(root), "ls-files", "-z"],
                          capture_output=True)
    if proc.returncode != 0:
        return None
    return {os.fsdecode(raw) for raw in proc.stdout.split(b"\0") if raw}


def artifact_paths(tracked: set[str]) -> set[str]:
    """清单应该覆盖的产物：firmware/*.hex（排除 _broken/）+ tools/wchisp。"""
    out: set[str] = set()
    for rel in tracked:
        if rel.startswith("firmware/_broken/"):
            continue
        if rel.startswith("firmware/") and rel.endswith(".hex"):
            out.add(rel)
        elif rel == "tools/wchisp":
            out.add(rel)
    return out


def self_test() -> int:
    """在临时目录复现：正常 / 篡改 / 缺失 / 坏清单 / 未登记 tracked 产物。"""
    import tempfile

    failures: list[str] = []

    def run(root: Path) -> int:
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()),
             "--root", str(root), "--quiet"],
            capture_output=True, text=True,
        )
        return proc.returncode

    def case(name: str, files: dict[str, bytes], bad_manifest: bool = False,
             extra: str | None = None) -> Path:
        root = Path(td) / name
        (root / "firmware").mkdir(parents=True)
        (root / "tools").mkdir()
        for rel, data in files.items():
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        lines = [f"{hashlib.sha256(data).hexdigest()}  {rel}"
                 for rel, data in files.items()]
        if bad_manifest:
            lines.append("not-a-sha  firmware/bad.hex")
        (root / MANIFEST).write_text("\n".join(lines) + "\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        if extra:
            (root / extra).write_bytes(b"extra")
            subprocess.run(["git", "add", extra], cwd=root, check=True)
        return root

    base_files = {
        "firmware/good.hex": b"good",
        "tools/wchisp": b"tool",
    }
    with tempfile.TemporaryDirectory(prefix="q05-art-selftest-") as td:
        root = case("good", base_files)
        expect = [("good", run(root), 0)]
        (root / "firmware/good.hex").write_bytes(b"tampered")
        expect.append(("tamper", run(root), 1))
        (root / "firmware/good.hex").write_bytes(b"good")
        (root / "tools/wchisp").unlink()
        expect.append(("missing", run(root), 2))
        (root / "tools/wchisp").write_bytes(b"tool")
        bad = case("bad-manifest", base_files, bad_manifest=True)
        expect.append(("bad-manifest", run(bad), 3))
        extra = case("uncovered", base_files, extra="firmware/extra.hex")
        expect.append(("uncovered", run(extra), 3))

        for name, actual, want in expect:
            ok = actual == want
            print(f"  {'ok  ' if ok else 'FAIL'} self-test {name}: "
                  f"exit={actual} (want {want})")
            if not ok:
                failures.append(name)
    if failures:
        print(f"❌ self-test 失败: {failures}")
        return 1
    print("✅ self-test 全部通过（5 个场景）")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="校验 q05-kvm 可刷写产物")
    ap.add_argument("--root", default=None, help="q05-kvm 根目录")
    ap.add_argument("--quiet", action="store_true", help="只输出失败项")
    ap.add_argument("--self-test", action="store_true",
                    help="在临时目录跑篡改/缺失/坏清单/未登记场景")
    args = ap.parse_args()
    if args.self_test:
        return self_test()

    root = (Path(args.root).resolve() if args.root
            else Path(__file__).resolve().parent.parent)
    entries, problems = parse_manifest(root)

    rows: list[tuple[str, str, str]] = []
    missing = mismatch = 0
    manifest_paths = {rel for rel, _ in entries}

    for rel, expected in entries:
        path = root / rel
        if not path.is_file():
            rows.append((rel, "MISSING", "文件不在工作区"))
            missing += 1
            continue
        actual = sha256_file(path)
        if actual != expected:
            rows.append((rel, "MISMATCH",
                         f"期望 {expected[:12]}… 实际 {actual[:12]}…"))
            mismatch += 1
        else:
            rows.append((rel, "OK", ""))

    tracked = tracked_files(root)
    coverage: list[str] = []
    if tracked is None:
        print("[警告] 非 git 工作区，跳过清单完整性检查", file=sys.stderr)
    else:
        for rel in sorted(manifest_paths - tracked):
            coverage.append(f"{rel} 清单条目未被 git 跟踪")
        for rel in sorted(artifact_paths(tracked) - manifest_paths):
            coverage.append(f"{rel} 未登记到 {MANIFEST}")
        problems.extend(coverage)

    width = max((len(rel) for rel, _, _ in rows), default=0) + 2
    for rel, status, detail in rows:
        if args.quiet and status == "OK":
            continue
        print(f"{rel:<{width}}{status}" + (f"  {detail}" if detail else ""))
    for problem in problems:
        print(f"MANIFEST  {problem}")

    if problems:
        print(f"\n清单有 {len(problems)} 个问题", file=sys.stderr)
        return 3
    if missing:
        print(f"\n{missing} 个文件缺失", file=sys.stderr)
        return 2
    if mismatch:
        print(f"\n{mismatch} 个文件哈希不符", file=sys.stderr)
        return 1
    if not args.quiet:
        print(f"\n{len(rows)} 个产物全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
