#!/usr/bin/env python3
"""
准备"摆渡包"：把邮件 daemon 要的东西整理成一个文件夹，
拷到 U 盘上，靠 Q0.5 的 USB-A 口在图灵管两边来回切换。

关键设计：**config.properties 在 Mac 上就生成好，跟着一起摆渡**。
这样 Windows 屏幕上永远不会出现 secret、邮箱授权码——
否则 KVM 的截图和帧输出会把它们留在日志里。

用法:
    python3 stage.py --mac-config ../../mailbridge/mac/config.json --out ./bundle
    python3 stage.py --mac-config ... --out ./bundle --drive E: --target C:\\mb
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_JAR = HERE.parent.parent / "mailbridge" / "target" / "mailbridge.jar"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_config(mac: dict, allowed: str, mode: str, poll: int, timeout: int) -> str:
    """把 Mac 侧的 config.json 映射成 Windows 侧的 properties。"""
    user = mac.get("user", "")
    return "\n".join([
        "# 由 stage.py 生成，跟着 jar 一起摆渡过去",
        "# 注意：这个文件里有授权码，用完记得从 U 盘删掉",
        "",
        "# ---------- 收 ----------",
        f"imap.host={mac['imap_host']}",
        "imap.port=993",
        f"imap.user={user}",
        f"imap.pass={mac['password']}",
        "",
        "# ---------- 发 ----------",
        f"smtp.host={mac['smtp_host']}",
        f"smtp.port={mac.get('smtp_port', 465)}",
        f"smtp.user={user}",
        f"smtp.pass={mac['password']}",
        "smtp.ssl=true",
        f"from={mac.get('sender', user)}",
        f"reply.to={mac['to']}",
        "",
        "# ---------- 安全 ----------",
        f"secret={mac['secret']}",
        f"mode={mode}",
        f"allowed={allowed}",
        "",
        "# ---------- 行为 ----------",
        f"poll.seconds={poll}",
        f"timeout.seconds={timeout}",
        "max.chars=20000",
        "seen.file=seen.txt",
        "",
    ])


def typed_commands(drive: str, target: str) -> list[tuple[str, str]]:
    """KVM 那边要敲的命令，以及每一条大概会看到什么。"""
    t = target.rstrip("\\")
    return [
        (f"mkdir {t}", "新目录，可能提示已存在（无所谓）"),
        (f"copy {drive}\\mailbridge.jar {t}\\", "1 个文件已复制"),
        (f"copy {drive}\\config.properties {t}\\", "1 个文件已复制"),
        (f"cd /d {t}", "提示符变成新的路径"),
        ("java -jar mailbridge.jar selftest", "最后一行是“24 通过, 0 失败”"),
        ("start /b java -jar mailbridge.jar config.properties", "返回空行，进程在后台跑"),
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mac-config", required=True, help="Mac 侧的 config.json")
    ap.add_argument("--jar", default=str(DEFAULT_JAR))
    ap.add_argument("--out", default="./bundle")
    ap.add_argument("--drive", default="D:", help="Windows 上 U 盘的盘符")
    ap.add_argument("--target", default="C:\\mb", help="Windows 上的安装目录")
    ap.add_argument("--allowed", default="workbuddy,wb")
    ap.add_argument("--mode", default="allowlist", choices=["allowlist", "shell"])
    ap.add_argument("--poll", type=int, default=20)
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args()

    jar = Path(args.jar)
    if not jar.exists():
        raise SystemExit(f"找不到 jar: {jar}\n先在 mailbridge 目录跑 mvn package")

    with open(args.mac_config, encoding="utf-8") as fh:
        mac = json.load(fh)

    # secret 没填就生成一个，写回 Mac 侧，保证两端一致
    if not mac.get("secret") or "换" in str(mac.get("secret", "")):
        mac["secret"] = secrets.token_hex(24)
        with open(args.mac_config, "w", encoding="utf-8") as fh:
            json.dump(mac, fh, ensure_ascii=False, indent=2)
        print(f"已生成 secret 并写回 {args.mac_config}")

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    shutil.copy2(jar, out / "mailbridge.jar")
    (out / "config.properties").write_text(
        build_config(mac, args.allowed, args.mode, args.poll, args.timeout),
        encoding="utf-8",
    )
    shutil.copy2(HERE / "run.bat", out / "run.bat")

    files = ["mailbridge.jar", "config.properties", "run.bat"]
    manifest = "".join(f"{sha256(out / f)}  {f}\n" for f in files)
    (out / "MANIFEST.sha256").write_text(manifest, encoding="utf-8")

    cmds = typed_commands(args.drive, args.target)
    lines = [
        "KVM 引导流程 —— 照着敲，每行敲完对照右边的预期",
        "=" * 60,
        "",
    ]
    for i, (c, expect) in enumerate(cmds, 1):
        lines.append(f"{i}. {c}")
        lines.append(f"   预期: {expect}")
    lines.append("")
    lines.append("说明: 这个文件里没有任何密码。密码在 config.properties 里，")
    lines.append("      它跟着 jar 一起摆渡，不会出现在屏幕上。")
    (out / "TYPE-THIS.txt").write_text("\n".join(lines), encoding="utf-8")

    total = sum((out / f).stat().st_size for f in files)
    print(f"\n摆渡包已生成: {out}")
    for f in files:
        print(f"  {f:<24} {(out / f).stat().st_size:>10,} B")
    print(f"  {'合计':<24} {total:>10,} B")
    print(f"\nU 盘插在 Q0.5 的 USB-A 口上，然后:")
    print("  1. ./agent/.venv/bin/python -m q05kvm.cli usb-master   # 盘出现在 Mac")
    print(f"  2. cp {out}/* /Volumes/<你的U盘>/")
    print("  3. ./agent/.venv/bin/python -m q05kvm.cli usb-target   # 盘出现在 Windows")
    print("  4. 用 KVM 终端照着 TYPE-THIS.txt 敲")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
