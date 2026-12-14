#!/usr/bin/env python3
"""
真跑一遍 Windows 端 REPL + Mac 端解析器。

用 pty 起一个真的 `windows/kvm_repl.py`，喂命令、读它的真实输出，
再把输出丢进 `parse_screen()` 验证能不能无损还原。

    python tests/test_repl_e2e.py

这验证的是**协议两端的一致性**（行号、哈希、分页、重传），
不涉及摄像头和 OCR —— 那部分由 test_link_sim.py 覆盖。
两边都过了，整条链路就只剩硬件这一项未知。
"""

from __future__ import annotations

import json
import os
import select
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm.terminal import parse_screen, line_hash  # noqa: E402

REPL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "windows", "kvm_repl.py")


class ReplHarness:
    def __init__(self, wrap: int = 60, page: int = 100, agent_cmd: str | None = None,
                 agent_argv_json: str | None = None) -> None:
        # 用管道而不是 pty：沙箱里没有 pty 设备；input() 在管道上一样工作
        extra: list[str] = []
        if agent_cmd:
            extra += ["--agent-cmd", agent_cmd]
        if agent_argv_json:
            extra += ["--agent-argv-json", agent_argv_json]
        self.proc = subprocess.Popen(
            [sys.executable, REPL, "--wrap", str(wrap), "--page", str(page), *extra],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            bufsize=0,
        )
        self.fd = self.proc.stdout.fileno()
        self.buf = ""

    def read_until(self, needle: str, timeout: float = 8.0) -> str:
        end = time.time() + timeout
        while time.time() < end:
            if needle in self.buf:
                out, self.buf = self.buf, ""
                return out
            r, _, _ = select.select([self.fd], [], [], 0.1)
            if r:
                try:
                    chunk = os.read(self.fd, 65536)
                except OSError:
                    break
                if not chunk:
                    self.proc.wait(timeout=2)
                    break
                self.buf += chunk.decode("utf-8", "replace")
        out, self.buf = self.buf, ""
        return out

    def send(self, text: str) -> None:
        self.proc.stdin.write((text + "\n").encode())
        self.proc.stdin.flush()

    def close(self) -> None:
        try:
            self.send("QUIT")
            self.proc.wait(timeout=3)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


results: list[bool] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(cond)


def frame_of(text: str, tag: int):
    return parse_screen(text, tag)


