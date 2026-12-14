# DOC-PLAN — Q05-DOCS-01 产品文档体系

状态：**待 Review 冻结**（本文由 DISC-Q05-03 产出，只读代码、不写正文）
基线：`main@8b23838`；分支 `docs/Q05-DOCS-01/32-product-docs`
策略：**B（`docs/` 为唯一主文档集，现有 README 收敛为入口 + 深度链接 + 必要速查）**
语言：zh-CN；协议 token 保留英文；时间 Asia/Shanghai、ISO-8601

本文所有"现行 Lx–Ly"均指 `main@8b23838` 的现有文件行号；本分支未改动这些文件。

---

## 1. 受众与阅读路径

五类读者，入口一律是 `docs/README.md`（根 `README.md` 只留一个「文档」小节指向它）。

| # | 读者 | 他真正要回答的问题 | 路径（从 `docs/README.md` 出发） | 跳数 |
|---|---|---|---|---|
| P1 | **新用户**（刚买/打算买 Q0.5） | 买什么、怎么接线、怎么刷、怎么第一次看到画面 | `product/overview.md` → `getting-started.md` → `guide/web-console.md` → `faq.md` | 4 |
| P2 | **日常使用者**（已经能跑） | 某个按钮干什么、截图存哪、卡住了怎么办 | `guide/web-console.md` → `operations/troubleshooting.md` → `faq.md` | 3 |
| P3 | **Agent 开发者**（写自动化） | 怎么直控、坐标怎么对齐、工具/接口长什么样 | `architecture.md` → `guide/agent.md` → `reference/cli.md`、`reference/protocol.md`、`reference/http-api.md` → `development.md` | 4–5 |
| P4 | **维护者**（改代码/修 CI） | 仓库结构、测试与 CI、固件产物与哈希、改动边界 | `development.md` → `architecture.md` → `reference/*` → `operations/security.md` | 4 |
| P5 | **安全/运维**（评估风险） | 谁能访问、令牌怎么走、截图算不算 PII、哪些能力未验证 | `operations/security.md` → `operations/troubleshooting.md` → `architecture.md#auth` →（链接）`../HARDWARE_ASSUMPTIONS.md` | 3–4 |

结构化规则（写进 `docs/README.md` 的"怎么读"节）：

- **回程**：每篇顶部一行面包屑 `> 上级：[文档地图](../README.md)`（顶层篇目写 `README.md`）；底部固定 `## 相关` 三行链接。
- **不逼人跳**：P1 的路径必须无断点——`getting-started.md` 不要求先读 `architecture.md` 才能照做。
- **状态可见**：`docs/README.md` 用一张表列出 14 篇 + 每篇的状态（`稳定` / `初稿` / `计划`），避免"点进去是空的"。

---

## 2. IA 与文件地图

**文件数：14**（Mission 列的 13 篇 + 建议新增 `docs/reference/cli.md`，见 §2.2 理由）。

### 2.1 文档清单

