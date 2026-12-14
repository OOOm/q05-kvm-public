# Implementation Packet — Q05-DOCS-01（issue #32）

> 按策略 B 建立 `docs/` 主文档集，把 8 个入口收敛为「最短可执行路径 + 深度链接」；docs-only，不做真机验收。

| 项 | 值 |
|---|---|
| Mission | Q05-DOCS-01 |
| Issue | [OOOm/q05-kvm#32](https://github.com/OOOm/q05-kvm/issues/32) |
| Decision-ID | `Q05-32-D1` |
| Verify-Plan-ID | `Q05-32-V1` |
| 作者 | REV-Q05-03（Review） |
| 日期 | 2026-12-03（Asia/Shanghai） |
| 分支 | `docs/Q05-DOCS-01/32-product-docs`（head `569c589`，仅 mission 文档） |
| 基线 | `main@8b23838` |
| 语言 | artifacts zh-CN；协议 token 保持英文 |
| 状态 | **实现前冻结**：实现必须逐条满足 §3–§7；偏离即 `REVISE` |

本文冻结 DOC-PLAN（`docs/missions/Q05-DOCS-01/DOC-PLAN.md`，335 行）的 IA、文件集、搬迁映射与 Q1–Q6 裁决，并给出可执行验收。**行号以 `main@8b23838` 为准**；本 Packet 复核过的关键行号已写进各表，搬迁时以标题文本为准、不以行号为准。

---

## 0. 结论摘要

- **Decision `Q05-32-D1`：`MODIFY`** —— 策略 B 与 14 篇 IA 全部采纳；收紧 8 处：三态语义、事实修正（F3/F6/F11/F13/F14）、旧事实清单（M1–M14）、ROADMAP 边界、PROVISION 就地声明 + 2 处事实修正、链接门禁形态、`test_docs_links` 只加 1 check、批次冻结。
- **Verify Plan `Q05-32-V1`（+ addendum `Q05-32-V1a`）：`APPROVE`**，`May implementation start: yes`。
- **不改产品代码/协议/固件/CI/历史文档；不执行真机验收；不新增二进制；不发版**。
- **截图状态更新（Decision addendum `Q05-32-D1a`）**：`✅ 已验证`（真机，2026-12-03，human-owner 手动点击/粘贴，issue #29 补充评论）；Q05-SHOT-01 的 LEDGER 保留为时点记录、不重写（§1.5）。
- 唯一新增工具是 `tools/check_docs_links.py`（纯标准库、离线、带 self-test），由 `test_docs_links.py` 追加的 1 个 check 调用。

---

## 1. Decision `Q05-32-D1`

**Result: `MODIFY`**（DOC-PLAN 的方向与文件集采纳，口径按本文收紧/修正）

### 1.1 Q1–Q6 逐条裁决

| Q | 问题 | 裁决 | 理由 | 被否替代 |
|---|---|---|---|---|
| Q1 | 是否新增 `docs/reference/cli.md`（14 vs 13 篇） | **新增，14 篇** | `./kvm` 10 种入口、`q05kvm.cli` 12 子命令、4 个脚本、14 个环境变量是查表型事实；塞进 `guide/agent.md` 会把「怎么做」变成字典，散在各 README 则违反单一事实源 | 13 篇 + 8 条命令并入 `guide/agent.md`：会让该篇同时承担叙事与字典，后续必漂移 |
| Q2 | `ROADMAP.md` 是否加「已完成（2026-12）：文档体系」 | **不加完成行；只加文档入口行** | `ROADMAP` 是时间线快照，完成项由 Owner 在 `LEDGER`/`MISSION-EVIDENCE` 记；避免同一事实两处维护 | 加 1 行完成项：与 LEDGER 双源，且会与 Mission 收口时间耦合 |
| Q2b | `agent/README.md`「下一步可以加的」去哪 | **迁入 `ROADMAP.md`「下一步」3 条**（模板匹配、动作回放、本地小模型兜底；OCR 已完成不重复） | README 收敛会删掉该节，不迁移就丢内容；未来事项的唯一 owner 应是 ROADMAP | 留在 agent README：与「薄入口」目标冲突；直接删除：丢内容 |
| Q3 | `BRIDGE.md`/`TERMINAL.md` 薄入口 vs 删除改链 | **保留 ≤14 行薄入口** | 文件名被 `agent/README.md`、docs、issue/外部引用；删除要全仓改链且会制造旧链接死链 | 删除 + 全仓改链：改动面大、收益为零 |
| Q4 | `PROVISION.md` 就地声明 vs 搬正文 | **就地 3 行声明 + 链接；正文不搬** | 它是外部项目 `mailbridge/` 的部署单（本仓库只含 `provision/stage.py` 等摆渡工具）；搬进 docs 会暗示「本仓库有邮件功能」 | 搬正文：制造外部功能错觉，且与 `guide/channels.md#mail` 双源 |
| Q5 | 链接校验：新脚本 vs 并入既有测试 | **新 `tools/check_docs_links.py` + `test_docs_links.py` 追加 1 check** | 既有测试是「JS 门禁 + 归档前端」专用，语义不同；独立脚本可本地单跑、可 `--self-test`，且 manifest 允许该路径 | 全并入 `test_docs_links.py`：该文件会变成大杂烩，且无法独立自检 |
| Q6 | 是否顺带修 3 处旧事实 | **修；并把迁移核对扩到 14 项（M1–M14，见 §1.3；M2 已升级为保持 ✅，见 §1.5）** | 旧事实会被搬进新文档；本轮是唯一低成本修正窗口。历史文档不动 | 只在新文档写对、入口保留旧说法：入口仍误导；全仓修历史文档：越界 |

### 1.2 对 DOC-PLAN 的 8 处收紧/修正

| # | 项 | DOC-PLAN | 冻结后 |
|---|---|---|---|
| D1 | 文件数 | Q1 待裁决 | **14 篇**（13 + `reference/cli.md`） |
| D2 | 三态语义 | `✅` 必须「有真机记录」 | **`✅` = 有可复现证据（真机**或**自动化测试），必须标证据类型/日期/位置；`⚠️` = 结论依赖真机/浏览器且只有离线证据；`🔧` = 计划/外部**。否则安全控制面等「离线可证」事实会被误标成未验证 |
| D3 | 事实修正 | F3=12 种 kind；F6「超限 413」；F11「6 个环境变量」 | **13 种**、**WS 超限 close 1009 / `POST /input` 超限 413**、**7 个 run_agent 环境变量**；另 `run_tests` 是 7 个开关（非 4）、`test_docs_links` 现有 **7** 项（node 存在时；DOC-PLAN 的 7 正确） |
| D4 | 旧事实 | 只列 3 处 | **M1–M14 全部在迁移时核对/改正**（§1.3；M2 已由 2026-12-03 证据确认为 ✅，只需保持）；PROVISION 允许 2 处就地修正 |
| D5 | ROADMAP | 加文档入口 + 完成行（Q2 选项） | 只加文档入口 + 迁入 3 条「下一步」；**不加完成行** |
| D6 | PROVISION | 3 行声明 | 3 行声明 + M12/M13 两处单行事实修正；正文其余不动 |
| D7 | 链接门禁 | allowlist/denylist + 锚点 | 追加：**跨文件 fragment 只认显式 `<a id>`**（不靠中文标题 slug）、剥离代码块后再解析、**内置 self-test**、图片数=0 检查 |
| D8 | 测试接入 | 追加 1 check | 冻结为 1 个 `check()`，内部跑「严格扫描 + `--self-test`」两次调用；**不改既有 7 项断言** |

### 1.3 旧事实/迁移核对清单（历史文档不动；M2 已由 §1.5 升级为“保持 ✅”）

| ID | 位置（main@8b23838） | 旧说法 | 正确说法/依据 |
|---|---|---|---|
| M1 | `README.md:14` | `./kvm` 子命令清单缺 `safe`/`max`/`log` | 以 `q05-kvm/kvm` 的 `usage()` 与分发为准：default/native/fast/safe/max/stop/status/log/check/probe + `start` 兼容别名 |
| M2 | `README.md:98` | 一键截图到剪贴板 ✅ | **保持 ✅**：human-owner 2026-12-03 手动点击「截图」并粘贴确认（issue #29 补充评论）；不降级，且保留回退/无信号说明 |
| M3 | `README.md:16` | `q05-kvm/README.md`「完整技术文档」 | 收敛后是「入口 + 深度链接」 |
| M4 | `q05-kvm/README.md:157` | 「页面右下角的错误提示」 | `#log` 在**顶部工具栏右侧**（`web_console.html:58`） |
| M5 | `q05-kvm/README.md:153` | 「顶部按钮 \| Ctrl+Alt+Del …」 | 这些组合键在**「设置」面板** `#panel`（`web_console.html:61-92`），不在顶部工具栏 |
| M6 | `q05-kvm/README.md:169` | 「USB 口路由…都在这一页上」 | 页面**没有** USB 路由控件；用 `q05kvm.cli usb-master/usb-target/usb-status`（`cli.py:31-37`） |
| M7 | `q05-kvm/README.md:207` | 「点界面上的『重置 MCU』」 | 页面无该按钮；`/input` 有 `kind=reset`（`web.py:360-365`），但 UI 未暴露 |
| M8 | `q05-kvm/README.md:140` | 用 `./start.sh` 启动 | 规范入口 `./kvm`；`start.sh` 只是兼容转发（`start.sh` 全文 3 行） |
| M9 | `q05-kvm/agent/README.md:3` | 「刷完 WebUSB 固件」 | 开源固件（ElluIFX HIDpatch）；WebUSB 属于已归档的旧客户端 |
| M10 | `q05-kvm/agent/README.md:139` | 「浏览器 WebClient 开着…」 | 控制台服务（`./kvm`）占着 USB vendor 设备时，另一个 `q05kvm.cli` 进程打不开；浏览器本身不碰 USB |
| M11 | `q05-kvm/firmware/README-bInterval-patch.md:56-57` | 「现在是 8ms…刷完可改成 2~4ms」 | 现为 **3ms**（`web_console.html:574`）；补丁已刷并验证（同文件 `2026-11-06`） |
| M12 | `q05-kvm/provision/PROVISION.md:48` | 「我们的 WebUSB 固件有实现」 | 开源固件（HIDpatch） |
| M13 | `q05-kvm/provision/PROVISION.md:159` | 「`usb-float` 断电」 | CLI 无 `usb-float`；`usb_switch('float')` 仅服务启动内部使用，CLI 只有 master/target/status |
| M14 | `q05-kvm/agent/README.md:181` / 剪贴板块 | 「读不到剪贴板」暗示永远不能 | 本仓库**内**无 Windows 剪贴板能力；外部 `mailbridge` 方案属计划/外部（`guide/channels.md#mail`） |

### 1.4 Affected paths

| 文件 | 动作 | 主写者 |
|---|---|---|
| `docs/README.md` + `docs/product/overview.md`、`docs/getting-started.md`、`docs/guide/{web-console,agent,channels}.md`、`docs/architecture.md`、`docs/reference/{protocol,http-api,cli}.md`、`docs/operations/{troubleshooting,security}.md`、`docs/development.md`、`docs/faq.md` | 新增 14 篇 | DISC |
| `README.md`、`q05-kvm/README.md`、`q05-kvm/agent/README.md`、`BRIDGE.md`、`TERMINAL.md`、`provision/PROVISION.md`、`firmware/README-bInterval-patch.md`、`ROADMAP.md` | 收敛（8 个入口） | DEV |
| `tools/check_docs_links.py` | 新增 | DEV |
| `q05-kvm/agent/tests/test_docs_links.py` | 追加 1 个 check（既有 7 项不动） | DEV |
| `docs/missions/Q05-DOCS-01/PACKET.md` | 本文件（Review 写） | Review |
| `q05-kvm/agent/q05kvm/**`、`q05-kvm/kvm`、`web_console.html`、`.github/**`、`docs/remote-ops.md`、`docs/HARDWARE_ASSUMPTIONS.md`、历史评审/playbook/RECAP、`docs/missions/Q05-ISSUES-01/`、`docs/missions/Q05-SHOT-01/` | **不改** | — |

### 1.5 2026-12-03 证据更新（Decision addendum Q05-32-D1a）

human-owner 于 2026-12-03 在本机**手动点击「截图」并粘贴**，确认可用、好用。该证据推翻 2026-12-02 的「真机 E2E 豁免」结论：截图能力由 `⚠️ 未验证` 升级为 **`✅ 已验证`（真机，2026-12-03，human-owner 手动点击/粘贴）**。

- **证据**：issue #29 补充评论 <https://github.com/OOOm/q05-kvm/issues/29#issuecomment-7366857653>；issue #32 EVIDENCE 评论 <https://github.com/OOOm/q05-kvm/issues/32#issuecomment-7366861404>。
- **历史不重写**：`docs/missions/Q05-SHOT-01/LEDGER.md` 是时点记录，保留其「E2E 豁免」原文；**以 issue #29 补充评论与本 Packet 为准**，不修改历史台账。
- **状态升级 ≠ 删除风险说明**：回退下载、`#log` 文案（`已复制 …` / `剪贴板不可用，已下载 PNG（…）` / `截图失败：…`）、无信号占位帧标注、浏览器权限差异，仍必须写进 `guide/web-console.md#screenshot` 与 `troubleshooting#screenshot`。
- **单一事实源**：截图状态由 `product/overview.md#capability` 拥有；根 README 能力摘要与 `faq.md` 只复述一行（✅ + 证据），不另立状态。
- **Verify-Plan 影响**：`Q05-32-V1` 的 F12 与三态验收按本 addendum（`Q05-32-V1a`）执行；`test_docs_links`/链接/文档契约不变。

---

## 2. Verify Plan `Q05-32-V1`

**Result: `APPROVE`**
**May implementation start: `yes`**

前提：Q1–Q6 已裁决、DOC-PLAN 的事实错误已纠正（§2.2）、门禁形态可执行、无未决产品问题。

### 2.1 精确命令与期望

```bash
# 仓库根。0) 链接门禁（严格模式：22 个文件必须存在 + 链接/锚点/图片检查）
python3 tools/check_docs_links.py
# 期望：逐文件 ok；`checked=… broken=0 missing_anchor=0`；exit 0

# 1) 门禁自检：内置坏链接夹具必须被识别（防止「永远绿」的空门禁）
python3 tools/check_docs_links.py --self-test
# 期望：`self-test ok`；exit 0

# 2) 文档门禁测试（既有 7 项 + 新增 1 个 = 8 项）
python3 tools/run_tests.py --only test_docs_links --timeout 300
# 期望：ok test_docs_links.py；脚本内 `✅ 全部通过（8 项）`；compileall OK；exit 0

# 3) 全量离线 + compileall
python3 tools/run_tests.py
# 期望：N passed, 0 failed, 0 timed out；compileall OK；exit 0

# 4) secret 扫描（新增文档不得引入高置信串）
python3 tools/scan_secrets.py
# 期望：无 FAIL 级命中；exit 0

# 5) 范围反查（只允许 §1.4 的路径）
git diff --name-status origin/main...HEAD
# 期望：仅 docs/** 新增、8 个入口 M、tools/check_docs_links.py A、test_docs_links.py M、mission 文档

# 6) CI
gh pr checks <PR>
# 期望：tests pass、secrets pass
```

`--allow-missing` 仅供 **B0–B4 人工自检**使用；**B5 起测试与 CI 只跑严格模式**，测试里不得保留「strict 失败再回退 `--allow-missing`」的 fallback（否则缺篇目/断链会被掩盖）。B0 已按 Owner 指令追加第 8 个 check（commit `c241545`）；Packet 原计划 B5 才加，现改为 **B0 加、B5 保留并改 strict-only**。

### 2.2 DOC-PLAN §7.3 F1–F12 独立复核（含纠正）

| # | DOC-PLAN 声明 | 复核结果 | 证据 |
|---|---|---|---|
| F1 | 8 个路由：`/`、`/index.html`、`/ws`、`/raw`、`/frame.jpg`、`/stream.mjpg`、`/status`、`POST /input` | ✓；补充：未知路径 404、非 GET/POST 405（`Allow: GET, POST`） | `web.py:645-719`、`924-974` |
| F2 | `/frame.jpg`：`w=0`、`q=60`、`sharp`、`fmt` 取 `jpg`/`png` | ✓；补充：`w=max(0,w)`、`q` 夹到 30–100、`sharp` 取值 0/1/2 | `web.py:629-643` |
| F3 | `/input` 的 `kind` 枚举 **12 种** | **✗ 13 种**：key、click、move、down、up、scroll、hscroll、release、combo、reset、usbswitch、usbstatus、rgb；未知 kind → `ok:false`，HTTP 400（WS 回 `{"type":"error"}`） | `web.py:322-376` |
| F4 | 认证顺序 Host → Origin → Cookie；GET 免 Origin | ✓；GET 只是允许**缺失** Origin，带了不合法 Origin 仍 403 | `web.py:564-583` |
| F5 | 仅回环 Host；`GET /` 免令牌下发 HttpOnly Cookie | ✓；Cookie 属性 `HttpOnly; SameSite=Strict; Path=/`，**无 Secure**（HTTP 回环） | `web.py:49-58`、`585-608` |
| F6 | `/ws` 单连接（429）；payload 上限 64KB（超限 413） | **部分 ✗**：64KiB 是 WS 帧上限，超限**关闭码 1009**；**`POST /input` body >64KiB 才是 413**；`/raw` 无单连接限制 | `web.py:41`、`651-670`、`748-788`、`924-960` |
| F7 | `/raw` 每帧 4,147,200 B、WS 分片头、3s 发送超时 | ✓（**1080p 时**）；措辞改为「单个 binary WS 消息，>65535B 用 64 位长度头」 | `web.py:748-782` |
| F8 | 16 个工具与 READ/INPUT/DANGEROUS 分级 | ✓：7 read / 2 input / 7 dangerous | `policy.py:34-58` |
| F9 | `./kvm`：默认 + native/fast/safe/max/stop/status/log/check/probe；`Q05_PORT` | ✓；补充：`max` ≡ `native`（帮助里的「✦ 极致」按钮已不存在）、`start` 兼容别名、`probe` 会先停服务、`log [N]` 默认 40 | `kvm:9-14`、`45`、`110-119`、`245-270` |
| F10 | `q05kvm.cli` 12 个子命令 | ✓ | `cli.py:31-58` |
| F11 | `run_agent.py` **6** 个环境变量 + `Q05_NONINTERACTIVE` | **✗ 7 个**：`Q05_BASE_URL`、`Q05_API_KEY`、`Q05_MODEL`、`Q05_MAX_STEPS`、`Q05_CAMERA`、`Q05_SHOTS`、`Q05_NONINTERACTIVE` | `run_agent.py:79-98` |
| F12 | 截图：源分辨率、`fmt=png&w=0`、回退下载、无信号标注 | ✓ 行为；**✅ 已验证（真机，2026-12-03，human-owner 手动点击/粘贴）** | `web_console.html:861-954`；issue #29 补充评论；`docs/missions/Q05-SHOT-01/LEDGER.md`（时点记录，见 §1.5） |

**追加复核（DOC-PLAN 未列，实现必须写对）：**

| # | 事实 | 证据 |
|---|---|---|
| F13 | `tools/run_tests.py` 有 **7** 个开关：`--fail-fast`、`--only`、`--exclude`、`--list`、`--timeout`、`--python`、`--require-node`；退出码 0/1/2 | `tools/run_tests.py:120-131`、`205-207` |
| F14 | `test_docs_links.py` 现有 **7** 项（node 存在时；DOC-PLAN 的 7 正确）；新增 1 个后为 8 | `tests/test_docs_links.py:35-86` |
| F15 | `/status` 顶层 8 键：`events`、`last_error`、`size`、`fps`、`no_signal`、`write_ms`、`raw_clients`、`capture`；`capture` 含 13 个子键（`width/height/fps/fps_*`、`watchdog`、`frames`、`pixel_format`、`fourcc`、`heals`），无摄像头时可为 `null` | `web.py:685-716` |
| F16 | 控制台控件：顶栏 = 状态点/连接状态/fps/版本/截图/捕获键盘/设置/log；设置面板 = 5 个组合键、滚动灵敏度、灯、1:1、放大(FSR 5 档)、原始模式、JPEG 质量；**无「重置 MCU」、无 USB 路按钮** | `web_console.html:50-96` |
| F17 | `./kvm max` 分发到 `native`；帮助文本「另需在页面上点『✦ 极致』」已过时 | `kvm:45`、`249`、`263` |
| F18 | `run_agent.py` 的审批：`Q05_NONINTERACTIVE=1` 或非 TTY 时用 `NonInteractiveApprover`，否则 `TTYApprover`；审计路径默认 `./logs/agent-audit.jsonl`（`Q05_AUDIT_LOG` 可改） | `run_agent.py:90-97`；`policy.py:192` |

### 2.3 链接 / 锚点 / 二进制检查（`tools/check_docs_links.py` 契约）

- **形态**：纯标准库、离线、不联网、Python ≥3.12；仿 `tools/scan_secrets.py` 的逐文件输出 + 汇总 + 退出码 0/1。
- **扫描集（22 个文件，缺一即 FAIL）**：§1.4 的 8 个入口 + 14 篇 docs（含 `docs/README.md`）。
- **denylist（不扫描，只作为链接目标）**：`docs/missions/**`、`docs/remote-ops.md`、`docs/HARDWARE_ASSUMPTIONS.md`、`docs/Q05_CODE_REVIEW_*`、`docs/*.html`、`q05-kvm/attic/**`、`sessions/**`、`**/.venv/**`、`**/node_modules/**`。
- **解析规则**：
  1. 先剥掉围栏代码块（```）与行内代码，再找 `](target)`；**禁止** reference-style 链接（新文档只用内联链接）。
  2. 外链（`http(s)://`、`mailto:`）只做语法跳过，不联网；`<https://…>` 自动链接跳过。
  3. 站内目标必须是相对路径；出现 `/` 开头、`file://`、`/Users/` → FAIL。
  4. 目标必须存在（文件或目录）；`target.md#frag` 的 `frag` 必须在目标文件中匹配**显式** `<a id="frag"></a>`——**不接受**中文标题 slug（避免 GitHub slug 规则漂移）。
  5. 图片：**先剥围栏代码块与行内代码**，再判 `![`/`<img`——代码示例里的图片语法不算；剥后正文不得出现图片语法。`docs/` 下不得存在任何图片文件（png/jpg/jpeg/gif/svg/webp/bmp）。
  6. 失败输出 `FAIL <path>:<line> <reason>`；汇总 `checked=N broken=0 missing_anchor=0`；exit 0/1。
