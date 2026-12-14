#!/usr/bin/env python3
"""工作树 secret 扫描（纯标准库，不扫 git 历史）。

只读 `git ls-files` 列出的当前工作树文件，逐行流式扫描；不访问 git 历史
对象。高置信前缀规则命中即失败；`api_key=...` 这类启发式只报 WARN。

    python3 tools/scan_secrets.py
    python3 tools/scan_secrets.py --root /path/to/repo

命中只打印「文件:行 + 规则 + 前 4 字符 + 长度」，不打印完整值。
误报写进 `tools/secrets-allowlist.txt`，每行 `rule path sha256(完整值)`。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
import time
from pathlib import Path

MAX_PRINT = 50

# (rule_id, 命中是否失败, 正则；第 1 个捕获组是完整 secret)
RULES: list[tuple[str, bool, re.Pattern[str]]] = [
    ("github_token", True,
     re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{36,})\b")),
    ("github_fine_pat", True,
     re.compile(r"\b(github_pat_[A-Za-z0-9_]{22,})\b")),
    ("aws_access_key", True,
     re.compile(r"\b(AKIA[0-9A-Z]{16})\b")),
    ("google_api_key", True,
     re.compile(r"\b(AIza[0-9A-Za-z_\-]{35})\b")),
    ("slack_token", True,
     re.compile(r"\b(xox[baprs]-[A-Za-z0-9-]{10,})\b")),
    ("private_key", True,
     re.compile(r"(-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----)")),
    ("aws_secret_key", True,
     re.compile(r"aws_secret_access_key\s*[=:]\s*[\"']?([A-Za-z0-9/+=]{40})",
                re.IGNORECASE)),
    ("bearer_token", True,
     re.compile(r"authorization:\s*bearer\s+([A-Za-z0-9._\-]{20,})",
                re.IGNORECASE)),
    # 词边界很关键：task-<uuid> 里的 sk- 前面是单词字符，不会误报。
    ("openai_key", True,
     re.compile(r"\b(sk-[A-Za-z0-9_\-]{20,})\b")),
    ("heuristic", False,
     re.compile(r"(?:api[_-]?key|secret|token|password)\s*[=:]\s*[\"']?"
                r"([A-Za-z0-9_\-./+=]{16,})", re.IGNORECASE)),
]


def mask(value: str) -> str:
    """只露前 4 个字符和长度，绝不输出完整值。"""
    return f"{value[:4]}…(len={len(value)})"


def load_allowlist(path: Path) -> set[tuple[str, str, str]]:
    allowed: set[tuple[str, str, str]] = set()
    if not path.exists():
        return allowed
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 3:
            raise SystemExit(f"{path}:{lineno}: 允许列表格式应为 "
                             f"`rule path sha256`")
        rule, rel, digest = parts
        allowed.add((rule, rel, digest.lower()))
    return allowed


def tracked_files(root: Path) -> list[str]:
    proc = subprocess.run(["git", "-C", str(root), "ls-files", "-z"],
                          capture_output=True)
    if proc.returncode != 0:
        raise SystemExit("错误：git ls-files 失败（不是 git 仓库？）")
    return [os.fsdecode(raw) for raw in proc.stdout.split(b"\0") if raw]


def scan_file(path: Path, rel: str, allowed: set[tuple[str, str, str]],
              hits: list[str], warns: list[str],
              allowlisted: list[str]) -> bool:
    """扫一个文件；返回是否被跳过。"""
    try:
        with path.open("rb") as fh:
            head = fh.read(8192)
            if b"\0" in head:
                return True
            fh.seek(0)
            for lineno, raw in enumerate(fh, 1):
                line = raw.decode("utf-8", "replace")
                for rule, must_fail, pattern in RULES:
                    m = pattern.search(line)
                    if not m:
                        continue
                    value = m.group(1)
                    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
                    entry = f"{rel}:{lineno}: {rule} masked={mask(value)}"
                    if (rule, rel, digest) in allowed:
                        allowlisted.append(entry)
                    elif must_fail:
                        hits.append(entry)
                    else:
                        warns.append(entry)
    except OSError:
        return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description="扫描当前工作树里的高置信 secret")
    ap.add_argument("--root", default=None, help="仓库根目录（默认脚本上一级）")
    args = ap.parse_args()

    root = Path(args.root).resolve() if args.root else Path(__file__).resolve().parent.parent
    allowed = load_allowlist(root / "tools" / "secrets-allowlist.txt")

    files = tracked_files(root)
    hits: list[str] = []
    warns: list[str] = []
    allowlisted: list[str] = []
    skipped = 0
    start = time.monotonic()

    for rel in files:
        if scan_file(root / rel, rel, allowed, hits, warns, allowlisted):
            skipped += 1

    cost = time.monotonic() - start
    for row in allowlisted[:MAX_PRINT]:
        print(f"ALLOW  {row}")
    for row in warns[:MAX_PRINT]:
        print(f"WARN   {row}")
    for row in hits[:MAX_PRINT]:
        print(f"SECRET {row}")
    hidden = len(allowlisted) + len(warns) + len(hits) - min(
        len(allowlisted), MAX_PRINT) - min(len(warns), MAX_PRINT) - min(len(hits), MAX_PRINT)
    if hidden > 0:
        print(f"... 其余 {hidden} 条未打印")

    print(f"\n扫描 {len(files) - skipped} 个文件（跳过 {skipped} 个二进制/不可读），"
          f"{cost:.1f}s：{len(hits)} 个 secret，{len(warns)} 个 WARN，"
          f"{len(allowlisted)} 个白名单命中")
    if hits:
        print("❌ 发现疑似 secret；确认后清理，或把哈希写进 tools/secrets-allowlist.txt",
              file=sys.stderr)
        return 1
    print("✅ 工作树未发现高置信 secret")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