| 文件 | 一句话目的 | 覆盖 | 明确不覆盖 | 主要来源（现行 README 的哪一节） | 主写者 |
|---|---|---|---|---|---|
| `docs/README.md` | 文档地图 + 5 条阅读路径 + 术语表 + 文档/历史索引 | 导航、术语、状态图例、写作规范摘要 | 任何产品细节 | 根 README 目录树；各 README 的目录 | DISC |
| `docs/product/overview.md` | 产品是什么、给谁、能做什么、**明确不做什么** | 定位、能力表、硬边界清单、组成（Q0.5+固件+Python+浏览器）、当前状态 | 安装步骤、API、排障 | 根 README L1–6/L89–101/L103–116；`q05-kvm/README` L1–8、§6 的「规格」、§3.5 结论 | DISC |
| `docs/getting-started.md` | 从零到第一次看见画面 | 采购清单、接线、ISP 刷机、验机、Python 环境、摄像头权限、`Win+P` 回切 | 固件产物来历、重编译、完整排障表 | `q05-kvm/README` §1–3、L111–112；根 README L29–54；`agent/README` L28–60、L141–142 | DISC |
| `docs/guide/web-console.md` | 控制台每一个控件的语义 | 启动、页面结构、键鼠/组合键/灯/1:1/放大(FSR)/传输模式/截图/无信号占位/错误提示位 | 服务端线程与编码实现 | `q05-kvm/README` §4–5；`web_console.html` 控件与截图段；`tests/test_web.py` 断言 | DISC |
| `docs/guide/agent.md` | 用 Python 直控（不经浏览器） | venv、`doctor`、三步验证、`Toolkit` 16 工具、风险分级与审批、`run_agent.py`、坐标链 | 终端/聊天/邮件通道细节 | `agent/README` L1–135、L175–191；`tools.py`、`policy.py`、`run_agent.py` | DISC |
| `docs/guide/channels.md` | 四条「非点击」通道：现状 vs 计划 | 终端帧协议、聊天窗口哨兵、QR 光学、剪贴板桥（**外部**） | 外部项目源码/部署单全文 | `TERMINAL.md`、`BRIDGE.md`、`agent/README` L185–204；`docs/remote-ops.md` §1（只链接） | DISC |
| `docs/architecture.md` | 硬件拓扑与四条链路怎么拼起来 | 拓扑（Mac/Q0.5/MS2131/CH582F）、视频链路（native/MJPEG/AVF/signal/fps）、输入链路（WS→HID→30ms 按住）、Web 控制面线程、认证、无信号判定 | 操作步骤、参数表 | `q05-kvm/README` §3.5、L80–134；`agent/README` 顶部图与 L213–245；`web.py`、`avf.py`、`signal.py`、`fps.py` | DISC |
| `docs/reference/protocol.md` | 二进制协议的权威表 | 10 字节 vendor 包、键位映射、终端帧格式、QR 载荷格式 | 部署与参数 | `protocol.py`、`keymap.py`、`terminal.py`、`qrxfer.py`；`TERMINAL.md` §二 | DISC |
| `docs/reference/http-api.md` | HTTP/WS 契约 | 8 个路由、查询参数、状态码、`/input` 的 `kind` 枚举、WS 消息、认证顺序、429/413 | 实现细节与性能取舍 | `web.py` L649–719、L924–960、L323–375、L564–608 | DISC |
| `docs/reference/cli.md` |（建议新增）命令查表 | `./kvm` 1 默认 + 9 子命令、`python -m q05kvm.cli` 12 子命令、4 个脚本、环境变量、退出码 | 语义解释 | `q05-kvm/kvm`、`cli.py`、`run_agent.py`、`run_bridge.py`、`run_terminal.py`、`tools/run_tests.py` | DISC |
| `docs/operations/troubleshooting.md` | 症状 → 原因 → 动作 | 无信号/黑屏/彩条、fps 低、点击偏移、键丢、截图失败、401、摄像头权限、端口占用 | 硬件维修、返修 | `q05-kvm/README` L204–207、L157；`agent/README` L136–173；`web.py` 错误码 | DISC |
| `docs/operations/security.md` | 信任边界与残余风险 | 回环 only、令牌/Cookie/SameSite、Host/Origin 校验、审批与审计、截图与 PII、`sessions/`、secret 扫描、邮件通道（外部） | 渗透测试结论 | `web.py` L511–608；`policy.py`；`HARDWARE_ASSUMPTIONS` A1-1（链接）；`remote-ops` §7（链接） | DISC |
| `docs/development.md` | 给维护者：怎么改、怎么验 | 仓库结构、venv/lock、测试发现与 CI、产物校验、固件重编译与 bInterval 补丁、提交门禁 | 产品用法 | 根 README L56–87；`tools/run_tests.py`、`.github/workflows/ci.yml`、`Makefile`、`tools/*`、`firmware/README-bInterval-patch.md` | DISC |
| `docs/faq.md` | 20 个高频问题的短答 | 要不要 Windows、能不能装软件、中文、音频、远程开机、安全、6KRO、截图在哪、为什么必须 USB3 | 长篇教程 | 各 README 的「为什么 / 能不能 / 已知边界」散段 | DISC |

### 2.2 建议新增 `docs/reference/cli.md`（请 Review 裁决）

- **理由**：本轮要收敛掉的内容里，命令是查表型事实（`./kvm` 10 种模式、`q05kvm.cli` 12 个子命令、`run_agent.py` 6 个环境变量、`run_tests.py` 4 个开关）。塞进 `guide/agent.md` 会把「怎么做」变成字典；散在各 README 则会与策略 B 冲突（双源）。
- **成本**：约 90 行、纯事实、无叙事，Review 核对成本低于其他篇。
- **可砍**：若 Review 判定 14 篇超预算，砍此篇（把最关键 8 条命令并入 `guide/agent.md` 末尾），**不要**砍 `getting-started` / `web-console` / `http-api` / `security`。