- **`--self-test`**：在 `tempfile` 里造「1 条有效 + 1 条坏链」夹具，扫描器必须报出坏链；否则 exit 1。不得写仓库。
- **`--allow-missing`（B0–B4 人工自检专用）**：缺失的 docs 扫描文件打印 `SKIP`；链接指向尚未创建的 14 篇 docs 时记 `pending` 并打 `WARN`、不失败；**入口缺失、其它目标缺失、锚点/绝对路径/图片问题仍然 FAIL**。严格模式完全不受影响。B5 起只跑严格模式。
- **接入**：`test_docs_links.py` 的 1 个 `check()`（B0 已加，既有 7 项不改）：check 内跑 `[sys.executable, tools/check_docs_links.py]`（**严格模式，无 `--allow-missing`**）与 `… --self-test`，两次 returncode 均为 0 才通过。

> **B5 必须修（阻断）**：当前 `test_docs_links.py` 在 strict 失败后回退 `--allow-missing`，这是 B0 的临时口径，**B5 必须删除 fallback，改为 strict-only**；`--allow-missing` 不得出现在测试、CI 或最终验收命令里。

### 2.4 人工验收（不触碰真机）

1. `wc -l`：根 `README.md` ≤90；`q05-kvm/README.md` ≤95；`agent/README.md` ≤90；`BRIDGE.md`/`TERMINAL.md` ≤14；`firmware/README-bInterval-patch.md` ≤12。
2. 5 条阅读路径逐条走：从 `docs/README.md` 点起，每条 ≤5 跳，终点均为实际文件（§5.1）。
3. `docs/README.md` 状态表 14 行与磁盘文件一一对应；术语表 ≥15 条。
4. 入口残留旧说法 grep（§7 矩阵给出命令）均为空。
5. `git diff --name-only origin/main...HEAD` 不含任何禁止路径。

