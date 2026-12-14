# Team Charter — Q05-DOCS-01

## 团队

| 角色 | Agent | 一句话职责 |
|---|---|---|
| Human Owner | 项目所有者（GitHub `OOOm`） | 批准策略 B、A0 边界；不做本机真机验收 |
| Owner-Agent | `ORCH-Q05-04` | 编排、issue/PR、DOC-SYNC 记录、按门合并、收口 |
| **产品经理 / Discovery** | `DISC-Q05-03` | 文档 IA、术语、产品/使用文档主笔、MVP/非目标、DOC-SYNC |
| Review | `REV-Q05-03` | 技术准确性、链接、事实核查、DOC-SYNC 反查 |
| Parent Developer | `DEV-Q05-03` | README 收敛/搬迁、链接与测试、分支/PR；不覆盖 PM 内容口径 |

## 边界

- `docs/` 新文档由 DISC 主笔；根/q05-kvm/agent README 的收敛、搬迁、链接、测试与 PR 由 DEV 负责。
- 同一文件同一时间只有一个写者；DISC 与 DEV 的文件集不重叠。
- 不碰产品代码、固件 hex、sessions、.venv、attic（只链接）、CI、发布、可见性、凭据、历史改写。
- 不重写历史/证据文档；只链接。
- 不做任何本机真机验收（human-owner 边界）。
- 停止条件：需要改产品代码/协议、需要重写历史文档、需要真机、需要扩大 Manifest 范围。

## 职责产物

- DISC：`docs/missions/Q05-DOCS-01/DOC-PLAN.md`（IA、受众、内容地图、搬迁映射、非目标、验收）+ `docs/` 正文。
- Review：`PACKET.md`、DECISION、VERIFY-PLAN；对最终文档做事实/链接/一致性复核。
- DEV：README 收敛与搬迁、链接校验、测试、分支/PR、证据。
- Owner-Agent：issue 状态、`LEDGER.md`、合并、`MISSION-EVIDENCE`。

## 沟通

- 持久总线：GitHub issue #32 / PR / commit；结论落 issue 或 PR 评论。
- Owner-Agent 是唯一跨角色路由点。
- 无 Developer Sub-Agent；`max_concurrent_agents=2` 只用于 DISC 写文档、DEV 收敛 README 的并行（文件不重叠）。

## 质量

- 必须评审：是（整份 patch）。
- 必须 CI：`test_docs_links` + 全量离线 + compileall；`gh pr checks` 两项全绿。
- 合并后：`main` CI 全量回归；无真机 E2E（docs-only + human-owner 边界）。
- WIP：Ready ≤ 1，Delivery = 1，Review = 1。
- Doc sync：DISC 出矩阵，DEV 对照 diff，REV 反查，Owner 记录。

## 文件所有权

| 文件 | 主写者 |
|---|---|
| `docs/**` 新文档 | DISC |
| 根 `README.md`、`q05-kvm/README.md`、`q05-kvm/agent/README.md`、`BRIDGE.md`、`TERMINAL.md`、`provision/PROVISION.md`、`firmware/README-bInterval-patch.md`、`ROADMAP.md` | DEV |
| `tools/check_docs_links.py`、`q05-kvm/agent/tests/test_docs_links.py` | DEV |
| `docs/missions/Q05-DOCS-01/**` | Owner/Review |