def main() -> int:
    print("Windows REPL <-> Mac 解析器 端到端")

    # ---------- 基本帧 ----------
    h = ReplHarness(wrap=60, page=100)
    ready = h.read_until("KVMREPL READY")
    check("启动横幅", "KVMREPL READY" in ready, ready.strip().replace("\x1b", "\\e")[:60])

    h.send("PING")
    check("PING/PONG", "PONG" in h.read_until("PONG"))

    h.send("RUN 1 echo hello")
    out = h.read_until("END 1")
    pf = frame_of(out, 1)
    check("单行帧完整", pf.ok, f"lines={pf.lines} bad={pf.bad} total={pf.total}")
    check("内容正确", pf.lines.get(1) == "hello", repr(pf.lines.get(1)))

    # ---------- 多行 ----------
    h.send('RUN 2 printf "alpha\\nbeta\\ngamma\\n"')
    out = h.read_until("END 2")
    pf = frame_of(out, 2)
    check("多行帧完整", pf.ok and pf.total == 3, f"total={pf.total} {pf.lines}")
    check("行序正确",
          [pf.lines.get(i) for i in (1, 2, 3)] == ["alpha", "beta", "gamma"],
          str([pf.lines.get(i) for i in (1, 2, 3)]))

    # ---------- 长行折行 ----------
    h.send('RUN 3 printf "%s\\n" "' + "x" * 150 + '"')
    out = h.read_until("END 3")
    pf = frame_of(out, 3)
    joined = "".join(pf.lines[i] for i in sorted(pf.lines))
    check("长行折成多行", pf.ok and pf.total >= 3, f"total={pf.total}")
    check("折行不丢字符", joined == "x" * 150, f"len={len(joined)}")

    # ---------- 重传指定行 ----------
    h.send("GET 2 2 2")
    out = h.read_until("END 2")
    pf = frame_of(out, 2)
    check("GET 只回一行", pf.lines.get(2) == "beta" and len(pf.lines) == 1, str(pf.lines))

    # ---------- 分页 ----------
    h2 = ReplHarness(wrap=40, page=2)
    h2.read_until("KVMREPL READY")
    h2.send('RUN 9 printf "1\\n2\\n3\\n4\\n5\\n"')
    first = h2.read_until("PAGE 1")
    check("第一页只有 2 行", len(frame_of(first, 9).lines) == 2,
          str(frame_of(first, 9).lines))
    h2.send("")                     # 回车翻页
    second = h2.read_until("PAGE 2")
    h2.send("")
    third = h2.read_until("END 9")
    merged = {}
    for chunk in (first, second, third):
        merged.update(frame_of(chunk, 9).lines)
    check("分页拼回完整 5 行", len(merged) == 5 and merged.get(5) == "5", str(merged))

    # ---------- 哈希能抓出被改动的行 ----------
    out = "BEGIN 5 LINES 1\nL001|deadbeef|hello\nEND 5"
    pf = parse_screen(out, 5)
    check("错误哈希被标出", 1 in pf.bad and not pf.ok, str(pf.bad))

    # ---------- OCR 把 | 读成 l 或 I 也要能认 ----------
    h3_line = f"L001l{line_hash('hello')}lhello"
    pf = parse_screen("BEGIN 6 LINES 1\n" + h3_line + "\nEND 6", 6)
    check("容错分隔符 l", pf.lines.get(1) == "hello", str(pf.lines))

    h3_line = f"L001I{line_hash('hello').upper().replace('0', 'O')}Ihello"
    pf = parse_screen("BEGIN 7 LINES 1\n" + h3_line + "\nEND 7", 7)
    check("容错分隔符 I + O/0", pf.lines.get(1) == "hello", str(pf.lines))

    h.close()
    h2.close()
    h3 = None

    # ---------- ASK：Mac 侧不知道命令行语法，只发文本 ----------
    fake = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_agent.py")
    agent_cmd = f'{sys.executable} "{fake}" {{prompt}}'
    h4 = ReplHarness(wrap=80, page=50, agent_cmd=agent_cmd)
    banner = h4.read_until("KVMREPL READY")
    check("横幅标注 ASK 可用", "ASK-READY" in banner, banner.strip()[:70])

    h4.send("ASK 11 summarize the quarterly report")
    out = h4.read_until("END 11")
    pf = frame_of(out, 11)
    body = "\n".join(pf.lines[i] for i in sorted(pf.lines))
    check("ASK 帧完整", pf.ok and pf.total == 3, f"total={pf.total} {pf.lines}")
    check("ASK 透传整句（含空格）", "echo: summarize the quarterly report" in body, body[:80])
    h4.close()

    # ---------- ASK 走 JSON argv：元字符不再进 shell ----------
    argv_json = json.dumps([sys.executable, fake, "{prompt}"])
    h6 = ReplHarness(wrap=90, page=50, agent_argv_json=argv_json)
    banner = h6.read_until("KVMREPL READY")
    check("JSON argv 横幅 ASK 可用", "ASK-READY" in banner, banner.strip()[:70])

    payload = "A&B | C > D %PATH% ^ tail"
    h6.send("ASK 21 " + payload)
    out = h6.read_until("END 21")
    pf = frame_of(out, 21)
    body = "\n".join(pf.lines[i] for i in sorted(pf.lines))
    check("ASK 元字符帧完整", pf.ok, f"total={pf.total} bad={pf.bad}")
    check("ASK 元字符原样透传", f"echo: {payload}" in body, body[:100])
    check("ASK 元字符不产生额外参数", f"chars: {len(payload)}" in body,
          [v for v in pf.lines.values() if v.startswith("chars")])
    h6.close()

    # ---------- 没配 --agent-cmd 时 ASK 要明确报错，而不是静默 ----------
    h5 = ReplHarness(wrap=80, page=50)
    h5.read_until("KVMREPL READY")
    h5.send("ASK 12 hello")
    pf = frame_of(h5.read_until("END 12"), 12)
    body = " ".join(pf.lines.values())
    check("未配置 ASK 时明确报错", pf.ok and "ASK not configured" in body, body[:70])
    h5.close()

    print()
    if all(results):
        print("✅ 全部通过")
        return 0
    print(f"❌ {results.count(False)} 项失败")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