### 2.5 触发 `REVISE` / `REJECT` 的条件

- 改产品代码/`kvm` 脚本/`web_console.html`/CI/`test_docs_links.py` 既有断言 → `REVISE`。
- 新增二进制图片、网站/Pages、英文版、第 15 篇文档 → `REVISE`。
- 历史文档被改（`remote-ops`、`HARDWARE_ASSUMPTIONS`、评审/playbook/RECAP、已关闭 mission）→ `REVISE`。
- 链接门禁被绕过：测试保留「strict → `--allow-missing`」fallback、`--allow-missing` 出现在 CI/最终验收、self-test 缺失、锚点靠中文 slug 通过 → `REVISE`（B5 的 fallback 未删是**阻断项**）。
- 事实与 §2.2/§2.3 冲突（如 F3 仍写 12 种、**截图仍写 ⚠️ 或缺少 2026-12-03 证据**）→ `REVISE`。
- 搬迁丢内容（原入口有、新文档没有、也没有明确「删除理由」）→ `REVISE`。
- 需要改 Manifest/验收边界 → 停手升级，不给 APPROVE。

---

## 3. 文件契约（14 篇）

每篇：唯一 H1；篇首面包屑；篇尾 `## 相关`（≤3 链接）；必须锚点用 `<a id="…"></a>` 紧贴 H2；状态三态见 §5.4。

