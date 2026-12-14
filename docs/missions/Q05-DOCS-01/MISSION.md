# Mission Q05-DOCS-01

## Objective

按 human-owner 批准的**策略 B**，在 `docs/` 下建立一套完整、可导航、与代码/配置一致的中文产品文档，并把现有 README 收敛为入口、速查与深度链接；`docs/` 成为唯一主文档集。docs-only，不改产品行为，不做本机真机验收。

## Issue and branch

- GitHub issue: [#32](https://github.com/OOOm/q05-kvm/issues/32)
- Branch: `docs/Q05-DOCS-01/32-product-docs`
- Base: `main@8b23838`
- Impact: `docs/**`、根 `README.md`、`q05-kvm/README.md`、`q05-kvm/agent/{README,BRIDGE,TERMINAL}.md`、`provision/PROVISION.md`、`firmware/README-bInterval-patch.md`、`ROADMAP.md`；可选 docs 链接校验。

## Repository

- Provider: github
- Repository: OOOm/q05-kvm
- Base ref: main
- Mission type: refactor（docs-only）
- Risk: low
- Autonomy: A0（Review APPROVE + CI 全绿 + DOC-SYNC 后由 Owner-Agent 自动合并）

## Language and time

- User language: zh-CN
- Git artifact language: zh-CN
- Code comments: match-file
- Protocol tokens: en
- Timezone: Asia/Shanghai
- Date format: ISO-8601

## Strategy

**B：`docs/` 成为唯一主文档集。**

- 新文档覆盖产品概览、上手、控制台、Agent、通道、架构、协议/API、排障、安全、开发、FAQ。
- 根 README 与 `q05-kvm/README.md` 等收敛为入口 + 深度链接 + 必要速查，不再重复大段正文。
- 现有历史/证据文档（评审、playbook、RECAP、已关闭 mission 台账、`docs/remote-ops.md`、`docs/HARDWARE_ASSUMPTIONS.md`）**只链接、不重写**。
- 不改变任何产品行为；不执行真机验收（human-owner 明确边界）。

## Scope

### Allowed paths

- `docs/README.md`、`docs/product/`、`docs/getting-started.md`、`docs/guide/`、`docs/architecture.md`、`docs/reference/`、`docs/operations/`、`docs/development.md`、`docs/faq.md`
- `README.md`、`q05-kvm/README.md`
- `q05-kvm/agent/README.md`、`q05-kvm/agent/BRIDGE.md`、`q05-kvm/agent/TERMINAL.md`
- `q05-kvm/provision/PROVISION.md`、`q05-kvm/firmware/README-bInterval-patch.md`
- `ROADMAP.md`
- `tools/check_docs_links.py`（可选链接校验）、`q05-kvm/agent/tests/test_docs_links.py`（仅扩展文档链接门禁）
- `docs/missions/Q05-DOCS-01/`

### Forbidden paths and actions

- 产品代码 `q05-kvm/agent/q05kvm/**`
- `q05-kvm/agent/tests/**`（`test_docs_links.py` 除外）
- 固件 `q05-kvm/firmware/*.hex`、`firmware/SHA256.txt`、`firmware/_broken/**`
- `sessions/**`、`q05-kvm/agent/.venv/**`、`q05-kvm/attic/**`（只链接）
- `.github/**`、发布、仓库可见性、凭据、git 历史改写
- 历史/证据文档重写：`docs/Q05_CODE_REVIEW_2026-12-01.*`、`docs/*PLAYBOOK.html`、`q05-kvm/RECAP.html`、`docs/missions/Q05-ISSUES-01/**`、`docs/missions/Q05-SHOT-01/**`、`docs/remote-ops.md`、`docs/HARDWARE_ASSUMPTIONS.md`

### Non-goals

- 改产品代码/协议/固件/CI
- 英文版、网站托管、GitHub Pages、发版
- 重写历史评审/playbook/RECAP/已关闭 mission 台账
- 真机验收或任何本机点击/剪贴板/截屏
- 把未验证能力写成既成事实

## Team

- Owner-Agent: ORCH-Q05-04（本会话）
- **产品经理 / Discovery: DISC-Q05-03**（沿用现有 agent）：文档 IA、术语、产品/使用文档主笔、MVP/非目标、DOC-SYNC
- Review: REV-Q05-03：技术准确性、链接、事实核查、DOC-SYNC 反查
- Parent Developer: DEV-Q05-03：README 收敛/搬迁、链接与测试、分支/PR；不覆盖 PM 的内容口径
- Developer Sub-Agents: none（0 个）
- Communication topology: owner-agent-hub
- Max concurrent agents: 2
- Max recursion depth: 1
- Branch policy: single-worktree-disjoint-writers（DISC 写 `docs/` 新文档；DEV 写 README/测试/PR，同一文件仅一个写者）

## Docs set（PM 在 DOC-PLAN 中细化）

```
docs/README.md                 文档地图 + 阅读路径
docs/product/overview.md       产品是什么 / 能力 / 硬件 / 边界
docs/getting-started.md        买、接线、刷机、首次运行、权限
docs/guide/web-console.md      控制台全功能（含截图）
docs/guide/agent.md            CLI / Toolkit / run_agent / 审批
docs/guide/channels.md         邮件 / 终端 / QR / 剪贴板桥（现状 vs 计划）
docs/architecture.md           硬件拓扑 / 视频 / 输入 / Web 控制面 / 认证
docs/reference/protocol.md     USB vendor 包 / 键位 / QR
docs/reference/http-api.md     /、/ws、/raw、/frame.jpg、/stream.mjpg、/status、/input
docs/operations/troubleshooting.md
docs/operations/security.md    回环 / 令牌 / Cookie / 远程限制 / 会话与 PII / 截图
docs/development.md            仓库结构 / venv / 测试 / CI / 产物校验 / 贡献
docs/faq.md
```

## Gates

- 实现前：DISC 产出 `DOC-PLAN.md`；REV 产出 `PACKET.md` + DECISION/VERIFY-PLAN（APPROVE，`May implementation start: yes`）。
- 合并前：Review APPROVE、CI `tests`/`secrets` 全绿、DOC-SYNC 矩阵记录、无阻塞评论。
- 合并后：`main` CI 全量回归；docs-only，无真机 E2E。
- 若需要改产品代码、重写历史文档、或触碰本机验收 → 停手，回 Owner/Manifest。

## Acceptance

- `docs/README.md` 能按「新用户 / 日常使用 / 开发者 / 维护者」导航到全部文档；所有内部链接有效。
- 现有 README 收敛为入口/链接/必要速查，不再重复大段内容。
- `test_docs_links` 与全量 CI（tests/secrets）全绿；可选 docs 链接校验通过。
- Review 对照代码/配置确认技术声明；DOC-SYNC 矩阵记录；不改变产品行为。
- 不执行任何本机真机验收（human-owner 边界）。

## Evidence

- DOC-PLAN / PACKET / DECISION / VERIFY-PLAN：`docs/missions/Q05-DOCS-01/` + issue #32
- 交付：PR + `LEDGER.md`
- 合并后：issue #32 的 `[TYPE=MISSION-EVIDENCE]`
