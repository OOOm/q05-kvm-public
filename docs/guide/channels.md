# 通道：终端帧、聊天哨兵、QR、邮件

> 上级：[文档地图](../README.md) · 相关：[Python 直控](agent.md#integrate) · [协议·终端帧](../reference/protocol.md#terminal-frame)

除了「看画面 + 点鼠标」，还有几条不依赖屏幕像素的通道。**终端帧与聊天哨兵两条在本仓库有完整实现；QR 只有离线实现、未真机验证；邮件属外部/计划**。

<a id="overview"></a>
## 总览（按可靠性排序）

| 通道 | 前提 | 定位 | 状态 |
|---|---|---|---|
| [终端帧协议](#terminal-frame) | 被控端能跑 PowerShell/Python，且有 CLI agent | **首选**：逐行追加、带行号与哈希、能只重传出错的行 | ⚠️ 未验证（两端离线测试通过，无真机记录） |
| [聊天窗口哨兵](#chat-sentinel) | 只有 GUI agent，没有 CLI | 把聊天窗口当慢速文本串口 | ⚠️ 未验证（仿真 + 真 OCR，无真机记录） |
| 直接点界面 | 无 | 不需要对话，就要点按钮 → `Toolkit` | ✅ 底层的控制台输入链路已真机验证（`Toolkit` 复用它，未单独做真机验证） |
| [QR 光学通道](#qr) | 被控端能渲染二维码 | 出站低速数据，参数见协议 | 🔧 计划（离线实现，无真机） |
| [邮件](#mail) | 被控端能装外部 daemon | 文本为主、能传文件 | 🔧 计划/外部（不在本仓库） |

终端帧与聊天哨兵共用 `KVM`（写 HID）+ `Screen`（读 UVC）+ `ocr`（Vision）；QR 用 `Screen` + 二维码检测器（`cv2.QRCodeDetector`），**不走 OCR**。

<a id="terminal-frame"></a>
## 终端帧协议

聊天窗口是自由排版，终端是**逐行追加**的——所以终端上可以做真正的帧协议。

### 帧格式

```
BEGIN 7 LINES 3 FROM 1
L001|2cf24dba|hello
L002|9f86d081|world
L003|5e884898|third line
END 7
```

- `L001` 行号，`2cf24dba` 是 `sha256(正文)[:8]`，对不上就说明这个字被 OCR 读错了。
- 正文由 Windows 侧**硬折行**（默认 96 字符），不依赖终端自动折行。
- 解析时对 OCR 常见误读做了容错：`|` 可被读成 `l`/`I`/`!`；十六进制里的 `O/o`→`0`、`l/I`→`1`（`B`/`S` 是合法十六进制位，**不能**映射，否则会把正确哈希改坏）。

完整语法与正则见 [协议·终端帧](../reference/protocol.md#terminal-frame)。

### 两端

| 端 | 组件 | 职责 |
|---|---|---|
| Mac | `q05kvm.terminal.TerminalLink` | 抢焦点、打字、回车、OCR 解析、`GET` 补行 |
| Windows | `windows/kvm_repl.py` | 执行命令、切帧、只重传请求的行 |

Mac 侧发出的命令：

| 命令 | 含义 |
|---|---|
| `RUN <tag> <command>` | 执行一条命令 |
| `ASK <tag> <正文>` | 交给 Windows 侧的 CLI agent（模板在 Windows 侧配） |
| `GET <tag> <start> <end>` | 只重传该帧的第 start–end 行 |

Windows 侧启动示例：

```powershell
# 在被控端 Windows
python kvm_repl.py --wrap 96 --page 26 --agent-argv-json '["C:\\Tools\\workbuddy.exe","-p","{prompt}"]'
```

- `--agent-argv-json`（推荐）：直接给 argv 数组，没有 shell、没有引号规则，Windows 路径与带空格参数原样保留。
- `--agent-cmd`：按 POSIX 引号拆分，**未加引号的反斜杠会被拒绝**（`C:\Users\me` 曾被 shlex 悄悄吃掉）。
- 两个模板参数只能给一个，且必须正好含一个 `{prompt}`。ASK 不经过任何 shell。
- 看到 `KVMREPL READY wrap=96 page=26 ASK-READY` 才算就绪；`ASK-DISABLED` 说明没配模板。
- CLI 必须能「跑完就退出」（`-p`/`--oneshot` 这类参数）。交互式 REPL 的提示符/分页/彩色输出会把帧协议搞崩。

### 带宽现实

| 动作 | 耗时 |
|---|---|
| 打字 | 约 8ms/字符，120 字符的命令约 2–3 秒 |
| OCR 整屏一帧 | 约 200–400ms |
| 一次命令往返 | 约 2–6 秒（不含命令本身执行时间） |

适合「发一个任务、等它算完、拿回结果」，不适合高频小交互。想提吞吐就把 `--page` 调大、少分页。

### 为什么不怕 OCR 读错

每行有行号 + 哈希：读不出的行进 `bad`，用 `GET` 只重传那几行，不用整段重来。这是聊天窗口做不到的。

<a id="chat-sentinel"></a>
## 聊天窗口哨兵

目标端只是个 GUI agent、没有 CLI 时用：把屏幕当一条**慢速文本串口**——键盘打字进去、OCR 读出来。带宽几十字符/秒，但语义带宽很高（对面是会读自然语言的 agent）。

### 哨兵协议

```
KVMREQ7  把这份周报总结成三点  At the end, output exactly one line: KVMDONE7
```

- Mac 侧等到 `KVMDONE7` 出现、**且连续两帧画面稳定**，才认为回答结束（区分「打完了」和「还在一个字一个字蹦」）。
- 请求正文里天然带着一次 `KVMDONE7`（你打出去的那句），所以判定完成默认要求出现**两次**（`--done-min-count 2`）；目标端 UI 不显示自己发的消息时设成 1。
- 匹配前把标点和空白全部抹掉再比（canonicalize），OCR 多塞个逗号也不影响。

### 三个踩出来的坑

1. **哨兵不能用 `<<< >>>`**：真 OCR 会把 `<<<REQ7` 读成 `<<KREQ7`、`>>>` 读成 `>»>`。哨兵必须是纯大写字母 + 数字。
2. **请求正文里天然带一次哨兵**：见上，判定要计数。
3. **换行 = 发送**：聊天框里 `\n` 就是回车，会把一句请求拆成好几条；`ask()` 已强制压平。

### 用法

```bash
# 在 q05-kvm/agent 目录
./.venv/bin/python -m q05kvm.cli shot /tmp/calib.png      # 先量坐标（原生分辨率，别用缩略图）
./.venv/bin/python run_bridge.py --input 960,1040 --ping  # 探活：看到 pong 说明链路通
./.venv/bin/python run_bridge.py --input 960,1040 --transcript 0,100,1920,900 "把周报总结成三点"
```

`--input` 是输入框中心点，`--transcript` 是聊天记录区（可选，能大幅提速）。参数见 [命令行·脚本](../reference/cli.md#scripts)。

> **安全提醒**：对面 agent 说的话是**不可信输入**。如果 Mac 侧会照着它的输出执行动作（shell、文件操作），等于把两个 agent 串成信任链；至少要加人工确认或白名单。

<a id="qr"></a>
## QR 光学通道（计划）

只出站：被控端把数据渲染成二维码画面，Mac 侧用 `Screen` 抓帧、`cv2.QRCodeDetector` 解码，按清单顺序重组并校验；缺块可重放。

- 状态：🔧 计划——`q05kvm/qrxfer.py` 有离线实现与测试，但**没有真机端到端记录**。
- 载荷格式、分块大小、网格与纠错级别见 [协议·QR](../reference/protocol.md#qr-payload)，本页不重复数字。

<a id="mail"></a>
## 邮件通道（外部/计划）

`docs/remote-ops.md` 描述的第二条通路（邮件命令执行器、`mailbridge/`、`mailbridge-lite/`、`remote-hub/`）**不在本仓库**：本仓库只有 KVM 侧的摆渡工具（`q05-kvm/provision/stage.py` 等）。

- 状态：🔧 计划/外部。本仓库内没有任何可执行的 `mailbridge` 命令，也无法用仓库内代码复现它。
- 定位（来自外部项目自述）：文本为主的可靠管道，能传文件；进不了 BIOS，需要目标机能装外部程序。
- 部署单在 [PROVISION.md](../../q05-kvm/provision/PROVISION.md)；全景与风险判断在 [远端操控总纲](../remote-ops.md) 第 7 节。
- Windows 剪贴板桥也属于外部方案（同文件第 2.4 节），本仓库不提供跨机剪贴板能力。

## 相关

- [协议：终端帧与 QR](../reference/protocol.md#terminal-frame)
- [命令行：脚本与参数](../reference/cli.md#scripts)
- [Python 直控](agent.md#integrate)
