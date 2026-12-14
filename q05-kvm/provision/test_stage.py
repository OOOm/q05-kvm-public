#!/usr/bin/env python3
"""stage.py 的测试：包能不能生成、校验和对不对、密码有没有泄漏到屏幕上。"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
results: list[bool] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(cond)


def sha256(p: str) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for c in iter(lambda: fh.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def main() -> int:
    tmp = tempfile.mkdtemp()
    mac_cfg = os.path.join(tmp, "config.json")
    SECRET_PW = "AUTHCODE-LEAK-CANARY"
    with open(mac_cfg, "w", encoding="utf-8") as fh:
        json.dump({
            "smtp_host": "smtp.qq.com", "smtp_port": 465,
            "imap_host": "imap.qq.com", "user": "me@qq.com",
            "password": SECRET_PW, "to": "win@example.com", "sender": "me@qq.com",
        }, fh)

    jar = os.path.join(tmp, "mailbridge.jar")
    with open(jar, "wb") as fh:
        fh.write(b"PK\x03\x04fake-jar" + b"x" * 5000)

    out = os.path.join(tmp, "bundle")
    proc = subprocess.run(
        [sys.executable, os.path.join(HERE, "stage.py"),
         "--mac-config", mac_cfg, "--jar", jar, "--out", out,
         "--drive", "E:", "--target", "C:\\mb"],
        capture_output=True, text=True,
    )
    check("脚本正常退出", proc.returncode == 0, proc.stderr[:120])

    for f in ("mailbridge.jar", "config.properties", "run.bat",
              "MANIFEST.sha256", "TYPE-THIS.txt"):
        check(f"生成 {f}", os.path.exists(os.path.join(out, f)))

    # 校验和
    manifest = {}
    with open(os.path.join(out, "MANIFEST.sha256"), encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                h, name = line.split(None, 1)
                manifest[name.strip()] = h
    for name in ("mailbridge.jar", "config.properties", "run.bat"):
        check(f"校验和正确 {name}",
              manifest.get(name) == sha256(os.path.join(out, name)),
              manifest.get(name, "")[:12])

    # 密码绝不能出现在要被人敲/被屏摄的那个文件里
    typed = open(os.path.join(out, "TYPE-THIS.txt"), encoding="utf-8").read()
    check("TYPE-THIS 里没有授权码", SECRET_PW not in typed)
    check("TYPE-THIS 里没有 secret=", "secret=" not in typed)

    # 但配置文件里必须有（要摆渡过去）
    cfg = open(os.path.join(out, "config.properties"), encoding="utf-8").read()
    check("config 里有授权码", SECRET_PW in cfg)
    check("config 里有 secret", "secret=" in cfg)
    check("config 里有白名单", "allowed=workbuddy" in cfg)

    # secret 自动生成并写回 Mac 侧，保证两端一致
    mac = json.load(open(mac_cfg, encoding="utf-8"))
    secret = mac.get("secret", "")
    check("secret 已自动生成", len(secret) >= 32, str(len(secret)))
    check("两端 secret 一致", f"secret={secret}" in cfg)

    # 第二次跑必须复用同一个 secret，不能每跑一次就换
    subprocess.run(
        [sys.executable, os.path.join(HERE, "stage.py"),
         "--mac-config", mac_cfg, "--jar", jar, "--out", out],
        capture_output=True, text=True,
    )
    mac2 = json.load(open(mac_cfg, encoding="utf-8"))
    check("重跑不换 secret", mac2.get("secret") == secret)

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
