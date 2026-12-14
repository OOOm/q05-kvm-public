# Python 直控（Agent）

> 上级：[文档地图](../README.md) · 相关：[浏览器控制台](web-console.md#controls) · [通道](channels.md#overview)

刷完开源固件后，这台 KVM 就是一根 USB 线上的「虚拟键鼠 + 虚拟摄像头」，Python 可以直接驱动，不需要浏览器。本页讲 Python 工具层怎么用；装环境见 [上手·Python](../getting-started.md#python)，装不上/报错见 [故障排查](../operations/troubleshooting.md#agent-pitfalls)。

<a id="why"></a>
## 为什么能直控

浏览器那条路做的事，本质上就是往 EP1 写**10 字节 vendor 包**。协议在 `q05kvm/protocol.py` 里已经完整复刻（对照固件 `Main.c:DevEP1_OUT_Deal`），所以用 pyusb 直接写就行：不需要浏览器、不需要界面、不需要 WebUSB 权限。报文格式见 [协议·vendor 包](../reference/protocol.md#vendor-packet)。

对 agent 来说关键的三点：

- **绝对坐标鼠标**：0–32767 映射整屏，点击是确定性的，不像相对鼠标那样累积漂移。
- **延迟是 USB 直连级**：比 IP-KVM 低一个数量级。
- **每一步都能拿到真实画面**：形成「看 → 做 → 再确认」的闭环。

<a id="doctor"></a>
## 第一步：体检

```bash
# 在 q05-kvm/agent 目录
./.venv/bin/python -m q05kvm.doctor
```

六段独立检查，每项失败都给「下一步该干什么」：

| 段 | 查什么 |
|---|---|
| 依赖 | pyusb / OpenCV / Vision 等能否 import |
| USB | 能不能枚举到 `413d:2107`；是否停在 ISP 模式（`4348:55e0`） |
| 设备通信 | 发状态查询有没有回包；被控端连接是否正常 |
| 摄像头 | 能不能打开、画面是否全黑 |
| OCR | 用合成图验证识别（含哨兵） |
| 终端通道 | 可选的终端窗口坐标检查 |

没插硬件也能跑，能先确认软件栈是好的。`--no-camera` 跳过摄像头（避免弹权限框），`--no-terminal` 跳过终端段。

<a id="verify"></a>
## 三步验证（刷机前就能做前两步）

```bash
# 在 q05-kvm/agent 目录
PY=./.venv/bin/python

$PY tests/test_offline.py          # 1. 代码本身对不对（不需要硬件）
$PY -m q05kvm.cli probe            # 2. 设备在不在
$PY -m q05kvm.cli cam              # 3. 有没有画面（第一次会弹摄像头权限）
$PY -m q05kvm.cli shot /tmp/demo.png
```

三步都过了，再试真操作：

```bash
# 在 q05-kvm/agent 目录
$PY -m q05kvm.cli click 960 540          # 点屏幕正中
$PY -m q05kvm.cli type "notepad"
$PY -m q05kvm.cli key enter
$PY -m q05kvm.cli key ctrl+alt+delete
```

注意：控制台服务（`./kvm`）开着时 vendor 设备被它独占，这里会报「接口被占用」；先 `./kvm stop`。

<a id="integrate"></a>
## 接入方式

### A. 直接跑内置循环

```bash
# 在 q05-kvm/agent 目录
export Q05_BASE_URL=https://api.openai.com/v1
export Q05_API_KEY=sk-<你的 key>
export Q05_MODEL=gpt-4o                  # 必须是多模态模型

./.venv/bin/python run_agent.py "打开记事本，输入 hello world，然后确认"
```

循环是 `observe → act → verify`：每步工具调用后自动附一张新截图，模型不需要额外调 `screenshot`。7 个环境变量见 [命令行·环境变量](../reference/cli.md#env)。

### B. 挂到你自己的框架

```python
from q05kvm import KVM, Screen, Toolkit, tool_specs

with KVM(screen_size=(1920, 1080)) as kvm, Screen(index=0) as screen:
    kit = Toolkit(kvm, screen, outdir="./shots")

    tools = tool_specs()                     # OpenAI/DeepSeek 格式，共 16 个
    result = kit.call("click", {"x": 640, "y": 360})
    shot_path = result["shot"]["path"]       # 动作后自动截的图
```

`tool_specs()` 返回标准 function-calling 数组，直接塞进任何支持 tool calling 的框架。

<a id="text-tools"></a>
## 用文字而不是坐标

五个「看」的原语，**优先用它们，而不是让模型估坐标**：

| 工具 | 作用 |
|---|---|
| `read_text` | 把画面读成文字（只读） |
| `find_text` | 找一段文字在哪，返回像素位置 |
| `wait_text` | 等它出现（加载、弹窗、报错） |
| `click_text` | 找到 → 点中心 → 可选验证结果 |
| `assert_text` | 断言它应当在，不在就算失败 |

```python
kit.call("click_text", {"text": "保存", "verify": "保存成功"})
```

背后是 `q05kvm/vision.py`：用**帧差**决定什么时候该 OCR，用 **ROI** 决定 OCR 哪一块，而不是每次整屏识别（本机实测：帧差约 6.8ms、ROI 约 166ms、整屏约 806ms，2026-11 数据，随机器变化）。

<a id="tools"></a>
## 16 个工具与风险分级

`Toolkit` 只认显式注册表；未知工具直接抛 `UnknownTool`。风险分级决定要不要人工审批：

| 风险 | 数量 | 工具 |
|---|---|---|
| `read` | 7 | `screenshot`、`status`、`read_text`、`find_text`、`wait_text`、`assert_text`、`wait` |
| `input` | 2 | `move`、`scroll` |
| `dangerous` | 7 | `click`、`double_click`、`right_click`、`drag`、`click_text`、`type_text`、`key` |

其它行为：

- 动作类工具默认在**执行后自动截一张图**（`auto_screenshot=True`），并 `sleep 0.12s` 等画面更新。
- 截图默认缩到 **1280 宽**再给模型，`click` 收到的是「模型看到的图」里的坐标，`Toolkit._pt()` 自动换算回原生分辨率；返回值里带 `clicked_at_native`（换算后的原生坐标），`scale` 在附带的 `shot` 里，方便排查。
- 文字类结果会把屏幕文本脱敏成 `{len, h}` 再进审计。

<a id="approval"></a>
## 审批与审计

详细策略见 [安全·审批](../operations/security.md#approval)，这里只说调用时看到什么：

- `dangerous` 工具默认走 `TTYApprover`：终端里弹 `[审批] … [y/N]`，120s 超时；`n`、EOF、超时一律拒绝，返回 `{"ok": false, "error": "approval_denied"}`。
- CI、管道、`Q05_NONINTERACTIVE=1` 时换 `NonInteractiveApprover`，**恒拒绝**危险动作。
- 批准绑定「工具名 + 参数摘要」，单次消费、带 TTL；同一参数不会二次生效。
- 审计写 `./logs/agent-audit.jsonl`（`Q05_AUDIT_LOG` 可改），目录 0700、文件 0600，每条 flush + fsync。
- 被拒时**不要用相同参数重试**：先向人说明需要人工确认，或改用只读工具确认界面。

> ⚠️ 未验证：TTY 审批在真实被控端（真实终端、真实人工）的可用性只有离线证据，见 [假设 A9-1](../HARDWARE_ASSUMPTIONS.md)。

## 坐标链与边界

被控端输出分辨率 = 采集分辨率 = `KVM(screen_size=...)` 喂的值，三者不一致点击就会系统性偏移。文字输入只支持 US 布局 ASCII，不支持的字符直接抛 `ValueError`；中文需要外部剪贴板方案（🔧 计划/外部，见 [通道·邮件](channels.md#mail)）。

## 相关

- [通道：终端帧与聊天哨兵](channels.md#terminal-frame)
- [安全：审批与审计](../operations/security.md#approval)
- [故障排查：Python 直控的坑](../operations/troubleshooting.md#agent-pitfalls)
