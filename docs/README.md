# 文档地图

> 上级：[仓库 README](../README.md)

`docs/` 是本项目**唯一的主文档集**。根 `README.md`、`q05-kvm/README.md`、`q05-kvm/agent/README.md` 等只保留「最短可执行路径 + 深度链接」，正文都在这 14 篇里。

## 怎么读

| 你是 | 从这里开始 | 终点 |
|---|---|---|
| **新用户**（刚买/打算买） | [产品概览](product/overview.md#what) | → [上手](getting-started.md#prepare) → [控制台](guide/web-console.md#controls) → [FAQ](faq.md) |
| **日常使用者**（已经能用） | [控制台](guide/web-console.md#controls) | → [故障排查](operations/troubleshooting.md) → [FAQ](faq.md) |
| **Agent 开发者** | [架构](architecture.md#topology) | → [Python 直控](guide/agent.md#why) → [HTTP/WS 接口](reference/http-api.md#routes) → [开发](development.md#layout) |
| **维护者**（改代码/修 CI） | [开发](development.md#layout) | → [架构](architecture.md#topology) → [命令行](reference/cli.md#kvm) → [安全](operations/security.md#boundary) |
| **安全/运维** | [安全边界](operations/security.md#boundary) | → [故障排查](operations/troubleshooting.md#auth) → [架构·认证](architecture.md#auth) → [硬件验收假设](HARDWARE_ASSUMPTIONS.md) |

每篇顶部都有一行回程面包屑，底部有 `## 相关`，可以随时跳回本页。

## 文档清单

| # | 文档 | 一句话 | 状态 |
|---|---|---|---|
| 1 | [产品概览](product/overview.md#what) | 是什么、给谁、能做什么、明确不做什么 | 稳定 |
| 2 | [上手](getting-started.md#prepare) | 从零到第一次看见画面：买、接线、刷机、跑起来 | 稳定 |
| 3 | [浏览器控制台](guide/web-console.md#controls) | 每个控件干什么，含截图与状态栏文案 | 稳定 |
| 4 | [Python 直控](guide/agent.md#why) | venv、体检、16 个工具、审批、坐标链 | 稳定 |
| 5 | [通道](guide/channels.md#overview) | 终端帧、聊天哨兵、QR、邮件（外部） | 稳定 |
| 6 | [架构](architecture.md#topology) | 硬件拓扑、视频/输入链路、控制面、认证、无信号 | 稳定 |
| 7 | [协议参考](reference/protocol.md#vendor-packet) | 10 字节 vendor 包、键位映射、终端帧、QR 载荷 | 稳定 |
| 8 | [HTTP/WS 接口](reference/http-api.md#routes) | 8 条路由、参数、状态码、`/input` 的 13 种 kind | 稳定 |
| 9 | [命令行参考](reference/cli.md#kvm) | `./kvm` 入口、`q05kvm.cli`、脚本、14 个环境变量 | 稳定 |
| 10 | [故障排查](operations/troubleshooting.md#no-signal) | 症状 → 原因 → 动作 | 稳定 |
| 11 | [安全边界](operations/security.md#boundary) | 信任边界、令牌、审批、PII、密钥扫描 | 稳定 |
| 12 | [开发与测试](development.md#layout) | 仓库结构、依赖、测试/CI、产物校验、固件、贡献 | 稳定 |
| 13 | [常见问题](faq.md) | 20 个短答 | 稳定 |
| 14 | 本页 | 文档地图与规范 | 稳定 |

> 状态只有三档：`稳定`（可引用）、`初稿`（内容不全）、`计划`（尚未创建）。合并终态要求 14 篇全 `稳定`，证据是 Review 的 APPROVE。

## 术语

| 词 | 含义 |
|---|---|
| 采集框 | 页面上显示被控端画面的区域（`#stage`），不含工具栏 |
| 被控端 | 被操作的那台机器（通常是 Windows） |
| 主控端 | 你面前的这台 Mac |
| 控制台 | 浏览器里的那一页（`web_console.html` + `q05kvm.web`） |
| 原始模式（YUY2） | 不编码、直接传 YUY2 字节、浏览器用 WebGL 解码的通路 |
| JPEG 通道（MJPEG） | 服务端编码 JPEG 后以 multipart 流推送的备用通路 |
| 放大（FSR） | 页面上的 GPU 放大 + 锐化档位，只影响显示，不影响取帧 |
| 1:1 显示 | 按设备像素逐像素显示，不做缩放 |
| 占位帧 | 无信号时替换彩条的提示画面（文字「无信号」） |
| 无信号 | 被控端关机或 HDMI 未接，采集芯片输出彩条的状态 |
| 截图 | 把采集框当前帧以无损 PNG 复制进系统剪贴板（或回退下载） |
| 回环地址 | `127.0.0.1` / `localhost` / `::1`；服务只接受这些 Host |
| 令牌 | 进程内随机生成的控制令牌，经 HttpOnly Cookie 下发 |
| 哨兵 | 聊天窗口通道里用于判定「回答结束」的唯一标记（`KVMREQ<n>`/`KVMDONE<n>`） |
| 帧协议 | 终端通道的 `BEGIN … LINES …` / `L###|hash|正文` / `END` 格式 |
| 审批 | 危险工具执行前的人工确认（TTY `y/N`，非交互恒拒绝） |
| 摆渡 | 通过 Q0.5 的 USB-A 口在 Mac 与被控端之间手动转移文件 |
| 会话日志 | `sessions/` 下的完整对话记录（敏感材料） |
| 近场 KVM | 本项目的定位：同一张桌子上、不经过网络的 KVM |

## 历史与证据（只链接，不改写）

这些是时间点产物，内容按当时状态保留；有冲突时以本页正文与代码为准。

| 文档 | 是什么 |
|---|---|
| [remote-ops.md](remote-ops.md) | 远端操控总纲（含外部 `mailbridge/`、`remote-hub/` 的规划，不在本仓库） |
| [HARDWARE_ASSUMPTIONS.md](HARDWARE_ASSUMPTIONS.md) | 硬件验收假设清单（A6–A9 等未验证项） |
| [Q05_CODE_REVIEW_2026-12-01.md](Q05_CODE_REVIEW_2026-12-01.md) | 2026-12-01 代码评审报告 |
| [GIT_NATIVE_AGENT_TEAM_PLAYBOOK.html](GIT_NATIVE_AGENT_TEAM_PLAYBOOK.html) | 多 agent 协作 playbook |
| [Q05_CODE_EVOLUTION_PLAYBOOK.html](Q05_CODE_EVOLUTION_PLAYBOOK.html) | 代码演进 playbook |
| [q05-kvm/RECAP.html](../q05-kvm/RECAP.html) | 带示意图的项目回顾 |
| [missions/Q05-ISSUES-01/](missions/Q05-ISSUES-01/MISSION.md) | 已关闭：issue 清理 Mission |
| [missions/Q05-SHOT-01/](missions/Q05-SHOT-01/MISSION.md) | 已关闭：截图到剪贴板 Mission |

`docs/remote-ops.md` 里有指向仓库外目录的链接（`mailbridge/`、`remote-hub/`），按历史文档原样保留，不属于断链修复范围。

## 写作与链接规范

- 每篇**唯一 H1**；篇首一行面包屑 `> 上级：[文档地图](README.md)`（本页用 `../README.md`；`docs/*.md` 用 `README.md`；子目录用 `../README.md`）。
- 篇尾固定 `## 相关`，最多 3 条相对链接。
- 被跨文件引用的 H2 必须**前置显式英文锚点**：`<a id="firmware-patch"></a>`，不依赖中文标题自动生成的 slug。
- 链接只用相对路径与内联形式；禁止绝对路径、`file:` 形式的 URL、本机用户目录路径、reference-style 链接。
- **不新增图片/截图**：拓扑与流程用 ASCII 或 Mermaid，同一张图全仓只出现一处（拓扑唯一在 [架构](architecture.md#topology)）。
- 状态三态：`✅ 已验证` 必须带证据类型（真机/离线）+ 日期 + 位置；`⚠️ 未验证` 用于只有离线证据；`🔧 计划` 用于未落地或外部。
- 命令块标注工作目录（`# 在仓库根目录` / `# 在 q05-kvm/agent` / `# 在被控端 Windows`），不写 `$`、不写 `sudo`。
- 不引用测试总数（口径会漂移）：统一写「用 `python3 tools/run_tests.py --list` 查看当前清单」。
- 事实只有一个 owner：路由在 [HTTP/WS 接口](reference/http-api.md#routes)、命令在 [命令行](reference/cli.md#kvm)、能力在 [产品概览](product/overview.md#capability)、症状在 [故障排查](operations/troubleshooting.md)，其他文档只链接。

## 相关

- [仓库 README](../README.md)
- [产品概览](product/overview.md#what)
- [开发与测试](development.md#layout)