### 2.3 明确不新增的候选（避免范围膨胀）

| 候选 | 不做的理由 |
|---|---|
| `docs/product/hardware.md` | 硬件拓扑已被 `architecture.md` 覆盖；单独一篇会把「产品是什么」拆成硬件手册，且与 `architecture.md` 重复画图 |
| `docs/operations/firmware.md` | 刷机属新用户路径（`getting-started.md`），补丁与重编译属维护者路径（`development.md`）；再开一篇会造成三处讲同一件事 |
| `docs/reference/glossary.md` | 术语表约 20 条，放 `docs/README.md` 末尾即可；独立文件会让每篇都要多一次跳转 |
| `docs/guide/mail.md` | `mailbridge/`、`mailbridge-lite/`、`remote-hub/` **不在本仓库**（`git ls-files` 无），写成产品文档等于虚构模块。只在 `guide/channels.md` 用「外部/计划」表述并链到 `../remote-ops.md`、`../../q05-kvm/provision/PROVISION.md` |

---

## 3. 搬迁映射（策略 B 的核心）

### 3.1 总则

1. **正文只搬一次**：搬走后原处删除，只留「最短可执行路径（≤10 行）+ 链接」。
2. **每个事实一个 owner**（见 §3.8）：其他文件只能链接，不得复述数字。
3. **历史/证据文档零改动**：`docs/Q05_CODE_REVIEW_2026-12-01.*`、`docs/*PLAYBOOK.html`、`q05-kvm/RECAP.html`、`docs/remote-ops.md`、`docs/HARDWARE_ASSUMPTIONS.md`、`docs/missions/Q05-ISSUES-01/**`、`docs/missions/Q05-SHOT-01/**` —— 只在 `docs/README.md` 建索引链接。
4. **README 目标篇幅**：根 ≤ 90 行、`q05-kvm/README.md` ≤ 95 行、`q05-kvm/agent/README.md` ≤ 90 行（现行 116 / 240 / 245）。

### 3.2 `q05-kvm/README.md`（240 行）

| 现行区间 | 内容 | 去向 | 原文件保留 |
|---|---|---|---|
| L1–8 | 标题、定位、「全流程在 Mac 完成」 | `product/overview.md#what` | 3 行定位 + 链接 |
| L10–18 | §1 买什么（3 样东西） | `getting-started.md#prepare` | 删 |
| L20–28 | §2 接线（三根线 + 免驱说明） | `getting-started.md#wire`（步骤）+ `architecture.md#topology`（图） | 删，留 1 行 |
| L30–55 | §3 刷机：拆壳 / ISP / 确认识别 / 写入 | `getting-started.md#flash` | 保留 6 行「最短路径」+ 链接 |
| L57–79 | §3.5 视频实测表 + 线材决定论 | 结论 → `product/overview.md#capability`；原因 → `architecture.md#video` | 删 |
| L80–94 | 总线拓扑（SL2.1s / MS2131 / CH582F） | `architecture.md#topology` | 删（图只留一份） |
| L96–113 | 输入轮询 10ms→1ms、3ms 节流、`Win+P` | `architecture.md#input`；补丁细节 → `development.md#firmware-patch` | 删 |
| L114–119 | 无信号 / 彩条 / `--no-bars` | `architecture.md#no-signal` | 删 |
| L121–134 | native vs MJPEG 取舍、OpenCV 重置格式 | `architecture.md#video` | 删 |
| L136–157 | §4 日常使用（`./start.sh` + 操作表） | 启动 → `getting-started.md#run`；操作表 → `guide/web-console.md#controls` | 8 行入口 + 链接 |
| L161–173 | §5 控制台是唯一支持路径 + **attic 警告** | `guide/web-console.md` | **blockquote 原文逐字保留**（门禁依赖，见 §8-R3） |
| L175–207 | §6 必须知道：不可逆 / hex 来历 / 规格 / 小毛病 | 不可逆 → `getting-started.md#risk`；hex 来历 → `development.md#firmware`；规格 → `overview.md`；小毛病 → `troubleshooting.md` | 删，留 1 行链接 |
| L209–218 | §7 重新编译固件（xpack、`_zicsr`） | `development.md#firmware-build` | 删 |
| L220–233 | §8 用 Agent 控制（入口 + 三命令） | `guide/agent.md` | 5 行 + 链接 |
| L235–240 | §9 出处（上游项目、wchisp） | **原样保留，不改写**（见 §8-R3 大小写陷阱） | 保留 |

