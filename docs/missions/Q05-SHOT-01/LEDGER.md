# 台账 — Q05-SHOT-01

最后更新：2026-12-02（Asia/Shanghai）· 状态：**已收口（含真机 E2E 豁免）**

## 结果总览

| Issue | 类型 | 风险 | 决策 | Review | PR | 合并提交 | 状态 |
|---|---|---|---|---|---|---|---|
| [#29](https://github.com/OOOm/q05-kvm/issues/29) 控制台截图 → 系统剪贴板 | feature | low | `Q05-29-D1`（MODIFY/ACCEPT） | APPROVE | [#30](https://github.com/OOOm/q05-kvm/pull/30) | `20b337d` | 已关闭 |

## 审批记录

- 2026-12-02：human-owner 批准团队配置、zh-CN 语言策略、允许/禁止范围与 A1 自主级（自动合并）。
- 截图口径确认：源分辨率 1920×1080 无损 PNG（不受页面缩放/FSR 影响）。
- 批准记录：issue #29 的 `[TYPE=OWNER-APPROVAL]` 评论。
- 2026-12-02：human-owner 明确指示**不在其电脑上做验收**；真机剪贴板 E2E 记为豁免（不执行），详见下。

## 质量证据

- 交付 PR： [#30](https://github.com/OOOm/q05-kvm/pull/30)，合并提交 `20b337d`（2026-12-02T10:15:23Z）。
- 代码 head：`ec9ba30`；Review `APPROVE`（[PR 评论](https://github.com/OOOm/q05-kvm/pull/30#issuecomment-7342128696)）。
- CI：PR head `tests` pass 2m52s / `secrets` pass 15s（run 46857169962）；合并后 `main` run **46859293105** 两 job pass。
- 测试：`test_web.py` 51 项、`test_web_console.py` 22 项（新增，含内联 JS `node --check`）、`test_web_auth.py`、全量 20 脚本 + compileall；变异自检（改坏 cache/无信号文案/blur/下载前缀/点击接线/byteLength 守卫）全部变红。
- DOC-SYNC：issue #29 的 `[TYPE=DOC-SYNC]` 评论（根 README、`q05-kvm/README.md` §4/§5 改；`agent/README.md`、`ROADMAP.md`、`remote-ops.md` 等 unchanged 行含理由）；DISC 独立复核 APPROVE。
- 范围：仅 `web_console.html`、两个测试文件、两级 README + mission 文档；`web.py` 无 diff、8000 服务未重启、页面刷新即 v20。

## 真机 E2E：human-owner 豁免，未执行

- 原计划：刷新页面点「截图」→ `osascript` 取回 PNG → `sips` 核对 1920×1080 → 粘贴确认。
- 2026-12-02 human-owner 明确要求「不准在我的电脑上验收」；因此未执行任何浏览器点击、剪贴板写入/读取、截屏或本机验收。
- 残余风险：浏览器剪贴板写入与下载回退的真实行为在本机未验证；契约测试与 CI 只能证明代码路径与接口。若实际点击失败，可按 PR #30 的 E2E 步骤复现并另开 issue 修复。
- 这是 human-owner 对验收步骤的主动豁免，不是代码缺陷，也不阻塞合并（Review 已将其列为剩余验证项）。

## 未覆盖 / 留给后续

- 真机剪贴板 E2E（见上，owner 豁免）。
- `q05-kvm/README.md:157`「页面右下角的错误提示」是既有描述（`#log` 实际在顶部状态栏）；与本轮功能无关，后续文档整理时一并修正。
- 无其他遗留；Mission 审计以 issue #29 的 `[TYPE=MISSION-EVIDENCE]` 评论 + PR #30 为准。
