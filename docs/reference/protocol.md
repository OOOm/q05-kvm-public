# 协议参考

> 上级：[文档地图](../README.md) · 相关：[HTTP/WS 接口](http-api.md#routes) · [通道](../guide/channels.md#terminal-frame)

三条线协议的权威表：**USB vendor 包**（键鼠/灯/USB 切换）、**HID 键位映射**、**两条离屏文本协议**（终端帧、QR 载荷）。以 `q05kvm/protocol.py`、`keymap.py`、`terminal.py`、`qrxfer.py` 为准。

<a id="vendor-packet"></a>
## USB vendor 包（10 字节）

```
上位机 --EP1 OUT (0x01)--> CH582F    10 字节命令包
CH582F --EP1 IN  (0x81)--> 上位机    10 字节响应包
```

| 项 | 值 |
|---|---|
| 设备 | `VID=0x413D`、`PID=0x2107`（KVM Card Mini） |
| 端点 | OUT `0x01`、IN `0x81`，固定包长 **10 字节** |
| 布局 | `buf[0]` 命令码，`buf[1..9]` 负载（最多 9 字节） |

### 命令码

| 码 | 名称 | 负载 |
|---|---|---|
| `0x01` | 键盘报告 | `buf[2..9]` = 8 字节 HID 键盘报告 |
| `0x02` | 绝对鼠标 | `buf[2..7]` = 6 字节报告 |
| `0x03` | 读指示灯/状态 | 无 |
| `0x04` | 软复位 MCU | 无 |
| `0x05` | WS2812B 灯色 | `buf[2..4]` = R, G, B |
| `0x07` | 相对鼠标 | `buf[2..5]` = 4 字节报告 |
| `0x6F` | USB-A 切换 | `buf[2]` = 子命令 |

### 报告布局

| 报告 | 字节 | 结构 |
|---|---|---|
| 键盘 | 8 | `[0]=修饰键位图`、`[1]=保留 0`、`[2..7]=最多 6 个 Usage ID`（6KRO，不足补 0） |
| 绝对鼠标 | 6 | `[0]=按键位图`、`[1..2]=X(LE16)`、`[3..4]=Y(LE16)`、`[5]=滚轮(i8)`；X/Y 取 `0..0x7FFF`，由被控端映射到屏幕 |
| 相对鼠标 | 4 | `[0]=按键位图`、`[1]=dx`、`[2]=dy`、`[3]=滚轮`；各轴夹到 `-127..127` |

修饰键位图：`0x01` LCTRL、`0x02` LSHIFT、`0x04` LALT、`0x08` LGUI、`0x10` RCTRL、`0x20` RSHIFT、`0x40` RALT、`0x80` RGUI。
鼠标按键位图：`0x01` 左、`0x02` 右、`0x04` 中、`0x08` back、`0x10` forward。

### 应答解析

`0x03` 读指示灯（要求 ≥5 字节且 `data[0]==0x03`）：

| 字节 | 含义 |
|---|---|
| `data[2]` | bit0 NumLock、bit1 CapsLock、bit2 ScrollLock |
| `data[3]` | bit0 mcu_ready、bit1 usb1_ok、bit2 usb2_ok、bit3 kbd_active、bit4 mouse_active |
| `data[4]` | LED 自动模式（1=auto，0=manual） |

`0x6F` 状态查询（要求 ≥6 字节、`data[0]==0x6F` 且 `data[2]==3`）：`data[3]=power`、`data[4]=direction`、`data[5]=enable`。

### USB-A 切换子命令

| 子命令 | 作用 |
|---|---|
| `0` | 悬空/断电 |
| `1` | 切到上位机（Mac 能看到 U 盘） |
| `2` | 切到被控端（Windows 能看到 U 盘） |
| `3` | 查询当前路由 |

> 切换行为依赖固件的 `0x6F` 实现，**硬件行为未实测**（见 [PROVISION](../../q05-kvm/provision/PROVISION.md)）。CLI 只暴露 `usb-master`/`usb-target`/`usb-status`，没有 `usb-float`。

<a id="keymap"></a>
## 键位映射

`q05kvm/keymap.py` 把 US 布局的可打印 ASCII 与常用控制键映射到 **USB HID Usage ID（Keyboard/Keypad 页 `0x07`）**。中文/emoji 映射不了：HID 键盘上报的是物理键，没有输入法参与。

| 区段 | Usage ID |
|---|---|
| 字母 `a`–`z` | `0x04`–`0x1D`（大写 = 同码 + LSHIFT） |
| 数字 `1`–`0` | `0x1E`–`0x27` |
| 不需 Shift 的符号 `- = [ ] \ ; ' , . /` 与反引号（0x35）、空格/换行/Tab | `0x2D`–`0x38` 等 |
| 需 Shift 的符号 `! @ # $ % ^ & * ( ) _ + { } \| : " ~ < > ?` | 同基础键码 + LSHIFT |
| 具名键 | `enter/return 0x28`、`esc 0x29`、`backspace 0x2A`、`tab 0x2B`、`space 0x2C`、`capslock 0x39`、`printscreen 0x46`、`scrolllock 0x47`、`pause 0x48`、`insert 0x49`、`home 0x4A`、`pageup 0x4B`、`delete 0x4C`、`end 0x4D`、`pagedown 0x4E`、方向键 `0x4F`–`0x52`、`numlock 0x53`、`menu 0x65`、`F1`–`F12 0x3A`–`0x45` |

- `char_to_hid(ch)` → `(usage_id, needs_shift)`；不支持的字符**抛 `ValueError`**，不静默丢弃。
- `resolve_key(name)`：先查具名表，单字符再走字符表。
- `parse_combo("ctrl+alt+delete")`：`+` 分段，最后一段是主键、前面都是修饰键；只有一段且是修饰键时（如 `win`）返回 `main=0x00`，表示只按修饰键。
- 修饰键别名：`ctrl/control/lctrl`、`shift/lshift`、`alt/option`、`win/meta/cmd/super/gui`，另有 `rctrl/rshift/ralt`。
- 单次报告最多 6 个普通键（6KRO），第 7 个会被丢。

<a id="terminal-frame"></a>
## 终端帧格式

Windows 侧（`windows/kvm_repl.py`）把输出切成定长行，Mac 侧用正则解析：

```
BEGIN 7 LINES 3 FROM 1
L001|2cf24dba|hello
L002|9f86d081|world
L003|5e884898|third line
END 7
```

| 元素 | 语法约束 |
|---|---|
| 帧头 | `BEGIN <tag> LINES <行数>`；`FROM <起始行>` 可跟在后面（解析时忽略） |
| 正文行 | `L<行号1–3位> <分隔符> <8位十六进制> <分隔符> <正文≤96字符>` |
| 分隔符 | 正则容忍 OCR 把 `|` 读成 `l`/`I`/`!` |
| 校验 | 正文 `sha256[:8]`，不符进 `bad`，可用 `GET` 重传 |
| 帧尾 | `END <tag>`；出现即视为「本帧发完」 |
| 分页 | 画面里出现 `PAGE <n>` 表示还有下一页 |
| 折行 | 由 Windows 侧硬折（默认 96 字符），不依赖终端自动折行 |

十六进制容错只映射「本来就不是十六进制字符」的 `O/o`→`0`、`l/I`→`1`；`B`/`S` 是合法十六进制位，不映射（否则会把正确哈希改坏）。

Mac 侧命令（文本，走键盘输入）：`RUN <tag> <command>`、`ASK <tag> <正文>`、`GET <tag> <start> <end>`；使用方式见 [通道·终端帧](../guide/channels.md#terminal-frame)。

<a id="qr-payload"></a>
## QR 载荷格式

出站文件传输：被控端把数据渲染成二维码，Mac 用采集卡拍回来重组。

| 项 | 值 |
|---|---|
| 每块原始字节 | `400`（`CHUNK`），块大小写进清单 |
| 单帧网格 | `2×2`（`GRID`） |
| 纠错 | `ERROR_CORRECT_L` |
| 清单 | `Q5M` + 块数(5 位) + 块大小(5 位) + 总字节(8 位) + `sha256`(64 hex) |
| 数据块 | `Q5D` + 序号(5 位) + `crc32`(8 hex) + base64 正文 |

- 数据块先按 `crc32` 校验，不过就当没收到（`parse_payload` 返回 `None`）。
- 全部到齐后按清单顺序拼接，整体 `sha256` 必须匹配，否则抛错。
- 缺块可重放；`Reassembler` 维护 `have/missing`。
- 状态：🔧 计划（有离线实现与测试，无真机端到端记录）；扫描/渲染参数见 `q05kvm/qrxfer.py`，用量级约 16 KB/s（估算）。

## 相关

- [通道：终端帧与聊天哨兵](../guide/channels.md#terminal-frame)
- [HTTP/WS 接口](http-api.md#routes)
- [架构·拓扑](../architecture.md#topology)