| 文件 | 目的 | 必须覆盖 | 不得覆盖 | 主写者 |
|---|---|---|---|---|
| `docs/README.md` | 文档地图 + 导航 | 5 条阅读路径（§5.1）；14 篇状态表（`稳定`）；术语表 ≥15 条（必含：采集框、被控端、主控端、控制台、原始模式(YUY2)、JPEG 通道(MJPEG)、放大(FSR)、1:1 显示、占位帧、无信号、截图、回环地址）；历史/证据索引（`remote-ops.md`、`HARDWARE_ASSUMPTIONS.md`、评审/playbook/RECAP、两个已关闭 mission 目录）；写作/链接规范摘要 | 任何产品细节 | DISC |
| `docs/product/overview.md` | 产品是什么/给谁/能做/不做 | `what`、`capability`（§5.4 的 10 行状态表）、`non-goals`（框选、服务端存图、跨机剪贴板、远程访问、发版）、硬件前提（Q0.5 + USB3 线 + HDMI）、当前状态入口 | 安装步骤、API 参数、排障动作 | DISC |
| `docs/getting-started.md` | 从零到第一次看见画面 | `prepare`（3 样东西）、`wire`（三根线 + 免驱）、`flash`（拆壳/ISP/识别/写入/校验哈希）、`run`（`./kvm` + 打开页面）、`python`（venv + lock）、`risk`（不可逆但不会变砖、`Win+P`）、摄像头权限（TCC 跟进程） | 固件来历/重编译、完整排障表 | DISC |
| `docs/guide/web-console.md` | 每个控件干什么 | `start`（`./kvm`；`start.sh` 兼容）、`controls`（顶栏 vs 设置面板，按 §2.2 F16 写）、键鼠/滚轮/组合键/灯/1:1/FSR/原始模式/JPEG 质量、`screenshot`（行为 + 回退 + 无信号标注 + **✅ 已验证 2026-12-03**）、`errors`（`#log` 文案与 `JS-ERR`）、`no-signal` 占位帧 | 服务端线程/编码实现、USB 路由 UI（不存在） | DISC |
| `docs/guide/agent.md` | Python 直控 | `why`、`doctor`（六段）、`verify`（三步验证 + 真操作）、`integrate`（A 内置循环 / B 框架）、`text-tools`（5 个文字原语）、`tools`（16 个工具 + 7/2/7 分级）、`approval`（审批/审计/`Q05_NONINTERACTIVE`/`Q05_AUDIT_LOG`）、坐标链（被控分辨率 = 采集分辨率 = `screen_size`）、ASCII 限制 + 中文走外部剪贴板 | 终端/聊天/邮件通道细节 | DISC |
| `docs/guide/channels.md` | 四条非点击通道 | `overview`（可靠性排序表）、`terminal-frame`（帧格式/两端/带宽）、`chat-sentinel`（哨兵/稳定判定/坑/安全提醒）、`qr`（400B/块、EC=L、~16KB/s，标 🔧）、`mail`（外部/计划，链 `remote-ops.md` 与 `PROVISION.md`，不得给本仓可执行 mailbridge 命令） | 外部项目源码/部署单全文 | DISC |
| `docs/architecture.md` | 拓扑与四条链路 | `topology`（Mac/Q0.5/MS2131/CH582F/SL2.1s，图只此一份）、`video`（YUY2/MJPEG/AVF/signal/fps，1080p60 实测表 + 2026-11 来源）、`input`（WS→HID、3ms 节流、30ms 最短按住、1ms bInterval、6KRO、CapsLock）、`web`（ThreadingHTTPServer、`/raw` feeder 线程、`/ws` 单连接）、`auth`（只画调用链，细节链 http-api/security）、`no-signal`（3 帧判定 + 占位帧）；A6–A8 处标 ⚠️ + 编号（A9-1 在 security） | 操作步骤、参数全集 | DISC |
| `docs/reference/protocol.md` | 二进制协议权威表 | `vendor-packet`（10B：cmd + 9B；命令码 0x01/0x02/0x03/0x04/0x05/0x07/0x6F；VID/PID/EP）、`keymap`（US ASCII → HID Usage ID；6KRO；不支持中文）、`terminal-frame`（`BEGIN n LINES m`、`L001\|sha256[:8]\|text`、`GET`、96 字符折行）、`qr-payload`（manifest + data + 400B/块） | 部署/参数/性能取舍 | DISC |
| `docs/reference/http-api.md` | HTTP/WS 契约 | `routes`（8 路由 + 404/405）、`frame`（`w/q/sharp/fmt`、PNG）、`status`（F15 全字段 + null 语义）、`input`（13 种 kind + 400/413/415）、`auth`（Host→Origin→Cookie、401 原因码）、`ws`（`/ws` 单连接 429；`/raw` 无单连接限制；WS 超限 close 1009）、`errors`（`no_cookie`/`stale_cookie`/`bad_host`/`bad_origin`/`too_many_ws`/`too_large`/`bad_content_type`/`bad_method`） | 实现细节、性能取舍 | DISC |
| `docs/reference/cli.md` | 命令查表 | `kvm`（10 种入口 + `start` 别名 + `max`≡`native` 与过时帮助提示 + `probe` 先停服务 + `log [N]` + `Q05_PORT`）、`cli`（12 子命令 + 全局 `--camera/--size`）、`scripts`（`run_agent.py`/`run_bridge.py`/`run_terminal.py`/`windows/kvm_repl.py`）、`env`（14 个环境变量：`Q05_PORT/FPS/BACKEND/FOURCC/PYTHON/LINK_SIM_TIMEOUT/BASE_URL/API_KEY/MODEL/MAX_STEPS/CAMERA/SHOTS/NONINTERACTIVE/AUDIT_LOG`）、关键退出码 | 语义解释/教程 | DISC |
| `docs/operations/troubleshooting.md` | 症状 → 原因 → 动作 | `no-signal`、`fps`、`offset`（分辨率链）、`keys`（6KRO/CapsLock/全角）、`screenshot`（`截图失败：HTTP 500`/`不是 PNG`/`剪贴板不可用，已下载 PNG`/401 刷新）、`auth`（401/`reloadForAuth`）、`camera`（TCC）、`port`（8000 占用/`Q05_PORT`）、`agent-pitfalls`（移植 agent README 六坑，修正 M10）、`input-bugs`（三个真机输入 bug）、CapsLock 归属（`Toolkit.type_text`/`cli type` 会 `ensure_caps_off()`；`KVM.type_text()` 不会，需 `type_text_verified()`） | 硬件维修/返修、产品设计动机 | DISC |
| `docs/operations/security.md` | 信任边界与残余风险 | `boundary`（回环 only；Cookie 只校验 Host，A1-1 为**已知边界**而非未验证假设）、`token`（进程内存随机、HttpOnly/SameSite=Strict/Path=/、无 Secure、不进 URL/日志）、`host-origin`（400/403/401 顺序与原因码；POST 必带 Origin）、`approval`（危险工具审批/审计脱敏）、`pii`（截图=屏幕内容、`sessions/`=原始对话）、`secrets`（`scan_secrets.py` + allowlist 格式）、`mail`（外部/计划） | 渗透测试结论、绝对安全承诺 | DISC |
| `docs/development.md` | 给维护者 | `layout`（仓库结构）、`deps`（venv + lock 重生成命令）、`test-ci`（自动发现、7 个开关、`--require-node`、compileall、CI 两 job、`Q05_LINK_SIM_TIMEOUT`）、`artifacts`（`verify_artifacts.py` + `test_artifacts.py`）、`firmware`（HIDpatch 1 字节来历、SHA256）、`firmware-build`（xpack、`_zicsr`、不要用本机 GCC）、`firmware-patch`（两字节 + `2026-11-06` 已验证 + `Win+P`；**不写 8ms**）、`contribute`（文档门禁、禁止新增二进制） | 产品用法 | DISC |
| `docs/faq.md` | 高频短答 | 20 问，覆盖：要不要 Windows、能否装软件、中文、音频、远程开机、安全、6KRO、截图在哪/是否验证、必须 USB3、远程访问、进 BIOS、多标签页、macOS 权限、升级/兼容、价格、是否开源 | 长篇教程、重复数字 | DISC |

