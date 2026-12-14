# Mission Q05-ISSUES-01

## Objective

在 OOOm/q05-kvm 上按批准批次完成并关闭 8 个代码评审 issue：#1 控制面认证、#5 依赖可复现、#10 一键测试与 CI 门禁、#6 USB 写超时幂等、#7 鼠标状态模型、#8 AVFoundation FPS、#9 危险动作审批、#11 发布清单。#3 保持 DEFER，#13 保持 Post-v1 不实现。

## Repository

- Provider: github
- Repository: OOOm/q05-kvm
- Base ref: main
- Mission type: bugfix
- Risk: medium
- Autonomy: A2

## Language and time

- User language: zh-CN
- Git artifact language: zh-CN
- Code comments: match-file
- Protocol tokens: en
- Timezone: Asia/Shanghai
- Date format: ISO-8601

## Scope

### Allowed paths

- q05-kvm
- docs
- .github
- tools
- README.md
- ROADMAP.md

### Forbidden paths and actions

- sessions
- q05-kvm/firmware/*.hex
- q05-kvm/agent/.venv
- git history rewrite
- repo visibility
- credentials

### Non-goals

- sessions/ 与会话历史清理（#3 业主已延期，发布前硬门槛）
- Android/WebUSB 客户端重建（#13 Post-v1）
- 改写 git 历史、修改仓库可见性、轮换凭据
- 恢复远程访问模式或新增 --allow-remote
- 需要真机硬件的 E2E（无硬件时只跑离线测试并在 PR 注明）

## Team

- Owner-Agent: ORCH-Q05-02
- Discovery: DISC-Q05-02
- Review: REV-Q05-02
- Parent Developer: DEV-Q05-02
- Developer Sub-Agents: DEV-Q05-02-SUB-1 (narrow-task-implementer)
- Communication topology: owner-agent-hub
- Sub-Agents report to: parent developer
- Maximum recursion depth: 1

## Acceptance

- #1 #5 #6 #7 #8 #9 #10 #11 各自合并一个 PR 并关闭
- #12 tracking issue 补齐最终台账后关闭
- #3 与 #13 保持打开并记录状态
- main 上离线回归全绿，#10 落地后 CI 门禁为绿
- 任何令牌、Cookie 或个人信息不进入日志、PR 正文与提交说明

## Approval

Status: **approved by human-owner (2026-12-02, Asia/Shanghai)**.

Confirmed items:

1. team configuration `ORCH-Q05-02 / DISC-Q05-02 / REV-Q05-02 / DEV-Q05-02 (+1 按需子代理)`;
2. locale `zh-CN` artifacts with English protocol tokens, `Asia/Shanghai`, ISO-8601;
3. autonomy `A2` envelope，按 issue 细分见下表；
4. scope 与 non-goals 见上。

## 批次计划

| 批次 | Issue | 内容 | 依赖 |
|---|---|---|---|
| B0 | #1 | 修 413 flaky 用例、连跑 10 次、全量回归、评审、合并 PR #16 | 无 |
| B1 | #5 → #10 | 依赖清单补全；一键测试入口 + CI 门禁 | #5 先于 #10 |
| B2 | #6 + #7 | USB 写超时幂等 + 鼠标状态模型（共用一份状态模型） | 同一份 `device.py` 状态机 |
| B3 | #8 | AVFoundation FPS 选择与看门狗阈值 | 无 |
| B4 | #9 | 危险动作审批 + 工具白名单 | A2，需完整评审矩阵 |
| B5 | #11 | 固件/工具来源与发布清单 | 无 |
| 收口 | #12 | 台账更新后关闭 | 以上全部完成 |
| 不动 | #3 #13 | #3 保持 DEFER（发布硬门槛）；#13 保持 Post-v1 | 需重新授权才能动 |

## 按 issue 的自主级别

| Issue | 级别 | 理由 |
|---|---|---|
| #1 | A2 | 控制面认证，动攻击面 |
| #9 | A2 | 危险动作审批，动真实执行面 |
| #5 #6 #7 #8 #10 #11 | A1 | 模块内缺陷、依赖与流程改进 |

## 合并权（已批准）

- P1 项 **#1、#5**：Review 通过 + 测试全绿后，仍需 human-owner 点头才合并。
- 其余项：Review 通过 + 测试全绿后由 Owner-Agent 直接合并。
- #3 #13 不合并、不关闭。

## 质量门禁

- 每个 issue 一个分支 + 一个 PR；一个文件同一时间只有一个主写者。
- PR 必须包含：改了什么、为什么、影响范围、精确测试命令与结果、剩余风险。
- 离线回归全绿；#10 落地后以 CI required check 为准。
- 合并后必须在 `main` 上重跑相关回归（post-merge verification）。

## 收口（2026-12-02）

Mission 状态：**closed**。8 个目标 issue 全部合并关闭，`main` 上 19 个离线脚本全绿，CI 双 check 绿。

| 指标 | 结果 |
|---|---|
| 目标 issue | 8/8 关闭 |
| PR | 8 个（#16 #19 #25 #20 #21 #22 #23 #24）+ 2 个过程清理（#17 #18） |
| 未合并/未关闭 | #3（DEFER，发布门槛）、#13（Post-v1） |
| Review 打回次数 | 3（#1 上一轮遗留、#9 的 B1/B2、以及首次 CI 红后的排除方案调整） |
| 变异自检 | 每个 issue 都做，证据在对应 PR 评论 |
| Owner 抽查合并 | #1、#5（P1 规则） |

详细台账与遗留项见同目录 `LEDGER.md`。
