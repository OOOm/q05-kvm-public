#!/usr/bin/env python3
"""文档链接门禁：入口/文档的相对链接、显式锚点与图片检查（Q05-DOCS-01）。

纯标准库、离线、不联网。扫描集是冻结的 22 个文件（8 个入口 + 14 篇 docs）；
`docs/missions/**`、历史/评审/playbook、`attic/**`、`sessions/**`、`.venv/**`、
`node_modules/**` 等只作为链接目标，不扫描。

规则（PACKET §2.3）：

- 先剥围栏代码块与行内代码，再找 `](target)`；只允许内联链接。
- 外链（`http(s)://`、`mailto:`）只做语法跳过，不联网；`<https://…>` 不解析。
- 站内目标必须是相对路径；`/` 开头、`file://`、`/Users/` → FAIL。
- 目标必须存在；`target.md#frag` 的 frag 只认目标文件里的显式 `<a id="frag">`，
  不接受中文标题 slug。
- 扫描文件内不得出现 `![`/`<img`；`docs/` 下不得存在图片文件。
- 失败输出 `FAIL <path>:<line> <reason>`；汇总 `checked=N broken=B missing_anchor=A`。

    python3 tools/check_docs_links.py                 # 严格：22 个文件缺一即 FAIL
    python3 tools/check_docs_links.py --allow-missing # B0：未创建的 docs 打印 SKIP
    python3 tools/check_docs_links.py --self-test     # 内置坏链夹具必须被识别

退出码：0 = 通过；1 = 有断链/缺锚点/缺文件/门禁自身失效。
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 8 个入口（PACKET §1.4）
ENTRY_FILES: list[str] = [
    "README.md",
    "q05-kvm/README.md",
    "q05-kvm/agent/README.md",
    "q05-kvm/agent/BRIDGE.md",
    "q05-kvm/agent/TERMINAL.md",
    "q05-kvm/provision/PROVISION.md",
    "q05-kvm/firmware/README-bInterval-patch.md",
    "ROADMAP.md",
]

# 14 篇主文档（含 docs/README.md）
DOC_FILES: list[str] = [
    "docs/README.md",
    "docs/product/overview.md",
    "docs/getting-started.md",
    "docs/guide/web-console.md",
    "docs/guide/agent.md",
    "docs/guide/channels.md",
    "docs/architecture.md",
    "docs/reference/protocol.md",
    "docs/reference/http-api.md",
    "docs/reference/cli.md",
    "docs/operations/troubleshooting.md",
    "docs/operations/security.md",
    "docs/development.md",
    "docs/faq.md",
]

SCAN_FILES: list[str] = ENTRY_FILES + DOC_FILES  # 22 个

# 不扫描、只作为链接目标
DENY_PATTERNS: tuple[str, ...] = (
    "docs/missions/**",
    "docs/remote-ops.md",
    "docs/HARDWARE_ASSUMPTIONS.md",
    "docs/Q05_CODE_REVIEW_*",
    "docs/*.html",
    "docs/*PLAYBOOK.html",
    "q05-kvm/attic/**",
    "sessions/**",
    "**/.venv/**",
    "**/node_modules/**",
)

IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp"})

LINK_RE = re.compile(r"\]\(\s*([^)\s]+)(?:\s+[^)]*)?\)")
REF_RE = re.compile(r"^\s*\[[^\]]+\]:\s*\S+")
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:")


def is_denied(rel: str) -> bool:
    posix = rel.replace(os.sep, "/")
    return any(fnmatch.fnmatch(posix, pat) for pat in DENY_PATTERNS)


def prepare_lines(text: str) -> list[str]:
    """剥掉围栏代码块与行内代码，行号保持对齐。"""
    out: list[str] = []
    in_fence = False
    for raw in text.splitlines():
        if FENCE_RE.match(raw):
            in_fence = not in_fence
            out.append("")
            continue
        out.append("" if in_fence else INLINE_CODE_RE.sub("", raw))
    return out


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def check_target(root: Path, rel: str, target: str,
                 allow_missing: bool = False) -> tuple[int, str, str] | None:
    """返回 (行内分类, 分类, 原因)；通过返回 None。

    分类：broken（断链/绝对路径等）、anchor（缺显式锚点）、
    pending（--allow-missing 下指向尚未创建的 docs 篇目）。
    """
    low = target.lower()
    if low.startswith(("http://", "https://", "mailto:")):
        return None
    if low.startswith("file://"):
        return (0, "broken", f"禁止 file:// 链接: {target}")
    if "/Users/" in target or "\\Users\\" in target:
        return (0, "broken", f"禁止本机绝对路径: {target}")

    path_part, _, frag = target.partition("#")
    base = (root / rel).parent
    if path_part:
        if path_part.startswith("/"):
            return (0, "broken", f"站内绝对路径必须以相对路径引用: {target}")
        if SCHEME_RE.match(path_part):
            return (0, "broken", f"不支持的外链协议: {target}")
        resolved = Path(os.path.normpath(str(base / path_part)))
    else:
        resolved = (root / rel)
    try:
        resolved_inside = resolved.relative_to(root).as_posix()
    except ValueError:
        return (0, "broken", f"链接逃出仓库范围: {target}")

    if not resolved.exists():
        # B0–B4：目标篇目还没写，先记 pending；严格模式仍按断链处理
        if allow_missing and resolved_inside in DOC_FILES:
            return (0, "pending", f"目标尚未创建（--allow-missing）: {target}")
        return (0, "broken", f"目标不存在: {target}")

    if not frag:
        return None
    if resolved.is_dir():
        return (0, "anchor", f"目录不能带锚点: {target}")
    try:
        body = read_text(resolved)
    except OSError as exc:
        return (0, "broken", f"目标不可读: {target}（{exc}）")
    pattern = r"""<a\s+[^>]*\bid\s*=\s*["']""" + re.escape(frag) + r"""["']"""
    if not re.search(pattern, body, re.IGNORECASE):
        return (0, "anchor", f'缺少显式 <a id="{frag}">（不接受标题 slug）: {target}')
    return None


def scan_file(root: Path, rel: str,
              allow_missing: bool = False) -> tuple[int, list[tuple[int, str, str]]]:
    """扫描单个文件，返回 (链接数, [(行号, 分类, 原因)])。"""
    path = root / rel
    text = read_text(path)
    fails: list[tuple[int, str, str]] = []
    lines = prepare_lines(text)

    # 剥掉围栏代码块与行内代码后再判图片：文档里用 `<img>` 举例不算图片
    for lineno, line in enumerate(lines, 1):
        if "![" in line or "<img" in line.lower():
            fails.append((lineno, "broken", "扫描文件内不得出现图片语法（![ / <img）"))
            break

    links = 0
    for lineno, line in enumerate(lines, 1):
        if REF_RE.match(line):
            fails.append((lineno, "broken", "reference-style 链接（只允许内联链接）"))
            continue
        for match in LINK_RE.finditer(line):
            links += 1
            verdict = check_target(root, rel, match.group(1).rstrip(">"), allow_missing)
            if verdict is not None:
                _line, category, reason = verdict
                fails.append((lineno, category, reason))
    return links, fails


def scan_docs_images(root: Path, fails: list[tuple[str, int, str]]) -> None:
    docs = root / "docs"
    if not docs.is_dir():
        return
    for path in sorted(docs.rglob("*")):
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
            rel = path.relative_to(root).as_posix()
            fails.append((rel, 0, "docs/ 下不得存在图片文件"))


def run_scan(root: Path, files: list[str], allow_missing: bool) -> int:
    start = time.monotonic()
    print(f"文档链接检查（{len(files)} 个文件）")
    print()

    checked = broken = anchors = missing = skipped = pending = links_total = 0
    failures: list[tuple[str, int, str]] = []
    pendings: list[tuple[str, int, str]] = []

    docs_failures: list[tuple[str, int, str]] = []
    scan_docs_images(root, docs_failures)

    for rel in files:
        if is_denied(rel):
            continue
        path = root / rel
        if not path.exists():
            # --allow-missing 只放过尚未创建的 docs 篇目；8 个入口缺一仍 FAIL
            if allow_missing and rel.startswith("docs/") and not rel.startswith("docs/missions/"):
                skipped += 1
                print(f"  SKIP  {rel}（尚未创建，--allow-missing）")
                continue
            missing += 1
            failures.append((rel, 0, "扫描文件不存在"))
            continue
        checked += 1
        links, file_fails = scan_file(root, rel, allow_missing)
        links_total += links
        file_broken = 0
        for lineno, category, reason in file_fails:
            if category == "anchor":
                anchors += 1
                failures.append((rel, lineno, reason))
            elif category == "pending":
                pending += 1
                pendings.append((rel, lineno, reason))
            else:
                broken += 1
                file_broken += 1
                failures.append((rel, lineno, reason))
        status = "FAIL" if file_broken else "ok  "
        note = f"（{links} 条链接）"
        if any(cat == "pending" for _l, cat, _r in file_fails):
            note += f"，{sum(1 for _l, cat, _r in file_fails if cat == 'pending')} 条待目标创建"
        print(f"  {status}  {rel}  {note}")

    for rel, lineno, reason in docs_failures:
        broken += 1
        failures.append((rel, lineno, reason))

    if pendings:
        print()
        for rel, lineno, reason in pendings:
            print(f"WARN {rel}:{lineno} {reason}")

    if failures:
        print()
        for rel, lineno, reason in failures:
            where = f"{rel}:{lineno}" if lineno else rel
            print(f"FAIL {where} {reason}")

    elapsed = time.monotonic() - start
    extra = ""
    if skipped:
        extra += f" skipped={skipped}"
    if pending:
        extra += f" pending={pending}"
    if missing:
        extra += f" missing={missing}"
    print()
    print(f"扫描 {len(files)} 个文件（{elapsed:.1f}s）："
          f"checked={checked} broken={broken} missing_anchor={anchors}{extra}")
    print(f"链接总数 {links_total}")
    if broken or anchors or missing:
        print(f"❌ 文档链接检查失败：{broken + anchors + missing} 处")
        return 1
    print("✅ 文档链接全部有效（含显式锚点；无图片）")
    return 0


def self_test() -> int:
    """在临时目录造夹具：坏文件链与中文 slug 锚点必须被拒绝。不写仓库。"""
    with tempfile.TemporaryDirectory(prefix="q05-docs-links-") as tmp:
        root = Path(tmp)
        (root / "ok.md").write_text(
            "# ok\n\n<a id=\"sec\"></a>\n\n## 中文标题\n", encoding="utf-8")
        (root / "scan.md").write_text(
            "# scan\n\n"
            "[有效](ok.md)\n"
            "[显式锚点](ok.md#sec)\n"
            "[坏链](missing.md)\n"
            "[中文标题锚](ok.md#中文标题)\n",
            encoding="utf-8")

        links, fails = scan_file(root, "scan.md")
        reasons = [reason for _line, _cat, reason in fails]
        found_missing = any("missing.md" in reason for reason in reasons)
        found_slug = any("中文标题" in reason for reason in reasons)
        ok = len(fails) == 2 and found_missing and found_slug

        if ok:
            print(f"self-test ok（{links} 条链接；坏文件链与中文 slug 锚点均被拒绝）")
            return 0
        print(f"self-test FAIL：期望 2 处失败（坏链 + 中文 slug），实际 {len(fails)} 处：{reasons}")
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="文档链接 / 锚点 / 图片门禁")
    parser.add_argument("--self-test", action="store_true",
                        help="跑内置坏链夹具，验证门禁本身不会永远绿")
    parser.add_argument("--allow-missing", action="store_true",
                        help="B0 用：尚未创建的 docs 篇目打印 SKIP；入口缺失仍 FAIL")
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    return run_scan(ROOT, SCAN_FILES, args.allow_missing)


if __name__ == "__main__":
    raise SystemExit(main())