**必须提供的锚点（供入口与篇间互链；缺一即 REVISE）**

- `overview`：`what`、`capability`、`non-goals`
- `getting-started`：`prepare`、`wire`、`flash`、`run`、`python`、`risk`
- `web-console`：`start`、`controls`、`screenshot`、`errors`、`no-signal`
- `agent`：`why`、`doctor`、`verify`、`integrate`、`text-tools`、`tools`、`approval`
- `channels`：`overview`、`terminal-frame`、`chat-sentinel`、`qr`、`mail`
- `architecture`：`topology`、`video`、`input`、`web`、`auth`、`no-signal`
- `protocol`：`vendor-packet`、`keymap`、`terminal-frame`、`qr-payload`
- `http-api`：`routes`、`frame`、`status`、`input`、`auth`、`ws`、`errors`
- `cli`：`kvm`、`cli`、`scripts`、`env`
- `troubleshooting`：`no-signal`、`fps`、`offset`、`keys`、`screenshot`、`auth`、`camera`、`port`、`agent-pitfalls`、`input-bugs`
- `security`：`boundary`、`token`、`host-origin`、`approval`、`pii`、`secrets`、`mail`
- `development`：`layout`、`deps`、`test-ci`、`artifacts`、`firmware`、`firmware-build`、`firmware-patch`、`contribute`

---

## 4. 8 个入口收敛契约

| 文件 | 目标 | 必须保留 | 迁出/删除 | 必须链到 | 证据 |
|---|---|---|---|---|---|
| `README.md`（116→≤90） | 仓库门面 + 最短路径 | 标题/一句话；目录树（含 `docs/`，`q05-kvm/README.md` 描述改「入口 + 深度链接」）；安装 8 行；`./kvm` 三条命令；能力摘要 ≤3 行（截图 **✅**）；硬件速查 3 行（USB3/Win+P）；`## 文档` ≈10 行（5 条路径 + 链接） | CI 32 行 → development；能力表 7 行 → overview；硬件图 → architecture | `docs/README.md`（必须 ≥1 次）、`docs/getting-started.md`、`docs/product/overview.md` | `wc -l`；`grep -n "docs/README.md"`；grep 旧说法 |
| `q05-kvm/README.md`（240→≤95） | q05-kvm 入口 | 标题/定位 3 行；刷机最短路径 6 行；`./kvm` 启动 8 行；§5 的 **3 行 attic blockquote 逐字**（见 §4.1）+ 唯一支持路径结论；§8 5 行；§9 出处原样；`attic/webclient-webusb` 子串；无 `/Users/`、无 `Desktop/siu`、无「非 attic 行的小写 webclient」 | 接线/刷机细节、实测表、拓扑、输入轮询、无信号实现、性能取舍、hex 来历、重编译、小毛病 → docs | `docs/getting-started.md`、`docs/guide/web-console.md`、`docs/architecture.md`、`docs/development.md`、`docs/guide/agent.md`、`docs/product/overview.md` | `wc -l`；`test_docs_links`；grep 三条门禁 |
| `q05-kvm/agent/README.md`（245→≤90） | agent 入口 | 标题/一句定位；安装 3 行（lock）；`doctor` 1 行；三步验证 3 命令；`run_agent` 最简用法；16 工具 1 行 + 链接；三条通道表 5 行；`BRIDGE/TERMINAL` 链接 | 原理图、六个坑、已知边界、下一步、三个输入 bug、剪贴板块 → docs | `docs/guide/agent.md`、`docs/guide/channels.md`、`docs/operations/troubleshooting.md#agent-pitfalls`、`BRIDGE.md`、`TERMINAL.md` | `wc -l`；grep 旧说法（M9/M10） |
| `BRIDGE.md`（137→≤14） | 聊天哨兵薄入口 | 标题；是什么/何时用 3 行；3 条命令；链接 | 全部正文 → `channels#chat-sentinel` | `../../docs/guide/channels.md#chat-sentinel` | `wc -l`；grep 链接 |
| `TERMINAL.md`（172→≤14） | 终端帧薄入口 | 标题；是什么/何时用 3 行；3 条命令；链接 | 全部正文 → `channels#terminal-frame` | `../../docs/guide/channels.md#terminal-frame` | `wc -l`；grep 链接 |
| `provision/PROVISION.md`（242，不搬正文） | 外部部署单 | 正文保留；顶部 3 行声明：本仓库不含 `mailbridge/` 源码、状态 🔧 外部/计划、链接 `channels#mail`；M12/M13 两处单行修正；其余正文不动 | — | `../../docs/guide/channels.md#mail` | `sed -n 1,6p` 含「外部」；grep 无 `WebUSB 固件`/`usb-float` |
| `firmware/README-bInterval-patch.md`（80→≤12） | 补丁速查 | 标题；两字节表（0x267A/0x2693，10ms→1ms）；`已验证可用（2026-11-06）`；链接 | 描述符 dump、刷机步骤、8ms/2~4ms 旧文 → development/getting-started | `../../docs/development.md#firmware-patch`、`../../docs/getting-started.md#flash` | `wc -l`；grep 无 `8ms` |
| `ROADMAP.md`（33→≈37） | 时间线 + 下一步 | 「已完成（2026-11）」原文；「下一步」「远期」「终极目标」；末尾文档入口行；从 agent README 迁入 3 条下一步（模板匹配/动作回放/本地小模型兜底） | 不加「已完成（2026-12）」；不引用测试总数 | `docs/README.md` | diff 仅预期行；grep 无「2026-12」完成行 |