### 3.3 `q05-kvm/agent/README.md`（245 行）

| 现行区间 | 内容 | 去向 | 原文件保留 |
|---|---|---|---|
| L1–27 | 标题、原理图、「为什么能这么干」 | 图 → `architecture.md#input`；原理 → `guide/agent.md#why` | 5 行 + 链接 |
| L28–48 | 安装 + lock 策略 + 重生成 lock | 安装 → `getting-started.md#python`；lock 重生成 → `development.md#deps` | 3 行 + 链接 |
| L50–60 | `doctor` 六段体检 | `guide/agent.md#doctor` | 删 |
| L62–85 | 三步验证 + 真操作三条命令 | `guide/agent.md#verify` | 删 |
| L87–115 | 接入方式 A（内置循环）/ B（挂框架） | `guide/agent.md#integrate` | 删 |
| L117–134 | 五个文字工具 + 帧差/ROI 数字 | `guide/agent.md#text-tools` | 删 |
| L136–173 | 真机六个坑 | `troubleshooting.md#agent-pitfalls`（逐条）；CapsLock 与坐标链同时补进 `architecture.md#input` | 删 |
| L175–183 | 已知边界表 | `product/overview.md#non-goals` + `faq.md` | 删 |
| L185–204 | 三条通道表 + 聊天窗口入口 | `guide/channels.md#overview` | 保留表 5 行 + 链接 |
| L206–211 | 「下一步可以加的」 | `ROADMAP.md` | 删 |
| L213–245 | 真机踩出的三个输入 bug | 设计决策 → `architecture.md#input`；症状 → `troubleshooting.md#input-bugs` | 删 |

### 3.4 `q05-kvm/agent/BRIDGE.md`（137 行）与 `TERMINAL.md`（172 行）

- 正文整体搬入 `guide/channels.md` 的 `#chat-sentinel` / `#terminal-frame` 两节（保留现有 ASCII 图、代码块与坑的措辞，只重排标题层级）。
- 两文件保留 **≈12 行入口**：是什么、什么时候用、3 条命令、指向 `../../docs/guide/channels.md#...`。
- 理由：这两个文件名在 `agent/README.md`（L189–190）与 `docs/` 都会被引用，直接删除会制造死链；保留薄入口的成本低于全仓改链接。

### 3.5 `q05-kvm/provision/PROVISION.md`（242 行）——**不搬正文**

- 它描述的是**外部项目**（`mailbridge/`）的部署单，本仓库无其源码；搬进 `docs/` 会制造「本仓库有邮件功能」的错觉。
- 处理：文件顶部加 3 行声明块（`外部依赖：本仓库不含 mailbridge/ 源码；状态：计划/外部`）+ 指向 `../../docs/guide/channels.md#mail`；正文其余部分保留（施工单体裁，与 docs 不重复）。
- `docs/guide/channels.md#mail` 只写：通道定位、何时用、为什么不在本仓库、链接过去。**不写任何本仓库可执行的 `mailbridge` 命令。**

### 3.6 `q05-kvm/firmware/README-bInterval-patch.md`（80 行）

- 技术正文（两字节表、描述符 dump、刷机步骤、「刷完按 `Win+P`」）搬 `development.md#firmware-patch`。
- 原文件瘦成 10 行：这是什么 + 两字节表（保留，作为补丁的权威短表）+ 链接。刷机流程只留一份在 `getting-started.md`，此处链接。

### 3.7 根 `README.md`（116 行）与 `ROADMAP.md`（33 行）

| 现行区间 | 内容 | 去向 | 保留 |
|---|---|---|---|
| L1–6 | 定位一句话 | — | 原样 |
| L8–27 | 目录树 | 更新：加 `docs/`，`q05-kvm/README.md` 描述改为「入口 + 深度链接」，删「完整技术文档」措辞 | 保留（更新后） |
| L29–54 | 快速开始（venv、`./kvm`） | `getting-started.md` | 8 行 + 链接 |
| L56–87 | 开发自检与 CI 门禁（32 行） | `development.md#test-ci` | 4 条命令 + 链接 |
| L89–101 | 能力表（7 行） | `product/overview.md#capability` | 保留 3 行摘要 + 链接 |
| L103–116 | 硬件速查（拓扑 + 2 条注意） | `architecture.md#topology` | 3 行 + 链接 |
| **新增** | `## 文档`：一句 + 5 条读者路径 + `docs/README.md` | — | 新增 ≈ 10 行 |

