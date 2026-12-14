#!/usr/bin/env python3
"""--agent-cmd / --agent-argv-json 的解析与执行边界（#2 的验收测试）。

覆盖：
  * 元字符（& | > ^ % 引号 换行）永远只是**一个 argv 参数**，不进 shell；
  * Windows 反斜杠不会被 shlex 静默吃掉，改不成别的路径；
  * 占位符规则（必须有且只有一个 {prompt}）；
  * 可执行文件在启动时解析，找不到直接失败；
  * RUN 仍然走 shell（运维通道），ASK 不再走。

    python tests/test_repl_argv.py
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "windows"))

from kvm_repl import (  # noqa: E402
    TemplateError,
    build_agent_template,
    execute_argv,
    execute_shell,
    render_argv,
    resolve_exe,
)

BS = chr(92)          # 反斜杠：用 chr() 写，免得测试文件自己被转义规则缠住
results: list[bool] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(cond)


def rejected(fn, needle: str = "") -> bool:
    try:
        fn()
    except TemplateError as e:
        return needle in str(e)
    return False


def main() -> int:
    print("REPL argv 模板解析")

    # ---------- 基本解析 ----------
    argv = build_agent_template("workbuddy -p {prompt}", None)
    check("普通模板拆成 argv", argv == ["workbuddy", "-p", "{prompt}"], str(argv))

    # ---------- 元字符：永远只是一个参数 ----------
    nasty = ["A&B", "A|B", "A>out.txt", "A ^ B", "%PATH%", 'say "hi"', "line1\nline2"]
    ok_all = True
    for payload in nasty:
        rendered = render_argv(["agent", "-p", "{prompt}"], payload)
        if len(rendered) != 3 or rendered[2] != payload:
            ok_all = False
            print(f"    ! {payload!r} -> {rendered!r}")
    check("元字符原样留在同一个参数里", ok_all, f"{len(nasty)} 个样本")

    # ---------- 反斜杠：不许被静默吃掉 ----------
    unquoted = "C:" + BS + "Users" + BS + "me" + BS + "wb.exe -p {prompt}"
    check("未加引号的 Windows 路径被拒绝",
          rejected(lambda: build_agent_template(unquoted, None), "反斜杠"),
          unquoted)

    quoted = '"C:' + BS + "Program Files" + BS + 'x.exe" -p {prompt}'
    parsed = build_agent_template(quoted, None)
    expect0 = "C:" + BS + "Program Files" + BS + "x.exe"
    check("引号里的反斜杠原样保留", parsed is not None and parsed[0] == expect0,
          repr(parsed[0] if parsed else None))

    argv_json = json.dumps(["C:" + BS + "Tools" + BS + "wb.exe", "-p", "{prompt}"])
    parsed = build_agent_template(None, argv_json)
    check("JSON argv 保留 Windows 路径",
          parsed is not None and parsed[0] == "C:" + BS + "Tools" + BS + "wb.exe",
          repr(parsed[0] if parsed else None))

    # ---------- 占位符规则 ----------
    check("没有占位符要报错", rejected(lambda: build_agent_template("wb -p", None), "占位"))
    check("两个占位符要报错",
          rejected(lambda: build_agent_template("wb {prompt} {prompt}", None), "2 次"))
    check("两个模板参数互斥",
          rejected(lambda: build_agent_template("wb {prompt}", "[]"), "只能给一个"))
    check("空 JSON 数组要报错",
          rejected(lambda: build_agent_template(None, "[]"), "非空"))
    check("JSON 不是数组要报错",
          rejected(lambda: build_agent_template(None, '"x"'), "非空"))

    # ---------- 可执行文件解析 ----------
    check("找不到的 exe 启动即失败",
          rejected(lambda: resolve_exe(["definitely-not-a-real-binary-xyz", "-p", "{prompt}"]),
                  "找不到可执行文件"))
    resolved = resolve_exe([sys.executable, "-c", "pass"])
    check("找到的 exe 变成绝对路径", os.path.isabs(resolved[0]), resolved[0])

    # ---------- 真跑：ASK 路径不经过 shell ----------
    body, status = execute_argv(
        [sys.executable, "-c", "import sys;print(sys.argv[1])", "A&B"], 30)
    check("argv 执行不做 shell 解释", body.strip() == "A&B" and status == "rc=0",
          repr(body.strip()))

    body, status = execute_argv(
        [sys.executable, "-c", "import sys;print('|'.join(sys.argv[1:]))", "a|b", "c>d"], 30)
    check("元字符不产生额外参数", body.strip() == "a|b|c>d", repr(body.strip()))

    # ---------- RUN 仍然走 shell ----------
    body, status = execute_shell("echo shell-ok", 30)
    check("RUN 保留 shell 语义", "shell-ok" in body and status == "rc=0", repr(body.strip()))

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败（共 {len(results)} 项）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())