### 4.1 `q05-kvm/README.md` 门禁逐字约束（最高风险）

`test_docs_links.py` 只抽查这个文件，三条硬约束：

1. `attic/webclient-webusb` 子串必须存在（现 `q05-kvm/README.md:171`）。
2. **以下 3 行 blockquote 逐字保留**（含标点与换行）：

```
> 旧的独立 WebUSB 客户端已归档到 `attic/webclient-webusb/`，**不支持**，
> 不要再按老教程去用（它的 `relMode` 与符号输入仍是错的）。
> Android / USB-OTG 排在 v1 之后：见 #13。
```

3. 全文任何含小写 `webclient` 的行都必须同时含 `attic`（现行只有 blockquote 命中；§9 的「WebClient」是**大写 W/C**，保留原样，不得改成小写）；全文不得出现 `/Users/`、`Desktop/siu`。

### 4.2 搬迁完整性规则

- 每个被删除的章节必须有明确去向（§4 表 + DOC-PLAN §3 映射）；Review 按 `git diff` 逐段核对「删了但没搬」。
- 「不可逆/不会变砖」警告必须出现在 `getting-started#risk`；「唯一支持路径 + attic 不支持」必须留在 `q05-kvm/README.md` 与 `web-console.md`。
- 数字类事实（1080p60、4,147,200B、400B/QR、30ms、3ms、1.5s fps 窗口等）只出现在 §5.3 的 owner 文件；其他文档只链接。

---

## 5. 受众 / 导航验收

### 5.1 五条阅读路径（每条 ≤5 跳，链接必须存在）

| # | 读者 | 链路 | 跳数 |
|---|---|---|---|
| P1 | 新用户 | `docs/README.md` → `product/overview.md` → `getting-started.md` → `guide/web-console.md` → `faq.md` | 4 |
| P2 | 日常使用者 | `docs/README.md` → `guide/web-console.md` → `operations/troubleshooting.md` → `faq.md` | 3 |
| P3 | Agent 开发者 | `docs/README.md` → `architecture.md` → `guide/agent.md` → `reference/http-api.md` → `development.md` | 4 |
| P4 | 维护者 | `docs/README.md` → `development.md` → `architecture.md` → `reference/cli.md` → `operations/security.md` | 4 |
| P5 | 安全/运维 | `docs/README.md` → `operations/security.md` → `operations/troubleshooting.md` → `architecture.md#auth` → `HARDWARE_ASSUMPTIONS.md` | 4 |

### 5.2 结构规则

- 面包屑：`docs/README.md` 用 `> 上级：[仓库 README](../README.md)`；`docs/*.md` 用 `> 上级：[文档地图](README.md)`；`docs/{product,guide,reference,operations}/*.md` 用 `> 上级：[文档地图](../README.md)`。允许在上级后追加 `· 相关：[…]`（≤2 链接，DOC-PLAN §4.1 原意；B2 已采用），上级前缀必须逐字一致。
- 篇尾固定 `## 相关`，≤3 条相对链接（回程 + 1–2 条兄弟文档）。
- 每篇唯一 H1；不跳级；H2 前置 `<a id="…">`（§3 锚点表）。
- 文档状态表只允许 `稳定`/`初稿`/`计划`；合并终态 14 篇全 `稳定`（Review APPROVE 为证据）；若某篇合并时仍不完整，必须写 `初稿` 并在 PR 说明，Review 将拒绝 APPROVE。

### 5.3 单一事实源（Owner 文件）

| 事实 | 唯一 owner | 其他文件只能 |
|---|---|---|
| 路由/参数/状态码/`kind`/`/status` 字段 | `reference/http-api.md` | 链接 `#routes`/`#input`/`#status` |
| 10B 包/键位/终端帧/QR 载荷 | `reference/protocol.md` | 链接 |
| 命令/子命令/环境变量 | `reference/cli.md` | 链接 |
| 能力表（含截图状态）/硬边界/不做什么 | `product/overview.md` | 链接 `#capability`/`#non-goals`；截图状态不得另立 |
| 拓扑/视频/输入/线程 | `architecture.md` | 链接 |
| 控件语义与截图行为 | `guide/web-console.md` | 链接 `#controls`/`#screenshot` |
| 16 工具/审批/审计 | `guide/agent.md` | 链接 |
| 症状与处置 | `operations/troubleshooting.md` | 链接 |
| 信任边界/令牌/PII | `operations/security.md` | 链接 |
| 测试/CI/产物/固件补丁 | `development.md` | 链接 |
| 未验证硬件假设清单 | `docs/HARDWARE_ASSUMPTIONS.md`（历史，只链接） | 编号 + 链接 |
| 外部/历史全景 | `docs/remote-ops.md`（历史，只链接） | 链接 |
| 未来事项 | `ROADMAP.md` | 链接 |
| 词表 | `docs/README.md` 术语表 | 引用 |

### 5.4 三态标注（强制）

- `✅ 已验证`：必须有可复现证据，并写明 **证据类型（真机/离线）+ 日期 + 位置**；例：`✅ 已验证（真机，2026-11-05，docs/remote-ops.md §2.6）`、`✅ 已验证（离线，tests/test_web_auth.py）`。
- `🔧 计划`：未实现或不在本仓库（`mailbridge`、跨机剪贴板、Android、QR 出站）。
- `⚠️ 未验证`：实现存在但结论依赖真机/浏览器，仅有离线证据；必须附 `HARDWARE_ASSUMPTIONS` 编号（A6/A7/A8/A9）或对应 mission 台账链接。
- 禁止「已实现/支持」这类无状态无来源的写法；禁止把 `⚠️` 写成现状。

**能力表（`overview#capability`）冻结为以下 10 行：**

| 能力 | 状态 |
|---|---|
| 1080p60 未压缩画面（USB3） | ✅ 真机（2026-11 起；2026-12-02 issue #29 复测 1920×1080） |
| 键鼠/组合键/中文全角/拖拽/滚轮 | ✅ 真机（2026-11-05，`remote-ops` §2.6） |
| 板载灯 | ✅ 真机（2026-11-05，同上） |
| 无信号 → 占位帧 | ✅ 真机（2026-11，原 `q05-kvm/README` §3.5 → `architecture#no-signal`） |
| 一键截图 → 系统剪贴板 | ✅ 已验证（真机，2026-12-03，human-owner 手动点击/粘贴，issue #29 补充评论） |
| Web 控制面认证/回环 | ✅ 离线（`tests/test_web_auth.py`） |
| 终端帧协议 | ⚠️ 未验证（两端离线测试通过；`remote-ops` 2026-11-05 列为未验证） |
| 聊天窗口哨兵 | ⚠️ 未验证（仿真 + 真 OCR，无真机记录） |
| QR 光学通道 | 🔧 计划（`qrxfer` 有离线实现与测试） |
| 邮件 / 跨机剪贴板 / 远程访问 | 🔧 计划/外部；远程访问为**非目标** |

`HARDWARE_ASSUMPTIONS` 的 A6-1/A6-2/A7-1/A7-2/A8-1～A8-4/A9-1 一律 `⚠️` + 编号链接；A1-1 是**已知设计边界**（代码事实），不标未验证。