`ROADMAP.md`：只做 2 处最小改动 —— ① 末尾加「文档入口：`docs/README.md`」；②「已完成（2026-11）」保留原文（作为时间线权威），由 `product/overview.md` 反向链接它，**不复制**其条目（若 Review 要求同步，另开一节「已完成（2026-12）」1 行记录文档体系，见 §9-Q2）。

### 3.8 单一事实源表（Owner 文件）

| 事实 | 唯一 owner | 其他文件只能 |
|---|---|---|
| 路由 / 参数 / 状态码 / `kind` 枚举 | `reference/http-api.md` | 链接 |
| 10 字节包、键位、终端帧、QR 载荷 | `reference/protocol.md` | 链接 |
| 命令与子命令清单 | `reference/cli.md` | 链接 |
| 能力表、硬边界、不做什么 | `product/overview.md` | 链接 |
| 硬件拓扑 / 接线图 / 数据流 | `architecture.md` | 链接 |
| 控件语义与快捷键 | `guide/web-console.md` | 链接 |
| 16 个工具与风险分级 | `guide/agent.md` | 链接 |
| 症状与处置 | `operations/troubleshooting.md` | 链接 |
| 信任边界与令牌 | `operations/security.md` | 链接 |
| 测试/CI/产物校验 | `development.md` | 链接 |
| 未经真机验证的假设清单 | `docs/HARDWARE_ASSUMPTIONS.md`（**历史文档，只链接**） | 引用编号 + 链接 |
| 通道全景与外部依赖 | `docs/remote-ops.md`（**历史文档，只链接**） | 引用 + 链接 |

---

## 4. 内容规范

### 4.1 标题与结构

- 每篇**唯一 H1**，等于文件名主题；H2 承载语义节；不跳级（H1→H2→H3）。
- 需要的 H2 锚点前置显式英文 id（中文标题的 GitHub slug 会 URL 编码，跨文件引用易断）：
  `<a id="firmware-patch"></a>` + `## 固件补丁（bInterval 10ms→1ms）`。
- 篇首面包屑一行：`> 上级：[文档地图](../README.md) · 相关：[控制台](web-console.md)`。
- 篇尾固定 `## 相关`，3 行以内。

### 4.2 术语（统一表放 `docs/README.md` 末尾，约 20 条）

采集框 / 被控端（Windows）/ 主控端（Mac）/ 控制台 / 原始模式（YUY2 零压缩）/ JPEG 通道（MJPEG）/ 放大（FSR）/ 1:1 显示 / 占位帧 / 无信号 / 截图 / 摆渡 / 哨兵 / 帧协议 / 审批 / 危险动作 / 回环地址 / 令牌 / 会话日志（`sessions/`）/ 近场 KVM。

统一替换的旧说法：**WebUSB 固件 → 开源固件（HIDpatch）**；**page 右下角 → 顶部状态栏**；**画面框 → 采集框**。

### 4.3 命令与代码块

- 语言标注：Mac 侧 `bash`，Windows 侧 `powershell`，Python/JSON/文本各用对应标签。
- 每块首行注释工作目录：`# 在仓库根目录` / `# 在 q05-kvm/agent` / `# 在被控端 Windows`。
- 可复制优先：不写 `$`、不写 `sudo`、不写 `<你的路径>` 之外的占位符；占位符统一 `<...>`。
- 环境变量集中列一张表（在 `reference/cli.md`），正文不重复。

### 4.4 状态标注（三态，强制）

| 标注 | 含义 | 何时用 |
|---|---|---|
| `✅ 已验证` | 有真机记录，必须带日期与来源 | 能力表、刷机、截图等 |
| `🔧 计划` | 未实现/未落地 | `mailbridge`、跨机剪贴板、Android 端 |
| `⚠️ 未验证` | 实现存在但只有离线证据 | `HARDWARE_ASSUMPTIONS` 的 A6-1/A6-2/A7-1/A7-2/A8-1～A8-4/A9-1 全部；引用时必须附该文件链接 |

禁止写法：「已实现」「支持」而无状态与来源；禁止把 `⚠️ 未验证` 写成现状。

### 4.5 链接规则

- 一律**相对路径**（从所在文件出发），跨目录用 `../`；禁止绝对路径、禁止 `/Users/`、禁止 `file://`。
- 外部链接用 `<https://...>`；仓库外目录只作文字说明，不写成本地链接。
- 只链已存在的锚点；新增锚点用英文 id（§4.1）。
- 引用历史文档时写全相对路径（以 `docs/operations/*` 为例：`../remote-ops.md`、`../HARDWARE_ASSUMPTIONS.md`、`../../q05-kvm/RECAP.html`）。

