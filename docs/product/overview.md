# 产品概览

> 上级：[文档地图](../README.md)

Q05 是**一台 Mac 的近场 KVM**：把一块 ¥80–128 的向日葵 Q0.5 刷上开源固件，Mac 就能像坐在它面前一样操作一台不能装任何软件的 Windows 电脑。目标机免驱、免安装，能进 BIOS、能看开机自检、能装系统；两台机器之间只有 HDMI 和 USB 线，不经过网络。

<a id="what"></a>
## 这是什么

| 项 | 说明 |
|---|---|
| 被控端 | 任意带 HDMI 输出的机器（本文按 Windows 写）；不需要装软件、不需要开远程桌面 |
| 主控端 | 一台 macOS；用浏览器页面或 Python 直接驱动 |
| 中间件 | 向日葵 Q0.5（约 ¥128）刷开源固件：一个 UVC 摄像头（画面）+ 一个厂商自定义 USB 设备（键鼠） |
| 做的事 | 把键鼠事件变成 HID 报文送进被控端，把 HDMI 画面经 UVC 采集回 Mac |
| 明确不是 | 不是远程桌面、不走网络、不是多用户方案、不替代运维权限 |

它解决的是「这台机器不让你装东西，但你必须操作它」：装系统、进 BIOS、看蓝屏、点一个只在 GUI 里出现的按钮。

谁在读这份文档：

- **日常使用者** → [浏览器控制台](../guide/web-console.md#controls)
- **Agent 开发者** → [Python 直控](../guide/agent.md#why) + [HTTP/WS 接口](../reference/http-api.md#routes)
- **维护者** → [开发与测试](../development.md#layout)

<a id="capability"></a>
## 能力与状态

状态口径：`✅ 已验证` 必须带证据类型、日期与位置；`⚠️ 未验证` 表示实现存在但只有离线证据；`🔧 计划` 表示未落地或不在本仓库。

| 能力 | 状态 |
|---|---|
| 1080p60 未压缩画面（USB3） | ✅ 已验证（真机，2026-11 起；2026-12-02 issue #29 复测 1920×1080） |
| 键鼠/组合键/中文全角/拖拽/滚轮 | ✅ 已验证（真机，2026-11-05，[remote-ops §2.6](../remote-ops.md)） |
| 板载灯 | ✅ 已验证（真机，2026-11-05，同上） |
| 无信号 → 占位帧 | ✅ 已验证（真机，2026-11，[架构·无信号](../architecture.md#no-signal)） |
| 一键截图 → 系统剪贴板 | ✅ 已验证（human-owner 手动点击/粘贴，2026-12-03，issue #29） |
| Web 控制面认证/回环 | ✅ 已验证（离线，`q05-kvm/agent/tests/test_web_auth.py`） |
| 终端帧协议 | ⚠️ 未验证（两端离线测试通过；[remote-ops](../remote-ops.md) 2026-11-05 仍列为未验证） |
| 聊天窗口哨兵 | ⚠️ 未验证（仿真 + 真 OCR，无真机记录） |
| QR 光学通道 | 🔧 计划（`q05kvm/qrxfer.py` 有离线实现与测试） |
| 邮件 / 跨机剪贴板 / 远程访问 | 🔧 计划/外部；远程访问是**非目标** |

逐项证据与未验证假设见 [硬件验收假设](../HARDWARE_ASSUMPTIONS.md)；时间线见 [路线图](../../ROADMAP.md)。

<a id="non-goals"></a>
## 不做什么

| 非目标 | 为什么 |
|---|---|
| 框选/区域截图 | 需求只到「整帧复制」，选区交互会与「点画面即转发鼠标」打架 |
| 服务端保存截图文件 | 会引入写盘路径、清理策略与路径校验；剪贴板/下载已够用 |
| Mac ↔ Windows 跨机剪贴板 | 需要被控端常驻程序，违背「目标机不装软件」的前提；外部方案见 [通道](../guide/channels.md#mail) |
| 远程访问 / 局域网 / 公网 | 只监听回环，`--host` 非回环直接拒绝；见 [安全边界](../operations/security.md#boundary) |
| 录屏、音频、多显示器 | 采集卡不提供；音频要从 HDMI 另取 |
| 多用户/账号体系 | 令牌是单进程随机值，服务面向「本机单人使用」 |
| 发版、多语言、GitHub Pages | 当前定位是个人近场工具，不是对外产品 |

<a id="hardware"></a>
## 硬件前提

| 物品 | 要求 | 不满足会怎样 |
|---|---|---|
| 向日葵 Q0.5 | 原厂固件或已刷开源固件 | 未刷机只能用向日葵官方软件 |
| HDMI 线 | 2.0 即可 | 没有画面 |
| USB-C **数据线** | 必须走数据，且接 USB3 口 | 只供电的线会枚举不到；USB2 线只能跑压缩画面 |

采集芯片本身是 USB3 的，**一根线决定档位**：USB3 下才有未压缩高帧率，USB2 会被卡在低帧率。具体实测数字与档位见 [架构·视频链路](../architecture.md#video)。

## 组成

| 层 | 内容 | 入口 |
|---|---|---|
| 硬件 | Q0.5（SL2.1s HUB + MS2131 采集 + CH582F 键鼠 + USB-A 切换） | [架构·拓扑](../architecture.md#topology) |
| 固件 | `KVM-Card-Mini-HIDpatch.hex`、`KVM-Card-Mini-bInterval1ms.hex` | [开发·固件](../development.md#firmware) |
| 驱动与工具 | `q05kvm`（pyusb + AVFoundation + Vision OCR） | [命令行](../reference/cli.md#cli) |
| 控制面 | `q05kvm.web`（HTTP/WS，单页前端） | [HTTP/WS 接口](../reference/http-api.md#routes) |

上游项目、固件来源与刷机工具出处集中写在 [q05-kvm/README.md](../../q05-kvm/README.md) 第 9 节，本页不重复。

## 相关

- [上手：从零到看见画面](../getting-started.md#prepare)
- [浏览器控制台](../guide/web-console.md#controls)
- [架构](../architecture.md#topology)