### 5.5 命令 / 链接 / 图片规范

- 命令块：Mac 侧 `bash`、Windows 侧 `powershell`；首行注释工作目录（`# 在仓库根目录` / `# 在 q05-kvm/agent` / `# 在被控端 Windows`）；不写 `$`、不写 `sudo`；占位符统一 `<...>`。
- 链接：只用相对路径与内联链接；禁止绝对路径、`file://`、`/Users/`、reference-style；外链 `<https://…>`；跨文件锚点必须指向显式 `<a id>`。
- 图片：**0 个新增二进制**；拓扑/流程用 Mermaid 或 ASCII，同一张图全仓仅一处（owner `architecture.md`）。
- 不引用具体测试总数（`329`/`257` 等口径不同源）：统一写「用 `python3 tools/run_tests.py --list` 查看当前清单」。

---

## 6. 写者与顺序（冻结）

| 角色 | 文件集 | 不得触碰 |
|---|---|---|
| DISC-Q05-03 | 14 篇 `docs/**`（不含 `docs/missions/Q05-DOCS-01/**`） | 8 个入口、`tools/**`、测试、产品代码 |
| DEV-Q05-03 | 8 个入口、`tools/check_docs_links.py`、`test_docs_links.py`（+1 check）、PR/证据 | 14 篇正文、`docs/missions/Q05-DOCS-01/**` |
| Owner/Review | `docs/missions/Q05-DOCS-01/**`（PACKET/LEDGER） | 交付文件 |

**批次（B0–B5）**

| 批次 | 写者 | 内容 | 验收 |
|---|---|---|---|
| B0 | DEV | `tools/check_docs_links.py`（含 `--self-test`、`--allow-missing`、严格模式）**+ `test_docs_links.py` 追加第 8 个 check**（Owner 指令，交付 `c241545`） | `--allow-missing` exit 0；`--self-test` exit 0；`--only test_docs_links` 8 项；此时 check 可含 strict→allow-missing 临时回退，**B5 必须删除** |
| B1 | DISC | `web-console`、`http-api`、`security`、`troubleshooting` | 每篇写完自跑 `check_docs_links.py --allow-missing`；REV 抽查事实口径 |
| B2 | DISC | `overview`、`getting-started`、`architecture` | 同上；锚点冻结后不再改标题 |
| B3 | DISC | `agent`、`channels`、`protocol`、`cli` | 同上 |
| B4 | DISC | `development`、`faq`、`docs/README.md`（最后画地图） | 14 篇齐；`--allow-missing` 仍可用（入口未收敛） |
| B5 | DEV | 8 个入口 + `ROADMAP` + **保留** `test_docs_links.py` 的第 8 个 check（不重复加）并**改为 strict-only**（删除 `--allow-missing` fallback）+ PR | `check_docs_links.py`（无 flag）exit 0；测试只跑严格模式；`--only test_docs_links` 8 项；全量 + compileall 绿 |

并行边界：B1–B4 期间 DEV 可准备 B5 的入口草稿，但**不得**先删入口正文（否则 B1–B4 期间链接目标不齐）；同一文件同一时间只有一个写者。

---

## 7. DOC-SYNC 矩阵

| # | 文件 | 触发 diff | 必须落地的内容 | 证据口径 |
|---|---|---|---|---|
| 1 | `README.md` | M | 目录含 `docs/`；`## 文档` 5 路径；能力摘要 ≤3 行（截图 ✅）；≤90 行 | `wc -l README.md`；`grep -n "docs/README.md" README.md`；`grep -n "截图" README.md` 含 ✅ |
| 2 | `q05-kvm/README.md` | M | ≤95 行；§4.1 三条门禁；§9 出处原样；链接 docs 6 处 | `wc -l`；`grep -c "attic/webclient-webusb"`≥1；`grep -n "webclient" \| grep -v attic` 空；`grep -n "/Users/"` 空；`test_docs_links` 绿 |
| 3 | `q05-kvm/agent/README.md` | M | ≤90 行；安装/doctor/三步/16 工具/三通道表；无 M9/M10 旧说法 | `wc -l`；`grep -n "WebUSB 固件\|浏览器 WebClient"` 空；链 docs 3 处 |
| 4 | `q05-kvm/agent/BRIDGE.md` | M | ≤14 行；`channels#chat-sentinel` | `wc -l`；`grep -n "channels.md#chat-sentinel"` |
| 5 | `q05-kvm/agent/TERMINAL.md` | M | ≤14 行；`channels#terminal-frame` | `wc -l`；`grep -n "channels.md#terminal-frame"` |
| 6 | `q05-kvm/provision/PROVISION.md` | M | 顶部 3 行声明；M12/M13 修正；正文其余不变 | `sed -n 1,6p` 含「外部」；`grep -n "WebUSB 固件\|usb-float"` 空；diff 仅声明 3 行 + 2 行修正 |
| 7 | `q05-kvm/firmware/README-bInterval-patch.md` | M | ≤12 行；两字节表；`2026-11-06`；链 development | `wc -l`；`grep -n "8ms\|2~4ms"` 空 |
| 8 | `ROADMAP.md` | M | 文档入口行；3 条下一步；无「已完成（2026-12）」 | `grep -n "docs/README.md"`；`grep -n "2026-12"` 空；新增 ≤5 行 |
| 9 | `docs/README.md` | A | 地图/5 路径/14 行状态表/术语表/历史索引；全部 14 篇可达 | `check_docs_links.py`；`grep -n "](.*\.md" docs/README.md` 行数 ≥14；人工走 §5.1 |
| 10 | `docs/**` 其余 13 篇 | A | 每篇 H1/面包屑/`## 相关`/§3 锚点；按 §3 内容边界 | `check_docs_links.py`；`ls docs/README.md docs/{product,guide,reference,operations}/*.md docs/{getting-started,architecture,development,faq}.md` 计数 = 14；逐篇 Review |
| 11 | `tools/check_docs_links.py` + `test_docs_links.py` | A + M(+1，B0 已加) | B5 改 strict-only、无 `--allow-missing` fallback；既有 7 项不动；8 项 | `python3 tools/check_docs_links.py`；`--self-test`；`--only test_docs_links` 显示 8 项；`grep -n "allow-missing" test_docs_links.py` 为空 |
| 12 | 历史/证据文档（不变行） | 无 diff | `docs/remote-ops.md`、`docs/HARDWARE_ASSUMPTIONS.md`、`docs/Q05_CODE_REVIEW_2026-12-01.*`、`docs/*PLAYBOOK.html`、`q05-kvm/RECAP.html`、`docs/missions/Q05-ISSUES-01/**`、`docs/missions/Q05-SHOT-01/**`、`q05-kvm/attic/**` | `git diff --name-only origin/main...HEAD \| grep -E 'remote-ops\|HARDWARE_ASSUMPTIONS\|Q05_CODE_REVIEW\|PLAYBOOK\|RECAP\|missions/Q05-ISSUES\|missions/Q05-SHOT\|attic'` 为空 |

`docs/remote-ops.md` 的现存断链（`](mailbridge/)`、`](q05-kvm/)`、`](remote-hub/)`，见 L28、L196）**只排除、不重写**：`check_docs_links.py` denylist 排除该文件；`docs/README.md` 只做文件级链接。

---

## 8. 风险 / 停止条件 / 回滚