### 4.6 图片

- **0 个新增二进制**（png/jpg/gif/svg 都不加），截图一律不进仓库。
- 拓扑与数据流用 Mermaid（`flowchart LR`）或沿用现有 ASCII 框线风格；同一张图全仓只出现一次（owner：`architecture.md`），其他处链接。
- `q05-kvm/RECAP.html` 的示意图不迁移（属历史文档）。

---

## 5. 事实边界（不可越线）

1. **仓库外模块**：`mailbridge/`、`mailbridge-lite/`、`remote-hub/` 均不在本仓库（`git ls-files` 无匹配）。任何文档不得给出以本仓库根为基准、实际不可执行的命令（例：`mailbridge/mac/mailsend.py`、`remote-hub/` 导入）。只能写「外部项目 / 计划」并链到 `docs/remote-ops.md` 与 `provision/PROVISION.md`。
2. **未验证假设**：`docs/HARDWARE_ASSUMPTIONS.md` 的 8 组假设不得写成现状。`architecture.md` 提到 AVF 格式选择 / watchdog、`guide/agent.md` 提到 TTY 审批、`operations/security.md` 提到同机其它账号可拿 Cookie，都必须带 `⚠️ 未验证（仅离线证据）` + 编号链接。
3. **文档内已有但未修的旧事实**（本轮只在新文档改正，历史文档不动）：`docs/remote-ops.md` 的 `](mailbridge/)`、`](remote-hub/)`、`](q05-kvm/)` 是断链（从 `docs/` 出发不存在），**保持原样**，校验脚本排除该文件。
4. **测试计数**：`remote-ops` §2.6「329 项」是 2026-11 快照，`ROADMAP`「257 项」与之不同源。docs 一律不引用具体数字，改写为「用 `python3 tools/run_tests.py --list` 查看当前清单」。
5. **代码事实优先**：所有命令/路由/参数以当前 HEAD 源码为准，不以 README 转述为准。已核对项见 §7.2。

---

## 6. MVP 与分期

### 6.1 「本轮完整」的定义

14 篇文档 + 8 个入口文件收敛（根 `README.md`、`q05-kvm/README.md`、`agent/README.md`、`BRIDGE.md`、`TERMINAL.md`、`provision/PROVISION.md`、`firmware/README-bInterval-patch.md`、`ROADMAP.md`）+ 链接门禁绿。超出此集合即回 Owner 重新定界。

### 6.2 分期

| 批次 | 内容 | 为什么先/后 |
|---|---|---|
| **B0（先做）** | `tools/check_docs_links.py` 骨架 + 空跑通过 | 先有尺子，后面每篇都能自检；不与 DISC 抢文件（DEV 独占 `tools/`） |
| **B1** | `guide/web-console.md`、`reference/http-api.md`、`operations/security.md`、`operations/troubleshooting.md` | 事实最密集、最容易暴露口径分歧；先写能尽早让 Review 挑错 |
| **B2** | `product/overview.md`、`getting-started.md`、`architecture.md` | 依赖 B1 的术语与事实基线 |
| **B3** | `guide/agent.md`、`guide/channels.md`、`reference/protocol.md`、`reference/cli.md` | 依赖 B2 的架构叙述 |
| **B4** | `development.md`、`faq.md`、`docs/README.md`（最后写，收全部链接与术语表） | 地图必须最后画 |
| **B5** | 8 个入口文件收敛 + `ROADMAP.md` + 锚点修正 + 门禁全绿 | 链接目标必须先存在 |

### 6.3 明确不在本轮

英文版、Pages/网站、搜索、版本化文档、新增截图、历史文档重写、产品代码/CI 改动、真机验收。

---

## 7. 验收与测试

### 7.1 链接校验方案

**建议新增 `tools/check_docs_links.py`**（纯标准库，形态仿 `tools/scan_secrets.py`：逐文件打印、汇总、退出码 0/1）：

