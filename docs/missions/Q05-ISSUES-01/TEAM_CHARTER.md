# Team Charter — Q05-ISSUES-01

## 团队

| 角色 | Agent | 一句话职责 |
|---|---|---|
| Human Owner | 项目所有者（GitHub `OOOm`） | 产品范围、合并否决权、发布与不可逆操作 |
| Owner-Agent | `ORCH-Q05-02` | 编排、路由、维护台账、按授权合并；不写代码、不审自己的设计 |
| Discovery | `DISC-Q05-02` | intake 分诊：批次顺序、依赖、是否存在"不修"的更优解 |
| Review | `REV-Q05-02` | Implementation Packet（决策 + 验收矩阵）、patch 评审、负路径、flaky |
| Parent Developer | `DEV-Q05-02` | 实现、开 PR、集成子代理产物、跑最终回归 |
| Developer Sub-Agent | `DEV-Q05-02-SUB-1`（按需） | 只在 packet 冻结后接窄任务，只向 `DEV-Q05-02` 汇报 |

## 边界

- 拥有路径：`q05-kvm/`、`docs/`、`.github/`、`tools/`、`README.md`、`ROADMAP.md`。
- 共享状态：`q05-kvm/agent/q05kvm/device.py` 的 USB/鼠标状态机（#6、#7 共用，串行写）、`web.py` 的控制面（#1）、测试入口（#10）。
- 不做：`sessions/**` 与历史清理（#3 DEFER）、Android/WebUSB（#13）、历史改写、仓库可见性、凭据、恢复远程模式。
- 停止条件：需要改 manifest（范围、角色数、自主级别）、需要碰 `sessions/`、需要真机、Review 判定设计不成立。

## 职责产物

- Discovery：一份分诊结论（写入 issue #12 评论），确认或修正批次顺序。
- Review：每 issue 一份 `Decision` + `Verify-Plan`，评审时给出 `APPROVE | REVISE | REJECT`。
- Delivery：每 issue 一个分支一个 PR，PR 内含改动、原因、影响面、精确测试命令与结果、剩余风险。
- Owner-Agent：台账（issue #12 + 本目录 `LEDGER.md`）、批次状态、合并动作。

## 沟通

- 持久总线：GitHub issue / PR / commit；评审与决策结论都落在 issue 里，不留在会话里。
- Owner-Agent 是唯一跨角色路由点；Sub-Agent 只对 Parent Developer 说话。
- 上报目标：`ORCH-Q05-02`，再由其决定是否升级给 human-owner。

## 质量

- 必须评审：是（每 issue）。
- 必须 CI：`#10` 落地后为 required check；之前以离线回归命令与结果为准。
- 合并后验证：在 `main` 上重跑相关离线回归。
- WIP 上限：Ready ≤ 3，进行中 Delivery ≤ 2，进行中 Review ≤ 2。

## 子代理规则

- 默认 0 个；只有在 packet 冻结且出现彼此不重叠的窄任务时才创建。
- 每层最多 1 个，递归深度 1，不允许多层派生。
- 用独立 worktree 或独立分支；不得与父级同时写同一个文件。
- 子代理不得开/合 PR，不得改 Mission 范围。
