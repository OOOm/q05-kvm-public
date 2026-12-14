#!/usr/bin/env python3
"""
kvm_repl.py —— 跑在 **Windows** 那台机器上的帧化 REPL。

它是 Mac 侧 OCR 通道的对端：把输出切成「带行号 + 带哈希」的定长行，
分页吐出来，让摄像头那一端能可靠地读回去。

用法（Windows，先装好 Python 3）：

    # 只跑裸命令
    python kvm_repl.py --wrap 96 --page 26

    # 接上你的 CLI agent（推荐）——Mac 侧就只说"问这句话"，不用知道命令行语法
    #   推荐用 JSON argv：没有 shell、没有引号规则，Windows 反斜杠原样保留
    python kvm_repl.py --agent-argv-json "[\"C:\\\\Tools\\\\workbuddy.exe\",\"-p\",\"{prompt}\"]"

    # --agent-cmd 仍可用（POSIX 引号语法）。未加引号的反斜杠会被拒绝，
    # 而不是被 shlex 悄悄吃掉（C:\\Users\\me -> C:Usersme）。
    python kvm_repl.py --agent-cmd "workbuddy -p {prompt}"

    # 可选：把每次执行记录写进文件（默认不记录——stdout 是帧协议，不能混日志）
    python kvm_repl.py --agent-cmd "..." --log-file kvm_repl.log

支持的命令：
    RUN <id> <命令>      执行 shell 命令，输出帧化打印
    ASK <id> <文本>      把文本填进 --agent-cmd 模板后执行（Mac 侧不知道语法）
    GET <id> <起> <止>    重打某帧第 起..止 行（OCR 读错了用来补）
    PING                回答 PONG（探活）
    QUIT                退出

为什么是这种格式
----------------
    L007|a1b2c3d4|这里是第 7 行的正文

- `L007`    行号：读乱了也知道缺了哪行
- `a1b2c3d4` sha256(正文)[:8]：对不上就说明这个字被 OCR 读错了，能立刻发现
- 定长折行：终端自动折行会让"一行"变"两行"，必须自己控制

Mac 侧只认这套格式，认不出来就报错重传，绝不静默拼接。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import time

CLEAR = "\x1b[2J\x1b[H"


def line_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def wrap_lines(text: str, width: int) -> list[str]:
    """按显示宽度硬折行。终端自动折行不可控，必须自己折。"""
    out: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw == "":
            out.append("")
            continue
        for i in range(0, len(raw), width):
            out.append(raw[i: i + width])
    return out


def clear_screen() -> None:
    try:
        sys.stdout.write(CLEAR)
        sys.stdout.flush()
    except Exception:
        print("\n" * 60)


PLACEHOLDER = "{prompt}"


class TemplateError(ValueError):
    """--agent-cmd / --agent-argv-json 的模板不合法。"""


def _parse_cmd_template(raw: str) -> list[str]:
    r"""把 --agent-cmd 拆成 argv（POSIX 引号语法）。

    反斜杠只在被引号包住时才安全：shlex 会把它当转义符吃掉，于是
    C:\Users\me 变成 C:Usersme —— 命令"能跑"，但跑的是另一个路径。
    这种静默改写比直接报错危险得多，所以这里比对解析前后的反斜杠数量，
    一旦变少就拒绝，并提示改用 --agent-argv-json。
    """
    try:
        argv = shlex.split(raw, posix=True)
    except ValueError as e:
        raise TemplateError(f"--agent-cmd 引号不配对: {e}") from e
    if raw.count("\\") != sum(a.count("\\") for a in argv):
        raise TemplateError(
            "--agent-cmd 里的反斜杠会被 POSIX 解析吃掉（Windows 路径会变成另一个路径）。"
            "请改用 --agent-argv-json，或把含反斜杠的参数用引号包起来。"
        )
    return argv


def _parse_argv_template(raw: str) -> list[str]:
    try:
        argv = json.loads(raw)
    except json.JSONDecodeError as e:
        raise TemplateError(f"--agent-argv-json 不是合法 JSON: {e}") from e
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
        raise TemplateError("--agent-argv-json 必须是非空的字符串数组")
    return argv


def _validate_template(argv: list[str]) -> list[str]:
    """模板里必须正好有一个 {prompt}。"""
    hits = sum(a.count(PLACEHOLDER) for a in argv)
    if hits == 0:
        raise TemplateError(f"模板里没有 {PLACEHOLDER} 占位符")
    if hits > 1:
        raise TemplateError(f"模板里 {PLACEHOLDER} 出现了 {hits} 次，只允许一次")
    return argv


def build_agent_template(cmd: str | None, argv_json: str | None) -> list[str] | None:
    """启动时把模板解析成 argv。两个参数互斥；都不给表示 ASK 关闭。"""
    if cmd and argv_json:
        raise TemplateError("--agent-cmd 和 --agent-argv-json 只能给一个")
    if argv_json:
        return _validate_template(_parse_argv_template(argv_json))
    if cmd:
        return _validate_template(_parse_cmd_template(cmd))
    return None


def resolve_exe(argv: list[str]) -> list[str]:
    """把 argv[0] 解析成绝对路径。找不到就在启动时报错，不留到第一次 ASK。"""
    exe = argv[0]
    path = shutil.which(exe) or (exe if os.path.isfile(exe) else None)
    if not path:
        raise TemplateError(f"找不到可执行文件: {exe}")
    return [path, *argv[1:]]


def render_argv(argv: list[str], payload: str) -> list[str]:
    """把 payload 填进占位元素。

    它永远只是"一个参数"：不会被 shell 重新解析，也不需要任何转义。
    """
    return [a.replace(PLACEHOLDER, payload) for a in argv]


def emit_frame(
    frame_id: int,
    lines: list[str],
    page_lines: int,
    start_no: int = 1,
    wait_key=sys.stdin.read,
) -> None:
    """打印一帧，必要时分页等待按键。"""
    total = len(lines)
    clear_screen()
    print(f"BEGIN {frame_id} LINES {total} FROM {start_no}", flush=True)

    i = 0
    page = 0
    while i < total:
        chunk = lines[i: i + page_lines]
        for offset, text in enumerate(chunk):
            n = start_no + i + offset
            print(f"L{n:03d}|{line_hash(text)}|{text}", flush=True)
        i += len(chunk)
        page += 1
        if i < total:
            print(f"PAGE {page} {i}/{total}", flush=True)
            wait_key(1)          # Mac 侧发一个回车翻页
            clear_screen()
    print(f"END {frame_id}", flush=True)


def _completed(runner, timeout: int) -> tuple[str, str]:
    """跑完一个子进程，返回 (输出, 状态)。状态只进日志，不进帧。"""
    try:
        proc = runner()
        body = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0 and not body.strip():
            body = f"ERROR: exit code {proc.returncode}"
        return body, f"rc={proc.returncode}"
    except subprocess.TimeoutExpired:
        return f"ERROR: command timed out after {timeout}s", "timeout"
    except Exception as e:  # noqa: BLE001
        return f"ERROR: {type(e).__name__}: {e}", "error"


def execute_argv(argv: list[str], timeout: int = 900) -> tuple[str, str]:
    """ASK 的执行路径：argv 直接交给操作系统，不经过任何 shell。"""
    return _completed(
        lambda: subprocess.run(
            argv,
            shell=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        ),
        timeout,
    )


def execute_shell(command: str, timeout: int = 900) -> tuple[str, str]:
    """RUN 的执行路径：运维人员自己敲的命令，保留 shell 语义。"""
    return _completed(
        lambda: subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        ),
        timeout,
    )


def log_run(path: str, kind: str, tag: int, exe: str, status: str, started: float) -> None:
    """把执行记录写进文件。默认关闭：stdout/stderr 都会显示在被 OCR 的屏幕上。"""
    if not path:
        return
    try:
        ms = int((time.monotonic() - started) * 1000)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(
                f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {kind} id={tag} "
                f"exe={exe} {status} ms={ms}\n"
            )
    except Exception:  # noqa: BLE001
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wrap", type=int, default=96, help="每行最大字符数")
    ap.add_argument("--page", type=int, default=26, help="每页行数")
    ap.add_argument(
        "--agent-cmd",
        default="",
        help="CLI agent 的命令模板（POSIX 引号语法），用 {prompt} 占位，"
             "例如：workbuddy -p {prompt}。含 Windows 反斜杠请用 --agent-argv-json",
    )
    ap.add_argument(
        "--agent-argv-json",
        default="",
        help='推荐：JSON 数组形式的 argv 模板，例如 ["C:\\\\Tools\\\\wb.exe","-p","{prompt}"]',
    )
    ap.add_argument(
        "--log-file",
        default="",
        help="把每次 RUN/ASK 的执行记录追加到这个文件（默认不记录）",
    )
    ap.add_argument("--exec-timeout", type=int, default=900, help="单条命令超时（秒）")
    args = ap.parse_args()

    try:
        agent_argv = build_agent_template(args.agent_cmd, args.agent_argv_json)
        if agent_argv is not None:
            agent_argv = resolve_exe(agent_argv)
    except TemplateError as e:
        print(f"ERROR: {e}", flush=True)
        return 2

    frames: dict[int, list[str]] = {}
    clear_screen()
    agent_state = "ASK-READY" if agent_argv else "ASK-DISABLED"
    print(
        f"KVMREPL READY wrap={args.wrap} page={args.page} {agent_state}",
        flush=True,
    )

    while True:
        try:
            line = input().strip()
        except EOFError:
            break
        if not line:
            continue

        if line == "QUIT":
            print("BYE", flush=True)
            break

        if line == "PING":
            print("PONG", flush=True)
            continue

        parts = line.split(" ", 2)
        verb = parts[0].upper()

        if verb in ("RUN", "ASK") and len(parts) >= 3:
            try:
                fid = int(parts[1])
            except ValueError:
                print("ERR id must be a number", flush=True)
                continue
            payload = parts[2]

            started = time.monotonic()
            if verb == "RUN":
                body, status = execute_shell(payload, args.exec_timeout)
                log_run(args.log_file, "run", fid, "shell", status, started)
            else:
                if not agent_argv:
                    lines = wrap_lines(
                        "ERROR: ASK not configured; restart with --agent-argv-json",
                        args.wrap,
                    )
                    frames[fid] = lines
                    emit_frame(fid, lines, args.page)
                    continue
                argv = render_argv(agent_argv, payload)
                body, status = execute_argv(argv, args.exec_timeout)
                log_run(args.log_file, "ask", fid, os.path.basename(argv[0]),
                        status, started)
            lines = wrap_lines(body.rstrip("\n") or "(no output)", args.wrap)
            frames[fid] = lines
            emit_frame(fid, lines, args.page)

        elif verb == "GET":
            p = line.split()
            if len(p) != 4:
                print("ERR GET needs: GET <id> <from> <to>", flush=True)
                continue
            fid, a, b = int(p[1]), int(p[2]), int(p[3])
            cached = frames.get(fid)
            if not cached:
                print(f"ERR no cached frame {fid}", flush=True)
                continue
            a = max(1, a)
            b = min(len(cached), b)
            emit_frame(fid, cached[a - 1: b], args.page, start_no=a)

        else:
            # 静默忽略：Mac 侧若上次半行残留，重发会造成一行垃圾输入。
            # 报错只会污染画面。真正的失败靠 Mac 侧超时发现并重试。
            continue

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
