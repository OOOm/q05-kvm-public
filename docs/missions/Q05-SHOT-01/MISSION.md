# Mission Q05-SHOT-01

## Objective

在 q05-kvm 浏览器控制台顶部工具栏新增「截图」按钮：点击后把**采集框当前帧**以无损 PNG（源分辨率 1920×1080）写入 macOS 系统剪贴板，可直接粘贴到其他应用；剪贴板不可用时回退下载。默认不改动 YUY2/WebGL 传输、不引入前端依赖、不重启服务。

## Issue and branch

- GitHub issue: [#29](https://github.com/OOOm/q05-kvm/issues/29)
- Branch: `mission/Q05-SHOT-01/29-screenshot-clipboard`
- Base: `main@6fa478c`
- Impact: `q05-kvm/agent/q05kvm/web_console.html` 前端 + 测试 + 用户文档

## Repository

- Provider: github
- Repository: OOOm/q05-kvm
- Base ref: main
- Mission type: feature
- Risk: low
- Autonomy: A1（Review APPROVE + CI 全绿 + DOC-SYNC 后由 Owner-Agent 合并）

## Language and time

- User language: zh-CN
- Git artifact language: zh-CN
- Code comments: match-file（沿用现有中文注释）
- Protocol tokens: en
- Timezone: Asia/Shanghai
- Date format: ISO-8601

## Scope

### Allowed paths

- q05-kvm/agent/q05kvm/web_console.html
- q05-kvm/agent/q05kvm/web.py（仅当 Packet 证明必要时）
- q05-kvm/agent/tests
- q05-kvm/README.md
- README.md
- docs/missions/Q05-SHOT-01

### Forbidden paths and actions

- sessions
- q05-kvm/firmware（含 hex 与产物清单）
- q05-kvm/agent/.venv
- q05-kvm/attic
- git history rewrite
- repo visibility
- credentials

### Non-goals

- 框选/区域截图
- 服务端保存截图文件
- Mac↔Windows 跨机剪贴板通道
- 改动 YUY2/WebGL 传输或采集编码
- 引入前端依赖或构建步骤
- 发版、改仓库可见性、历史改写

## Team

- Owner-Agent: ORCH-Q05-03
- Discovery: DISC-Q05-03
- Review: REV-Q05-03
- Parent Developer: DEV-Q05-03
- Developer Sub-Agents: none（0 个；单文件任务，无需并行）
- Communication topology: owner-agent-hub
- Sub-Agents report to: parent developer（本轮未启用）
- Maximum recursion depth: 1
- Max concurrent agents: 2
- Branch policy: single-worktree-serial-writer（同一时间仅一个写者）

## Approval

Status: **approved by human-owner**（2026-12-02，Asia/Shanghai）。

已确认：

1. 团队配置与语言策略；
2. 截图口径：源分辨率 1920×1080 无损 PNG；
3. A1 自主级：Review APPROVE + CI 两项全绿 + DOC-SYNC 记录后，Owner-Agent 自动合并；
4. 允许路径、禁止路径与非目标。

## Gates

- 实现前必须有记录的 `[TYPE=DECISION]`（ACCEPT）与 `[TYPE=VERIFY-PLAN]`（APPROVE，`May implementation start: yes`）。
- 合并前必须：Review APPROVE、`gh pr checks` 两项全绿、DOC-SYNC 矩阵记录、无阻塞评论。
- 合并后：`main` 上的 GitHub CI 全量回归（run `46859293105` 通过）；真机 E2E 因 human-owner 明确要求不在其电脑上验收而豁免（见 Outcome）。

## Acceptance

- 点击「截图」后系统剪贴板出现 1920×1080 无损 PNG，可粘贴到其他应用。
- 剪贴板不可用时回退下载 PNG 并提示，不静默失败。
- 前端契约测试与内联 JS `node --check` 通过；`/frame.jpg?fmt=png` 契约测试通过。
- `test_web`、`test_web_auth`、全量离线测试、compileall 全绿；CI 两 job 全绿。
- 真机 E2E：刷新页面点击截图后，用 `osascript` 取回剪贴板 PNG 并核对 1920×1080。

## Outcome

- 合并：PR #30 → `20b337d`（2026-12-02T10:15:23Z），代码 head `ec9ba30`。
- Review：APPROVE；合并后 `main` CI：run `46859293105` 两 job pass。
- DOC-SYNC：issue #29 的 `[TYPE=DOC-SYNC]` 评论（DISC 独立复核 APPROVE）。
- 真机 E2E：**human-owner 豁免，未执行**——2026-12-02 明确要求不在其电脑上验收；未做浏览器点击、剪贴板读写或截屏。残余风险：浏览器剪贴板写入/下载回退的真实行为未在本机验证；代码/契约/CI/Review 证据成立。
- 收口：issue #29 已关闭；最终证据见 `[TYPE=MISSION-EVIDENCE]`。

## Evidence

- 决策 / Packet / 验证计划：issue #29 评论 + `PACKET.md`
- 交付证据：PR #30 + `LEDGER.md`
- 合并后证据：issue #29 的 `[TYPE=MISSION-EVIDENCE]` 评论