| ID | 风险 | 对策 |
|---|---|---|
| R1 | 断链/锚点漂移（22 文件 + 5 路径） | B0 先落脚本；跨文件锚点只认显式 `<a id>`；每批自跑；self-test 防「空门禁」 |
| R2 | 双源：README 与 docs 各写一份事实 | §5.3 单一事实源；入口只留「最短路径 + 链接」；Review 按表反查 |
| R3 | README 搬丢内容 | §4 映射 + `git diff` 逐段核对；「不可逆/attic/唯一支持路径」三项为必保留 |
| R4 | 触发既有门禁 | §4.1 三条硬约束；`test_docs_links` 必须绿；`webclient` 大小写陷阱 |
| R5 | 历史文档误改 | `git diff` 反查 §7 第 12 行；只读清单进 PR |
| R6 | 三态误标（把截图降级成 ⚠️，或把未验证项写成 ✅） | §5.4 + §1.5 证据更新；Review 逐条对证据（`HARDWARE_ASSUMPTIONS` / issue #29） |
| R7 | 范围膨胀（第 15 篇、顺手修代码、加图片） | §9 禁止清单；发现即停手 |
| R8 | 工作量（≈1800–2400 行） | B1–B4 每批 2–4 篇；批内自检后再交 Review |
| R9 | 中文锚点 slug 不可移植 | 显式英文 id；脚本不接受 heading slug |
| R10 | 本机验收边界被误解 | 全文只做离线检查；不点产品 UI、不截屏、不碰剪贴板/硬件 |

**停止条件（任一命中即停手回报 Owner-Agent）**

1. 必须改产品代码（`q05kvm/**`、`kvm`、`web_console.html`）才能让文档与代码一致；
2. 必须重写历史/证据文档（`remote-ops`、`HARDWARE_ASSUMPTIONS`、评审/playbook/RECAP、已关闭 mission）；
3. 必须新增第 15 篇、新增二进制、网站/Pages/英文版；
4. 必须改 CI workflow 或既有 7 项 `test_docs_links` 断言；
5. `check_docs_links.py` 必须扩大 denylist 才能通过（说明有不该断的断链）；
6. 行数上限与「必须保留」冲突，需要砍内容；
7. 需要本机真机验收（owner 已明确不做）。

**回滚**：docs-only，无运行时代码/数据迁移。`git revert <merge commit>` 即可；不涉及服务重启、固件、CI 配置。

---

## 9. Nothing else（禁止清单）

- 不改 `q05-kvm/agent/q05kvm/**`、`q05-kvm/kvm`、`start.sh`、`web_console.html`、`q05-kvm/agent/tests/**`（`test_docs_links.py` 的 1 个 check 除外）。
- 不改固件 `*.hex`、`SHA256.txt`、`_broken/**`；不改 `.github/**`。
- 不动 `sessions/**`、`.venv/**`、`attic/**`（只链接）、凭据、仓库可见性、git 历史。
- 不重写 `docs/remote-ops.md`、`docs/HARDWARE_ASSUMPTIONS.md`、`docs/Q05_CODE_REVIEW_2026-12-01.*`、`docs/*PLAYBOOK.html`、`q05-kvm/RECAP.html`、`docs/missions/Q05-ISSUES-01/**`、`docs/missions/Q05-SHOT-01/**`。
- 不新增第 15 篇文档、不新增图片/截图、不做网站/GitHub Pages/英文版/发版。
- 不把未验证能力写成现状；不引用测试总数；不把外部项目命令写成本仓库可执行命令。
- 不执行本机真机验收（不点击产品 UI、不截屏、不碰剪贴板/硬件）。
- 不修改本 PACKET（实现中发现契约不成立 → 停手，由 Review 出新版本）。

---

## 10. Patch 复核清单（给后续 Review）

- [ ] `git diff --name-status origin/main...HEAD` 仅含 §1.4 路径；历史文档零 diff。
- [ ] 14 篇齐全；`docs/README.md` 状态表 14 行；5 条路径 ≤5 跳且链接存在。
- [ ] 每篇 H1 唯一、面包屑（`> 上级：[文档地图](…)` 前缀逐字；可追加 `· 相关：…`）、`## 相关`、§3 锚点齐全；跨文件锚点均为显式 `<a id>`。
- [ ] `python3 tools/check_docs_links.py` 与 `--self-test` 均 exit 0；`--only test_docs_links` 8 项 pass；`test_docs_links.py` **只跑 strict**、无 `--allow-missing` fallback。
- [ ] `q05-kvm/README.md` 三条门禁逐字满足；`README.md` 能力摘要截图 ✅（带 2026-12-03 证据）。
- [ ] §2.2 的 F1–F18 在文档中无错误（尤其 F3=13 kind、F6 1009/413 区分、F11=7 env、F14=7→8 断言）。
- [ ] M1、M3–M14 在迁移后的入口/新文档中不再出现（PROVISION 两处已改）；M2 保持 ✅ 且带 2026-12-03 证据。
- [ ] §4 入口行数达标；每个删除章节都有去向；「不可逆/attic/唯一支持路径」保留。
- [ ] `ROADMAP` 无 2026-12 完成行；3 条下一步已迁入。
- [ ] DOC-SYNC 12 行逐条有证据；`scan_secrets` 无 FAIL；`gh pr checks` 2/2 pass。
- [ ] 无新增二进制、无产品代码 diff、无外部项目命令冒充仓库命令。
- [ ] PR 写明「未做真机验收（owner 边界）」与剩余风险。

---

## 11. 证据（本次冻结前的只读核对）

复核时间 2026-12-03（Asia/Shanghai），分支 `docs/Q05-DOCS-01/32-product-docs` head `569c589`（相对 `main@8b23838` 仅新增 5 个 mission 文档）；未改任何文件、未提交、未发评论、未执行本机验收。

1. 文档体量：`wc -l` → 根 README 116、`q05-kvm/README.md` 240、`agent/README.md` 245、`BRIDGE.md` 137、`TERMINAL.md` 172、`PROVISION.md` 242、`firmware/README-bInterval-patch.md` 80、`ROADMAP.md` 33、`docs/remote-ops.md` 290、`docs/HARDWARE_ASSUMPTIONS.md` 182、`tests/test_docs_links.py` 88。
2. 链接基线：对 8 个入口做只读链接模拟（`](…)` 相对路径解析）→ 0 断链；仓库内 `.md` 无 reference-style 链接，无站内 fragment 链接（除 node_modules 未跟踪内容）。
3. 图片：`git ls-files` 的 `docs/` 下 0 个图片；`docs/` 当前只有 md/html 与 mission 文档。
4. `docs/remote-ops.md` 现存断链实测：L28 `](mailbridge/)`、`](q05-kvm/)`；L196 `](remote-hub/)` —— 从 `docs/` 解析均不存在（保持原样，denylist 排除）。
5. 门禁基线：`test_docs_links.py` 8 处 `check()` 调用（node 存在时执行 7 项、缺失时 6 项）；`q05-kvm/README.md` 当前唯一含 `webclient` 的行是 L171（含 `attic`）；全文无 `/Users/`、无 `Desktop/siu`。
6. 代码事实复核：`web.py` 路由/`_quality`/`_guard`/`_send`/`/status`；`handle_input` 13 种 kind；`policy.py` 16 工具（7/2/7）；`cli.py` 12 子命令；`kvm` 10 入口 + `max`≡`native` + `probe` 先停服务；`run_agent.py` 7 环境变量；`run_tests.py` 7 开关；`test_docs_links.py` 7 项（node 存在时） —— 逐条见 §2.2。
7. 环境：`python3` 3.14.7；`node v24.21.0`；`run_tests.py` 优先使用 `q05-kvm/agent/.venv/bin/python`。
8. 现状文档中的旧事实：M1、M3–M14 均已定位到具体行（§1.3），其中 M11 的「8ms」与 `web_console.html:574` 的 3ms 冲突已确认；M2 已由 2026-12-03 证据更新（§1.5）取代，不再是缺陷。
9. 截图证据：issue #29 补充评论（human-owner 手动点击/粘贴，2026-12-03）与 issue #32 EVIDENCE 评论；`docs/missions/Q05-SHOT-01/LEDGER.md` 保留为时点记录，不重写。
