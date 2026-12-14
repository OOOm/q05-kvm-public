# 台账 — Q05-DOCS-01

最后更新：2026-12-03（Asia/Shanghai）· 状态：**已收口（PR #33 最终 CI / 合并中）**

## 结果总览

| Issue | 类型 | 风险 | 决策 | Review | PR | 合并提交 | 状态 |
|---|---|---|---|---|---|---|---|
| [#32](https://github.com/OOOm/q05-kvm/issues/32) Q05 产品文档体系 | docs-only（refactor） | low | `Q05-32-D1`（MODIFY） | APPROVE | [#33](https://github.com/OOOm/q05-kvm/pull/33) | 见 MISSION-EVIDENCE | 已收口 |

## 审批记录

- 2026-12-03：human-owner 批准文档 Mission 的团队、zh-CN 语言策略、**A0** 自主级（自动合并）。
- 落地策略：**B** —— `docs/` 成为唯一主文档集；现有 README 收敛为入口/深度链接。
- 边界：不做任何本机真机验收；不改产品代码/固件/CI/历史文档。
- 团队沿用 Q05-SHOT-01 的 PM/Review/DEV（`DISC/REV/DEV-Q05-03`），不新开一批 agent。
- 批准记录：issue #32 的 `[TYPE=OWNER-APPROVAL]` 评论。

## 质量证据

- 基线：`main@8b23838`。
- 交付：14 篇文档 + 8 个入口收敛 + `tools/check_docs_links.py` + `test_docs_links.py` 第 8 项；30 文件、+3381/−852。
- 链接门禁：严格模式 `checked=22 broken=0 missing_anchor=0`，**268 条链接**；`--self-test` ok。
- 测试：`test_docs_links` 8 项全过（strict-only，测试内无 `allow-missing`）；全量 20 脚本 + compileall 全绿（前序 head）。
- Review：`APPROVE`（head `041d2e0`，增量复核 F1/F2 + 3 个 docs 修复）。
- CI：PR #33 最终 head 以 `gh pr checks 33` 两项全绿为准（前序 head 已 success）。
- 行数：根 README 79、q05-kvm 67、agent 54、BRIDGE/TERMINAL 13、firmware 12、ROADMAP 40。

## DOC-SYNC 矩阵

| ID | 文件 / 类别 | 动作 | 证据 |
|---|---|---|---|
| D1 | 根 `README.md` | changed | 入口 + `## 文档` 5 路径；截图 ✅（2026-12-03） |
| D2 | `q05-kvm/README.md` | changed | 入口/最短刷机路径；attic blockquote 逐字；66 行 |
| D3 | `q05-kvm/agent/README.md` | changed | 入口 + 链接；54 行 |
| D4 | `q05-kvm/agent/BRIDGE.md`、`TERMINAL.md` | changed | 13 行薄入口，链 channels 锚点 |
| D5 | `q05-kvm/provision/PROVISION.md` | changed | 外部/计划声明 + channels#mail；M12/M13 修正 |
| D6 | `q05-kvm/firmware/README-bInterval-patch.md` | changed | 12 行 + 两字节表 + development#firmware-patch |
| D7 | `ROADMAP.md` | changed | 文档入口 + 3 条下一步；257 注 2026-11 口径 |
| D8 | `docs/README.md` + 13 篇正文 | added | 14 篇 IA；5 路径；术语 19；历史/证据索引 |
| D9 | `tools/check_docs_links.py`、`test_docs_links.py` | added/changed | 22 文件严格门禁 + self-test；测试 8 项 |
| D10 | 历史/证据文档 | unchanged | `remote-ops`、`HARDWARE_ASSUMPTIONS`、评审/playbook/RECAP、已关闭 mission、attic 零 diff |

```text
Signed (PM / DISC-Q05-03): checked 10 rows — 2026-12-03
Signed (DEV / DEV-Q05-03): checked 10 rows — 2026-12-03
Reviewed (REV-Q05-03): APPROVE — PR #33 最终评审
Owner-Agent: recorded — issue #32
```

## 未覆盖 / 留给后续

- `docs/remote-ops.md` 提到的 `mailbridge/`、`remote-hub/` 不在本仓库；新文档只标「计划/外部」并链接，历史文档不重写。
- `remote-ops.md` 的三处仓库外断链保留（历史文档约定），链接门禁 denylist 排除。
- 合并后由 issue #32 的 `[TYPE=MISSION-EVIDENCE]` 补 merge commit SHA 与最终 CI run。
