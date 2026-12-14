# Team Charter — Q05-SHOT-01

## 团队

| 角色 | Agent | 一句话职责 |
|---|---|---|
| Human Owner | 项目所有者（GitHub `OOOm`） | 批准范围、语言、A1 边界；最终确认剪贴板可用 |
| Owner-Agent | `ORCH-Q05-03` | 编排、建 issue/PR、记录决策、按门合并、收口；不写实现、不审自己的设计 |
| Discovery | `DISC-Q05-03` | 产品简报：用户价值、MVP、非目标、备选方案 |
| Review | `REV-Q05-03` | DECISION + Implementation Packet + VERIFY-PLAN；patch 与 DOC-SYNC 复核 |
| Parent Developer | `DEV-Q05-03` | 单分支实现、测试、文档、PR 证据；不派生 Sub-Agent |

## 边界

- 拥有路径：`q05-kvm/agent/q05kvm/web_console.html`、`q05-kvm/agent/tests/`、`q05-kvm/README.md`、`README.md`、`docs/missions/Q05-SHOT-01/`；仅当 Packet 证明必要时才动 `q05-kvm/agent/q05kvm/web.py`。
- 共享状态：`web_console.html` 单写者（DEV-Q05-03）；测试目录新增文件不与现有测试重名。
- 不做：`sessions/**`、固件 hex、`.venv`、`attic`、历史改写、仓库可见性、凭据、远程访问模式、发版。
- 停止条件：需要改 Manifest（范围/角色/自主级别）、需要重启用户正在使用的服务、需要真实 Windows 端的跨机剪贴板、Review 判定设计不成立。

## 职责产物

- Discovery：`[TYPE=PRODUCT-BRIEF]`（issue #29 评论）：用户价值、MVP、非目标、被否方案。
- Review：`[TYPE=DECISION]`（ACCEPT/MODIFY/DEFER）、`[TYPE=VERIFY-PLAN]`、`PACKET.md`；代码评审给出 `APPROVE | REVISE | REJECT`。
- Delivery：一个分支一个 PR，PR 内含改动、原因、影响面、精确测试命令与结果、剩余风险、DOC-SYNC 矩阵。
- Owner-Agent：issue 状态、`LEDGER.md`、合并动作、`MISSION-EVIDENCE`。

## 沟通

- 持久总线：GitHub issue #29 / PR / commit；决策与评审结论都落在 issue 或 PR 评论里，不留在会话里。
- Owner-Agent 是唯一跨角色路由点。
- 本轮无 Developer Sub-Agent；`max_concurrent_agents=2` 只用于 Discovery/Review/Delivery 的串行交接。

## 质量

- 必须评审：是（每份 patch）。
- 必须 CI：是；`gh pr checks` 的 `tests` 与 `secrets` 两项全绿。
- 合并后验证：`main` 上重跑全量离线测试，并做一次真机截图→剪贴板 E2E。
- WIP 上限：Ready ≤ 1，进行中 Delivery = 1，进行中 Review = 1。
- Doc sync owner：Discovery（PM）+ Parent Developer；Review 反查；Owner-Agent 记录。
- Doc impact matrix：`PACKET.md` 中给出，合并前由 Review 按 `git diff --name-status main...HEAD` 反查。

## Developer Sub-Agents

- 已批准角色：无。
- 最大并发：2（整体；写者始终为 1）。
- 最大递归深度：1。
- 工作区隔离：单工作树串行写；不并行改同一文件。
- 文件所有权：`web_console.html` 与新增测试文件由 DEV-Q05-03 独占；Review 只读。
