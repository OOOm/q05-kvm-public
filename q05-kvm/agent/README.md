# 用 Agent 通过 Q0.5 控制 Windows

刷完固件后，这台 KVM 就是一根 USB 线上的「虚拟键盘 + 虚拟摄像头」，任何程序都能直接驱动；
本目录把它包装成 agent 可调用的工具。原理与设计见 [Python 直控·为什么](../../docs/guide/agent.md#why)。

## 安装

```bash
# 在仓库根目录
cd q05-kvm/agent
python3 -m venv .venv
./.venv/bin/pip install -r requirements.lock.txt
```

安装只认 `requirements.lock.txt`（完整钉死）；重新生成 lock 的命令见
[开发·依赖](../../docs/development.md#deps)。

## 体检与三步验证

```bash
PY=./.venv/bin/python

$PY -m q05kvm.doctor      # 六段体检：依赖 → USB → 通信 → 摄像头 → OCR → 终端
$PY tests/test_offline.py # 1. 代码本身对不对（不需要硬件）
$PY -m q05kvm.cli probe   # 2. 设备在不在
$PY -m q05kvm.cli cam     # 3. 有没有画面（首次会弹摄像头权限，必须允许）
```

六段体检怎么读、真操作命令与坐标链见 [Python 直控·体检](../../docs/guide/agent.md#doctor)。

## 接到 agent

```bash
# 在 q05-kvm/agent
export Q05_BASE_URL=<OpenAI 兼容端点>
export Q05_API_KEY=<key>
export Q05_MODEL=<多模态模型>
./.venv/bin/python run_agent.py "打开记事本，输入 hello world，然后确认"
```

16 个工具与风险分级见 [Python 直控·工具](../../docs/guide/agent.md#tools)；
内置循环 / 挂框架两种接法见 [·接入](../../docs/guide/agent.md#integrate)；
审批与审计见 [·审批](../../docs/guide/agent.md#approval)。

## 三条通道（按可靠性排序）

| 通道 | 场景 | 入口 |
|---|---|---|
| **终端帧协议** | Windows 上有 CLI agent —— **首选** | [TERMINAL.md](TERMINAL.md) / `run_terminal.py` |
| 聊天窗口哨兵 | 只有 GUI agent，没有 CLI | [BRIDGE.md](BRIDGE.md) / `run_bridge.py` |
| 直接点界面 | 不需要对话，就要点按钮 | `run_agent.py` / `Toolkit` |

通道全景（含 QR 与邮件外部方案）见 [通道](../../docs/guide/channels.md#overview)；
真机六个坑与输入 bug 见 [故障排查·agent 坑](../../docs/operations/troubleshooting.md#agent-pitfalls)。
