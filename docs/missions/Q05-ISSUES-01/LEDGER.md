# 台账 — Q05-ISSUES-01

最后更新：2026-12-02（Asia/Shanghai）· 状态：**已收口**

## 结果总览

| Issue | 优先级 | 批次 | 决策 | Review | PR | 合并提交 | 状态 |
|---|---|---|---|---|---|---|---|
| #1 控制面认证 | P1 | B0 | Q05-1-D2 | APPROVE | #16 | `12e2dcd` | 已关闭 |
| #5 依赖可复现 | P1 | B1 | Q05-5-D1 | APPROVE | #19 | `6966252` | 已关闭 |
| #10 一键测试 + CI | P2 | B1 | Q05-10-D1 | APPROVE | #25 | `058bfb1` | 已关闭 |
| #6 USB 写超时幂等 | P2 | B2 | Q05-6-D1 | APPROVE | #20 | `c54a85b` | 已关闭 |
| #7 鼠标状态模型 | P2 | B2 | Q05-7-D1 | APPROVE | #21 | `bdf122d` | 已关闭 |
| #8 AVFoundation FPS | P2 | B3 | Q05-8-D1 | APPROVE | #22 | `5509088` | 已关闭 |
| #9 危险动作审批 | P2（A2） | B4 | Q05-9-D1 | APPROVE | #23 | `ff6f46b` | 已关闭 |
| #11 发布清单（#11a） | P3 | B5 | Q05-11-D1 | APPROVE | #24 | `3cf4ddc` | 已关闭 |
| #12 tracking | — | 收口 | — | — | — | — | 已关闭（本 Mission 结束时） |
| #3 会话/PII | P1（发布门槛） | 不做 | Q05-3-D3 DEFER | — | — | — | **保持打开** |
| #13 Android/WebUSB | Post-v1 | 不做 | — | — | — | — | **保持打开** |

## 过程中的额外改动

| PR | 提交 | 内容 |
|---|---|---|
| #17 | `c353db9` | 把混在 #16 分支上的 4 个评审/流程文档拆出来单独合并，并登记本 Mission |
| #18 | `a5e47c3` | 修 `test_docs_links`：评审文档引用的旧客户端路径改为归档位置（#17 引入的回归） |

## 质量证据

- `main` 上（`ff6f46b`）本机全量 19 个脚本全绿；CI 口径 18 项 + `compileall` 全绿。
- CI：`.github/workflows/ci.yml` 在 `macos-latest` 跑离线子集、`ubuntu-latest` 跑 secret 扫描（只扫工作树）。
- 每个 issue 都做了**变异自检**（把关键判定改坏，确认对应用例确实变红），证据写在对应 PR 评论里。
- 8 个 PR 全部经过 Review 复核；#1 与 #5（P1）在 Review APPROVE 后又经 human-owner 点头才合并。

## 未覆盖 / 留给后续

- #3 会话/PII：业主决定延期，仍是**发布前硬门槛**；本 Mission 未动 `sessions/` 与历史。
- #11b：根 `LICENSE`、上游许可证合规、SBOM、release 自动化、wchisp 上游 commit 固定。
- #10 follow-up：`test_link_sim` 在 CI 是盲区（12s 哨兵时序 flake），把它纳入需要先让超时可配置，或加 `workflow_dispatch` 全量 job；private + free 计划设不了 required checks。
- #6/#7 的真机复核（固件「绝对坐标 + HID 状态快照」假设）。
- #8 的胶水层（`setActiveFormat_`）与 `_pick_format` 打分变化的真机确认。
- #9 的 TTY 审批分支无自动化测试；`_grants` 为预留钩子（生产不可达）。
- #1 的 OS 级边界（钥匙串/系统授权）未做，当前是浏览器来源边界。