- **扫描范围（allowlist）**：`README.md`、`ROADMAP.md`、`q05-kvm/README.md`、`q05-kvm/agent/{README,BRIDGE,TERMINAL}.md`、`q05-kvm/provision/PROVISION.md`、`q05-kvm/firmware/README-bInterval-patch.md`、`docs/README.md`、`docs/{product,guide,reference,operations}/**/*.md`、`docs/{getting-started,architecture,development,faq}.md`。
- **排除（denylist）**：`docs/missions/**`（历史台账）、`docs/remote-ops.md`、`docs/HARDWARE_ASSUMPTIONS.md`、`docs/Q05_CODE_REVIEW_*`、`*.html`、`q05-kvm/attic/**`、`sessions/**`、`**/.venv/**`、`**/node_modules/**`。
- **规则**：① 相对 `.md`/`.html` 链接目标必须存在；② `#frag` 必须在目标文件中被解析（标题 slug 或显式 `<a id>`）；③ 禁止 `/Users/`、`file://`、以 `/` 开头的站内绝对路径；④ 外链只做语法检查，**不联网**（CI 离线）；⑤ 统计新增二进制图片数，必须为 0。
- **接入**：在 `q05-kvm/agent/tests/test_docs_links.py` 末尾追加 **1 个 check**（`subprocess.run([sys.executable, tools/check_docs_links.py])`），从而自动进入 `tools/run_tests.py` 与 CI 两个 job；不改该文件既有 7 个断言。
- **若 Review 否决新增脚本**：退化为人工清单（`docs/README.md` 全量链接逐条点开），并在 PACKET 记录「不做自动链接门禁」的残余风险。

### 7.2 可执行验收命令

```bash
# 在仓库根目录
python3 tools/check_docs_links.py            # 期望：0 断链，exit 0
python3 tools/run_tests.py --only test_docs_links   # 期望：全 ok
make check                                   # 期望：exit 0（含 compileall）
python3 tools/scan_secrets.py                # 期望：无 FAIL 级命中
git diff --name-status origin/main...HEAD    # 期望：只含允许路径
npx --yes markdownlint-cli2 "docs/**/*.md" README.md  # 可选，不作为门禁
```

人工项：`docs/README.md` 的 5 条路径逐条走一遍，每条 ≤5 跳且不出现死链；根 `README.md` 搜索 `webclient`、`/Users/`、`docs/` 三处。

### 7.3 Review 须对照代码的事实清单（逐条打勾）

| # | 声明 | 对照位置 |
|---|---|---|
| F1 | 路由全集：`/`、`/index.html`、`/ws`、`/raw`、`/frame.jpg`、`/stream.mjpg`、`/status`、`POST /input` | `web.py` L649–719、L924–960 |
| F2 | `/frame.jpg` 参数与默认：`w=0`、`q=60`、`sharp`、`fmt` 取 `jpg` 或 `png` | `web.py::_quality` L629–643 |
| F3 | `/input` 的 `kind` 枚举 12 种 + 未知返回 `ok:false` | `web.py` L323–375 |
| F4 | 认证顺序 Host → Origin → Cookie；GET 免 Origin | `web.py` L511–583 |
| F5 | 仅回环 Host；`GET /` 免令牌下发 HttpOnly Cookie | `web.py` L49–58、L585–608 |
| F6 | `/ws` 单连接（第二连 429）；payload 上限 64KB（超限 413） | `web.py` L41、L655–670、L947 |
| F7 | `/raw` 每帧 4,147,200 B、WS 分片头、3s 发送超时 | `web.py` L748–780 |
| F8 | 16 个工具名与 `READ/INPUT/DANGEROUS` 分级 | `policy.py` L36–53 |
| F9 | `./kvm`：默认 + native/fast/safe/max/stop/status/log/check/probe；`Q05_PORT` | `q05-kvm/kvm` usage |
| F10 | `q05kvm.cli` 12 个子命令 | `cli.py` L30–58 |
| F11 | `run_agent.py` 环境变量 `Q05_BASE_URL/API_KEY/MODEL/MAX_STEPS/CAMERA/SHOTS` + `Q05_NONINTERACTIVE` | `run_agent.py` L79–98 |
| F12 | 截图：源分辨率、`fmt=png&w=0`、剪贴板失败回退下载、无信号标注 | `web_console.html` 截图段；`tests/test_web_console.py` |

### 7.4 不做

**不做本机真机验收**（不点击、不截屏、不验证剪贴板）。既有的「已验证」结论只引用文档中已有的日期与出处，本轮不新增任何硬件断言。

---

## 8. 风险与对策

