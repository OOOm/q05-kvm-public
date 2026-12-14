# 终端通道：用键盘造一条「可靠」的接口

把被控端终端当作带行号、sha256 校验、分页重传的帧协议；Windows 端 `kvm_repl.py` 负责输出。
适合「Windows 上有 CLI agent」的场景，比聊天哨兵可靠。

```bash
# 在 q05-kvm/agent
./.venv/bin/python -m q05kvm.cli shot /tmp/calib.png          # 先量坐标
./.venv/bin/python run_terminal.py --ping                     # 探活
./.venv/bin/python run_terminal.py --click 960,540 --ask "总结这份周报"
```

帧格式、Windows 端模板与调参见 [通道·终端帧](../../docs/guide/channels.md#terminal-frame)。