| ID | 风险 | 触发点 | 对策 |
|---|---|---|---|
| R1 | **断链**：14 篇 + 8 个入口互相引用，锚点漂移 | 搬迁中途改标题 | B0 先落脚本；锚点用英文 id；每篇写完立即跑脚本 |
| R2 | **重复/双源**：同一事实两处写，后续必然漂移 | 图省事在 README 留完整表 | §3.8 单一事实源表；README 只留「最短路径 + 链接」 |
| R3 | **README 搬迁丢内容 / 触发门禁** | `q05-kvm/README.md` 是唯一被 `test_docs_links.py` 抽查的文件 | 三条硬约束：① `attic/webclient-webusb` 那行 blockquote **逐字保留**；② 全文不得出现小写 `webclient` 且同行无 `attic` —— 注意 L237「固件/WebClient：…」是**大写 W/C 才侥幸通过**，搬迁时不得改成小写、不得新增 `webclient` 字样；③ 不得出现 `/Users/`、`Desktop/siu` |
| R4 | **历史文档误改** | 「顺手」改 RECAP / remote-ops / 评审 | 只读清单写入 PACKET；PR 用 `git diff --name-status` 反查；发现需改 → 停手回 Owner |
| R5 | **跨仓 `webclient/js/` 字样** | 在 docs 里写上游路径 | 全仓 `.md/.html` 都查 `webclient/js/`（除 attic）；提上游一律用链接文本「上游 WebClient 项目」 |
| R6 | **事实越界** | 把 `mailbridge`/未验证假设写成现状 | 三态标注 + Review 按 `HARDWARE_ASSUMPTIONS` 编号逐条核对；`guide/channels.md` 必须有「外部/计划」区块 |
| R7 | **范围膨胀** | 顺手修错别字、重构 RECAP、补测试 | 只改 14 篇 + 8 个入口 + 脚本/测试各 1 处；其他发现记入 `docs/README.md` 的「待办」或另开 issue |
| R8 | **工作量**：14 篇 × 事实核对 | 一次写太多导致 Review 无法审 | 分 5 批（§6.2），每批 2–4 篇，批内自检后再交给 Review |

---

## 9. 工作量与顺序

| 角色 | 交付 | 预计轮次 |
|---|---|---|
| DISC-Q05-03 | 14 篇正文（≈1800–2400 行）+ `docs/README.md`（含术语表） | 6–8 轮，每轮 2–3 篇 |
| DEV-Q05-03 | `tools/check_docs_links.py`、`test_docs_links.py` +1 check、8 个入口收敛、`ROADMAP.md`、锚点修正、PR 证据 | 3–4 轮 |
| REV-Q05-03 | 事实核对（F1–F12）、链接、DOC-SYNC 反查 | 3 次迭代（初稿 → 修订 → 冻结） |

**建议执行顺序**：B0（DEV 脚本骨架）→ B1（DISC 四篇）→ REV 抽查 1 次（只查事实口径）→ B2 → B3 → B4 → B5（DEV 收敛）→ 全量门禁 → REV 冻结。

**并行边界**：DISC 只写 `docs/` 下新文件；DEV 只写入口文件/`tools/`/测试；两者文件集不重叠，锚点一旦在 B1 冻结即不再改标题（改则走一次全仓 `rg` 改锚点）。

---

## 10. 待 Review 裁决的开放问题

| Q | 问题 | 我的建议 |
|---|---|---|
| Q1 | 是否新增 `docs/reference/cli.md`（14 vs 13 篇） | 新增；若超预算则砍此篇并把 8 条关键命令并入 `guide/agent.md` |
| Q2 | `ROADMAP.md` 是否新增「已完成（2026-12）：文档体系」一行 | 只加文档入口行；完成项由 Owner 在合并后补，避免 DOC-SYNC 与时间线互相牵制 |
| Q3 | `BRIDGE.md`/`TERMINAL.md` 保留薄入口，还是删除并全仓改链 | 保留薄入口（12 行），成本低、避免死链 |
| Q4 | `PROVISION.md` 就地加「外部依赖」声明，还是搬进 `guide/channels.md` | 就地声明 + 链接；搬正文会把外部项目伪装成本仓库功能 |
| Q5 | 链接校验是新脚本，还是并入既有 `test_docs_links.py` | 新脚本 + 既有测试追加 1 个 check（保留既有断言语义不变） |
| Q6 | 是否顺带修正 3 处旧事实（根 README L14 `./kvm` 子命令清单缺 `safe`/`max`/`log`、`q05-kvm/README` L157「右下角」、`agent/README` L3「WebUSB 固件」） | 在新文档里一律写正确版本；入口文件收敛时顺带修，逐条记 DOC-SYNC |
