# Implementation Packet — Q05-SHOT-01（issue #29）

> 控制台「截图」按钮：把采集框当前帧以源分辨率无损 PNG 写入 macOS 系统剪贴板，剪贴板不可用时回退下载。

| 项 | 值 |
|---|---|
| Mission | Q05-SHOT-01 |
| Issue | [OOOm/q05-kvm#29](https://github.com/OOOm/q05-kvm/issues/29) |
| Decision-ID | `Q05-29-D1` |
| Verify-Plan-ID | `Q05-29-V1` |
| 作者 | REV-Q05-03（Review） |
| 日期 | 2026-12-02（Asia/Shanghai） |
| 分支 | `mission/Q05-SHOT-01/29-screenshot-clipboard` |
| 基线 | `main@6fa478c` + `9c46726`（mission 文档） |
| 语言 | artifacts zh-CN；protocol token 保持英文（`image/png`、`ClipboardItem`、`no-store`） |
| 状态 | **实现前冻结**：实现必须逐条满足第 3/4/5 节；偏离即 `REVISE` |

本 Packet 是 DEV-Q05-03 的唯一实现契约，也是后续 Review 的复核基准。本文不写实现代码，只冻结可观察行为、精确 token、文件位置与验收命令。

---

## 0. 结论摘要

- **Decision `Q05-29-D1`：`MODIFY`** —— 采纳「复用 `/frame.jpg?fmt=png&w=0`」方案，但按本文收紧 6 处：同步 `ClipboardItem` 形态、IHDR 校验、`#log` 文案、下载回退细节、防连点/焦点、无信号口径。
- **Verify Plan `Q05-29-V1`：`APPROVE`**，`May implementation start: yes`。
- **`web.py` 不改、服务不重启**：HTML 由 `web.py:487-496 read_html()` 每次请求重读，刷新即生效。
- **无未决产品问题**。唯一人工步骤是真机 E2E 里点一次按钮（见 §2.3）。

---

## 1. Decision `Q05-29-D1`

**Result: `MODIFY`**（方案方向 ACCEPT，实现口径按本文收紧）

### 1.1 Proposed approach

在 `q05-kvm/agent/q05kvm/web_console.html` 的 `#bar` 内新增 `#shot` 按钮；点击时：

1. 同步栈内 `fetch('/frame.jpg?fmt=png&w=0&t=' + Date.now(), {cache:'no-store'})`；
2. 同步栈内构造 `new ClipboardItem({'image/png': pngP.then(x => x.blob)})` 并调用 `navigator.clipboard.write([item])`（保住 Safari 要求的用户激活）；
3. PNG 宽高从 IHDR（byte 16–24）读出，成功写 `#log`；
4. 剪贴板缺失/被拒 → `URL.createObjectURL` + `a.download = 'q05-shot-YYYYMMDD-HHmmss.png'` 下载，`#log` 明示；
5. 401 → 既有 `reloadForAuth()`；
6. 任何分支都不静默失败；不改 `web.py`、不加前端依赖、不动传输层。

### 1.2 Why MODIFY（相对 PRODUCT-BRIEF 的收紧项）

| # | 收紧点 | 原因 |
|---|---|---|
| M1 | `shotCurrentFrame` 必须**非 async**，`new ClipboardItem` + `navigator.clipboard.write` 都在同步栈 | PRODUCT-BRIEF 只写了「同步栈内」，没给可测锚点；`async function` 里 `await fetch` 之后再 write 会丢用户激活（Safari `NotAllowedError`） |
| M2 | PNG 先用 magic + IHDR 校验再交给剪贴板 | `encode()`（`web.py:239-241`）在 `imencode` 失败时返回 `b""` 且路由仍回 200；不校验就会把空 blob 写进剪贴板 |
| M3 | `#log` 文案逐条定死（成功/回退/失败），进行中不写 | 避免与鼠标 `按下/松开` 提示互相覆盖，也避免「复制中…」残留在状态栏 |
| M4 | 下载回退规定 `revokeObjectURL` 延迟 10s | 立刻 revoke 在 Safari 上可能让下载拿不到数据 |
| M5 | 防连点用 `shotBusy` + `disabled` + settle 后 `finally` 恢复，按钮文本恒为「截图」 | 不引入定时器；反馈单一来源（`#log`） |
| M6 | 无信号口径：**照常复制**，成功文案追加「（画面无信号）」 | 拒绝复制需要额外 `/status` 判据且会丢「我看到的这一帧就是它」的语义；用页面已有的 2s 轮询状态免费获得提示 |

另：PRODUCT-BRIEF 的测试 token `download=` 调整为 `.download`（DOM 属性赋值，不是 HTML 属性；按字面 `download=` 断言会误判）。

### 1.3 Alternatives

| 方案 | 判定 | 理由 |
|---|---|---|
| (a) 前端 canvas 抓当前显示帧 | 否决 | JPEG 通道本身有损；原始模式 `#gcanvas` 在 FSR 档是 2560/3840 放大锐化结果；WebGL 未开 `preserveDrawingBuffer`，跨帧读可能读到空缓冲；与「源分辨率、不受 FSR 影响」直接矛盾 |
| (b) 新增专用服务端端点（如 `/snapshot`） | DEFER | 能力更干净（可绕开 `_sent`、可限流），但要改 `web.py` + 重启正在使用的服务；本轮口径不允许 |
| (c) 复用 `/frame.jpg?fmt=png&w=0` | **采纳（MODIFY）** | 零服务端改动、刷新即生效；实测 200 + `image/png` + 1920×1080（见 §10） |
| (d) 服务端落盘文件 | 否决 | 非目标；仍要第二步才能进剪贴板，且新增写盘/清理策略 |
| (e) `q05kvm.cli shot out.png` + 手动复制 | 否决 | 需要终端与 `.venv`；且可能与控制台争用采集设备（未实测）；做不到「一次点击」 |

### 1.4 Tradeoffs（采纳 (c) 的代价，全部接受）

1. 每次点击多一次本机回环传输（实测 PNG ~1.21MB）和一次 PNG 编码（`IMWRITE_PNG_COMPRESSION=1`，~25–55ms）；整次点击实测 ~117ms（含 curl 启动开销）。
2. `encode()` 无条件向 `_sent` 追加一条时间戳（`web.py:233-238`）——见 §4.2，接受，不为此改服务端。
3. `/frame.jpg` 取的是服务端最新采集帧，与浏览器正在显示的画面最多差 1 帧（~15ms @65fps）——接受。
4. 占位帧无法从 PNG 内容区分，只能靠轮询来的 `no_signal` 提示（最多陈旧 2s）——接受。
5. `#bar` 单行 `overflow:hidden`，多一个按钮会先裁掉右侧 `#log`——接受（见 §7.6）。

### 1.5 Affected paths（实现期精确清单）

| 文件 | 动作 |
|---|---|
| `q05-kvm/agent/q05kvm/web_console.html` | 改：CSS 1 行、`#bar` 1 个按钮、`poll()` 1 行、新增截图代码段、`#ver` v19→v20 |
| `q05-kvm/agent/tests/test_web.py` | 改：首页含 `#shot` + `/frame.jpg?fmt=png&w=0` 契约（+`w=160` 反证） |
| `q05-kvm/agent/tests/test_web_console.py` | **新增**：前端契约 + 内联 JS `node --check` |
| `q05-kvm/README.md` | 改：§4 操作表 1 行、§5 能力枚举补「截图」 |
| `README.md` | 改：能力表 1 行 |
| `docs/missions/Q05-SHOT-01/PACKET.md` | 本文件（Review 写，DEV 不改） |
| `q05-kvm/agent/q05kvm/web.py` | **不改** |
| `docs/missions/Q05-SHOT-01/LEDGER.md` | 不改（Owner-Agent 收口时更新，DEV 不写，避免与编排写者冲突） |

### 1.6 Tests（详见 §5）

- 服务端契约：`test_web.py` 新增 4 个 `check`（PNG 200/类型、magic/IHDR 320×180、`w=160`→160×90、首页含 `#shot`）。
- 前端契约：`test_web_console.py` 约 20 个 `check`（DOM 放置、token、禁项、`node --check`）。
- 回归：`test_web`、`test_web_auth`、全量离线、compileall、CI 两 job。

---

## 2. Verify Plan `Q05-29-V1`

**Result: `APPROVE`**
**May implementation start: `yes`**

前提已满足：产品口径（human-owner 批准）、4 个开放项已裁决（§4）、接口契约无「待定」、测试可在离线环境落地。

### 2.1 精确验收命令与期望输出

在仓库根目录执行：

```bash
# 1) 服务端契约（自动发现；run_tests 会顺带跑 compileall）
python3 tools/run_tests.py --only test_web.py --timeout 300
```
期望：`ok     test_web.py (…s)` → `compileall OK` → `1 passed, 0 failed, 0 timed out`，退出码 0；脚本内打印 `✅ 全部通过（N 项）`，N = 基线项数 + 4（本 Packet 新增 4 个 `check`）。

```bash
# 2) 前端契约（node 缺失时脚本按仓库约定跳过语法检查并说明，不算失败）
python3 tools/run_tests.py --only test_web_console --timeout 300
```
期望：`ok     test_web_console.py (…s)` → `compileall OK` → `1 passed, 0 failed, 0 timed out`，退出码 0。

```bash
# 3) 鉴权回归（PNG 与 JPEG 共用同一 `_guard`，不允许把拒答变成放行）
python3 tools/run_tests.py --only test_web_auth --timeout 300
```
期望：`ok     test_web_auth.py (…s)`，退出码 0。

```bash
# 4) 全量离线 + compileall（CI 同款带 node 门禁）
python3 tools/run_tests.py
python3 tools/run_tests.py --require-node     # 本地有 node 时等价；CI 用它兜住
```
期望：`N passed, 0 failed, 0 timed out` + `compileall OK` + 退出码 0；`--require-node` 在无 node 时退出码 2（环境错误，不是通过）。

```bash
# 5) 合并前 CI
gh pr checks <PR>
```
期望：`tests`、`secrets` 两个 check 均 pass。

### 2.2 负路径（必须逐条满足）

| # | 场景 | 期望行为 | 验证方式 |
|---|---|---|---|
| N1 | 服务重启后旧 cookie → `/frame.jpg` 回 401 | `reloadForAuth()` 被调用；`#log` 出现 `截图失败：认证已过期，请刷新页面`；刷新后拿到新 cookie | 契约测试断言截图段含 `reloadForAuth()` 与 `401`；真机 E2E 可用「重启服务→不刷新页面直接点截图」复现 |
| N2 | `/frame.jpg` 非 2xx | `#log` = `截图失败：HTTP <code>`；不下载、不写剪贴板 | 契约测试断言 `截图失败：`；DevTools 阻止 `/frame.jpg` 后手工点一次（N2b：网络错误 → `截图失败：Failed to fetch`） |
| N3 | 响应 Content-Type 不是 `image/png` | `#log` = `截图失败：不是 PNG（image/jpeg）`；不写剪贴板 | 契约测试断言 `image/png` 白名单校验存在 |
| N4 | 空 body / 非法 PNG（`encode()` 失败回 200 的路径） | magic 校验失败 → `#log` = `截图失败：不是 PNG`；不写剪贴板 | 契约测试断言 `getUint32(0)` 魔数校验；静态检查 `web.py:239-241` |
| N5 | `navigator.clipboard` 缺失 | 直接下载 `q05-shot-*.png`；`#log` = `剪贴板不可用，已下载 PNG（1920×1080）`；无 `JS-ERR` | DevTools 覆盖后手工点；契约测试断言回退 token |
| N6 | `clipboard.write` 拒绝（`NotAllowedError`/`SecurityError`/`TypeError`） | 同 N5 | 同上；三类异常共用同一 `.catch` |
| N7 | 双击/连点 | 第二次点击被 `disabled`/`shotBusy` 吞掉；只产生 1 次请求、1 次剪贴板写入 | 契约测试断言 `shotBusy`、`disabled`、`finally`；真机连点 5 次看 Network 只有 1 条 `/frame.jpg` |
| N8 | 原始模式（YUY2/WebGL/FSR 开）与 JPEG 模式 | 结果与尺寸完全一致（都走 `/frame.jpg`，不读 `img`/`gcanvas`） | 契约测试断言截图段不引用 `rawMode`/`gcanvas`/`img`/`fsr`（先剥注释再断言）；E2E 两种模式各点一次 |
| N9 | 无信号（占位帧） | **照常复制**，成功文案追加 `（画面无信号）`；不拒绝、不静默 | 契约测试断言 `画面无信号`、`lastNoSignal`、`no_signal`；真机拔 HDMI 后点一次 |

### 2.3 手工 E2E（合并前后各一次；这是唯一人工步骤）

前置：服务在 `http://127.0.0.1:8000` 运行；页面刷新后 `#ver` 显示 **v20**（确认拿到新 HTML，不需要重启）；`/status.size == [1920,1080]`。

1. 打开 `http://127.0.0.1:8000`，`Cmd+Shift+R` 硬刷新，确认顶部出现「截图」且 `#ver` v20。
2. 点「截图」。期望 `#log` = `已复制 1920×1080 PNG`，`#fps` 不出现 `JS-ERR`。
3. 取回剪贴板并核对尺寸：

```bash
osascript -e 'clipboard info' | tr ',' '\n' | grep -i png     # 期望出现 «class PNGf»
osascript <<'APPLESCRIPT'
set outFile to (POSIX file "/tmp/q05clip.png")
set pngData to the clipboard as «class PNGf»
set fh to open for access outFile with write permission
set eof fh to 0
write pngData to fh
close access fh
APPLESCRIPT
sips -g pixelWidth -g pixelHeight /tmp/q05clip.png            # 期望 1920 / 1080
file /tmp/q05clip.png                                          # 期望 PNG image data, 1920 x 1080
```

4. 粘贴到 TextEdit 或 Preview，确认是**只有画面**（不含工具栏/设置栏），文字清晰（源分辨率，不是 Retina 重采样）。
5. 回退路径：DevTools Console 执行
   `Object.defineProperty(navigator, 'clipboard', {get: () => undefined});`（若被拒则改 `navigator.clipboard.write = () => Promise.reject(new DOMException('denied','NotAllowedError'));`），点「截图」→ 出现 `q05-shot-YYYYMMDD-HHmmss.png` 下载，`#log` = `剪贴板不可用，已下载 PNG（1920×1080）`，无 `JS-ERR`。刷新页面恢复。
6. 模式无关：关闭「原始·零压缩」走 JPEG 通道、并把「放大」切到 4K，各点一次，重复 3–4。
7. 记录证据（URL、`#log` 文案、`sips` 输出、下载文件名）到 PR 与 `MISSION-EVIDENCE`。

若第 3 步被浏览器/系统剪贴板权限阻塞：按 `LEDGER.md` 的备用验收执行——人工粘贴到任意 App 成功即算通过，并用 `osascript -e 'clipboard info'` 或粘贴截图作为证据，在 Evidence 中写明「自动取回失败，人工粘贴成功」。**不接受**「代码看起来对」作为 E2E 结论。

### 2.4 什么情况会给出 `REVISE` / `REJECT`

- 引入 `async function shotCurrentFrame` 或先 `await` 再 `new ClipboardItem`（丢用户激活）→ `REVISE`。
- 改动 `web.py`、重启服务、引入前端依赖或构建步骤 → `REVISE`（需回 Packet 重新批准）。
- 缺任一回退/失败提示，或出现静默失败 → `REVISE`。
- 硬编码 1920/1080、或成功文案不来自 IHDR → `REVISE`。
- 新增测试未被 `tools/run_tests.py` 自动发现，或需要 pytest → `REJECT`。
- DOC-SYNC 缺项 → `REVISE`。

---

## 3. 接口契约（必须逐字满足）

### 3.1 DOM

在 `web_console.html`：

- CSS：在 `select:disabled{opacity:.45;cursor:default}`（L32）之后加一行
  `button:disabled{opacity:.45;cursor:default}`。
- `#bar`（L50–57）内，`#ver`（L53）之后、`#btnFocus`（L54）之前插入：
  `<button id="shot" type="button" title="复制采集框当前帧（源分辨率无损 PNG）">截图</button>`
- `#shot` **不得**出现在 `#panel`（L59–89）内；不新增浮层/toast/快捷键；反馈只写 `#log`（L56）。
- `#ver` 文本 `v19` → `v20`（刷新后肉眼确认拿到新页面；测试**不**断言具体版本号，避免后续 bump 反复改测试）。
- 点击行为：进入 `shotCurrentFrame()` 的最初同步阶段即 `shotBtn.disabled = true`、置 `shotBusy = true`，并调用 `shotBtn.blur()`（避免键盘捕获模式下 Enter/Space 触发原生 click 二次截图）；promise settle 的 `finally` 里恢复 `disabled = false`、`shotBusy = false`。按钮文本恒为「截图」，不加「已复制 ✓」、不加定时器。
- 按钮不参与 `focused`/`setFocus()` 逻辑；点它不转发任何鼠标/键盘事件到被控端。

### 3.2 `#log` 文案口径（唯一的用户反馈）

| 场景 | 文案（逐字） |
|---|---|
| 成功 | `已复制 {w}×{h} PNG` |
| 成功且最近一次 `/status` 的 `no_signal` 为真 | `已复制 {w}×{h} PNG（画面无信号）` |
| 剪贴板缺失/被拒，但 PNG 已拿到 | `剪贴板不可用，已下载 PNG（{w}×{h}）` |
| 取图/校验失败 | `截图失败：{reason}` |
| 401 | 调用 `reloadForAuth()` 后 `reason` = `认证已过期，请刷新页面` |
| 进行中 | 不写 `#log`（避免「复制中…」被后续鼠标事件覆盖而残留） |

`{w}`/`{h}` 必须来自 PNG IHDR，**不得**硬编码 1920/1080，也不为取尺寸额外请求 `/status`。
已知且接受：`#log` 可能被后续鼠标 `按下/松开` 覆盖（既有行为），不新增优先级机制。

### 3.3 `fetch`

- 方法 GET，URL：`/frame.jpg?fmt=png&w=0&t=` + `Date.now()`（同源，cookie 自动携带，默认 `credentials: 'same-origin'`）。
- 选项：`{cache: 'no-store'}`；不加自定义 header，不 POST。
- **禁止**传 `q` / `sharp`（PNG 忽略 `q`；`sharp` 会在服务端做高斯锐化，违背「原样」）。测试断言 URL 附近不出现 `&q=`、`sharp`。
- 分支顺序：
  1. `r.status === 401` → `reloadForAuth()`，throw `Error('认证已过期，请刷新页面')`；
  2. `!r.ok` → throw `Error('HTTP ' + r.status)`；
  3. `Content-Type` 去掉 `;` 参数并 `trim()` 后必须等于 `image/png`，否则 throw `Error('不是 PNG（' + ct + '）')`；
  4. `await r.blob()`。
- 401 若因 `q05.authReloaded=1` 未真正刷新，文案仍留在 `#log`（不静默）。

### 3.4 PNG IHDR

- 只读前 24 字节：`const head = await blob.slice(0, 24).arrayBuffer();`
- `DataView`（默认 big-endian）：
  - magic：`getUint32(0) === 0x89504E47 && getUint32(4) === 0x0D0A1A0A`，否则 throw `Error('不是 PNG')`；
  - `w = getUint32(16)`，`h = getUint32(20)`（即 IHDR 的宽高，offset 16–24）。
- 空 blob（服务端 `encode()` 失败回 200 的路径）必然在这里失败 → 走 `截图失败：不是 PNG`。

### 3.5 剪贴板调用形态（写死）

- 处理器名为 `shotCurrentFrame`，**必须是非 async 函数**；测试断言源码不含 `async function shotCurrentFrame`。
- 同步栈内（点击事件回调里、第一次 `await` 之前）完成：
  `new ClipboardItem({'image/png': pngP.then(x => x.blob)})` → `navigator.clipboard.write([item])`。
- `pngP` 由 `fetch` 链派生，**先**做 §3.4 校验，再 resolve `{blob, w, h}`；校验失败不进入剪贴板。
- MIME 只允许 `image/png`：不 canvas 重编码、不 `toBlob`/`toDataURL`、不 `writeText`。
- API 缺失判定：`!navigator.clipboard || typeof navigator.clipboard.write !== 'function' || typeof ClipboardItem === 'undefined'` → 直接下载。
- `ClipboardItem` 构造同步抛错、或 `write` 同步抛错/异步拒绝（`NotAllowedError`/`SecurityError`/`TypeError` 等）→ 统一走 §3.6 下载回退。
- 回退内部再次基于 `pngP` 取 blob：PNG 可用 → 下载；PNG 本身失败（N2/N3/N4）→ `截图失败：{reason}`。

### 3.6 下载回退

- 文件名：`q05-shot-YYYYMMDD-HHmmss.png`（本地时间，月/日/时/分/秒两位补零；分隔符 `-`；不含 `:`、空格、中文）。
- 步骤：`URL.createObjectURL(blob)` → `a.href = url`、`a.download = 文件名`、`a.style.display = 'none'` → `document.body.appendChild(a)` → `a.click()` → `a.remove()` → `setTimeout(() => URL.revokeObjectURL(url), 10000)`。
- 10 秒后再 revoke 的原因：Safari 在下载真正开始前 revoke 会拿不到数据；同时避免 object URL 长期驻留。
- 下载后写 `#log`（§3.2）；即使浏览器拦下载也必须留下提示（不静默）。

### 3.7 代码段位置与段落标记（测试据此切片）

- 段落标记：`// ---------- 截图 ----------`，位置在 `setInterval(poll, 2000);` 之后、`// ---------- 启动 ----------` 之前。
- 段内标识符：`shotBusy`、`shotCurrentFrame`、`pngSize`、`downloadPng`（helper 放在处理器之后也可以，测试不约束顺序）。
- `let lastNoSignal = false;` 放在 `const fpsEl = document.getElementById('fps');` 之前；`poll()` 内 `storageDel(AUTH_FLAG);` 之后加 `lastNoSignal = !!j.no_signal;`（`j.no_signal` 已存在于 `/status`，见 `web.py:695`）。
- 段内不得引用 `rawMode`、`jpegQ`、`gcanvas`、`img`、`fsrOn`、`applyFit`（保证 JPEG/原始/FSR 全模式结果一致）。注释可以提到这些词，测试会先剥掉 `//` 注释再断言。
- 注释风格沿用文件既有中文小节注释；协议 token（`image/png`、`ClipboardItem`、`no-store`、`image/jpeg`）保持英文。

---

## 4. 四个开放项裁决（PRODUCT-BRIEF §8）

### 4.1 无信号占位帧 — **照常复制 + 成功文案标注**

- `frame()` 在彩条连续 3 帧后返回占位图并把 `console.no_signal` 置真（`web.py:182-190`），`/frame.jpg` 与正常帧走同一条路。
- 裁决：不拒绝复制（拒绝需要额外请求 `/status` 且会丢掉「我看到的这一帧就是它」的语义）；成功文案在最近一次轮询 `no_signal` 为真时追加 `（画面无信号）`。
- 限制（接受）：`no_signal` 最多陈旧 2s；摄像头异常（`last_error`）不置 `no_signal`，此时照常复制、不标注。
- 同步写进 `q05-kvm/README.md` §4 操作表。

### 4.2 fps `_sent` 副作用 — **接受，不改 `web.py`**

- 事实：`encode()` 在成功时无条件 `self._sent.append(now)`（`web.py:233-238`），PNG 也计入；`fps()` 取 1.5s 窗口算 `(n-1)/span`（`web.py:263-277`）。
- 接受理由：
  1. 原始模式下服务端 fps 本就为 0 且前端不显示服务端值（`web_console.html:843-849` 有 `!rawMode` 守卫）——本次复核时实测 `/status.fps = 0.0`（原始模式）；
  2. JPEG 模式下每次点击只多 1 个样本，位于 60 个样本窗口内，误差 ≤ 1 帧，最多影响 1.5s 的显示；
  3. 为它改 `web.py` 需要重启正在使用的服务，代价远大于收益。
- 记录为已接受技术债；将来若新增专用快照端点（方案 b），可顺带绕开。

### 4.3 版本号 — **bump `v19` → `v20`**

- 只有一个位置（`web_console.html:53`），无代码依赖该值。
- 理由：服务端每次请求重读 HTML（`web.py:487-496`），刷新即生效；`#ver` 是 E2E 里最便宜的「我确实拿到了新页面」判据。
- 测试不断言具体版本号；E2E 记录 v20。

### 4.4 防连点与焦点 — **`shotBusy` + `disabled` + `blur()`，无定时器**

- 点击同步阶段：`if (shotBusy) return;` → `shotBusy = true` → `shotBtn.disabled = true` → `shotBtn.blur()`。
- 结束（成功/回退/失败/401 全路径）：`finally` 恢复 `shotBusy = false`、`shotBtn.disabled = false`。
- `blur()` 的理由：按钮获得 DOM 焦点后，键盘捕获模式下按 Enter/Space 会同时触发原生 click 与被转发到被控端的按键；blur 后只剩转发。元素级 blur 不触发 `window` 的 `blur` → `releaseAllKeys()`，不影响键盘状态。
- 不做按钮文案切换、不加 `setTimeout` 解锁、不做「已复制 ✓」——反馈唯一来源是 `#log`。

---

## 5. 测试矩阵

约定：普通脚本 + `check()` + `main()` + 退出码；`tools/run_tests.py` 自动发现；离线、无硬件；新增文件不与现有重名（`test_web_console.py` 未被占用）。`--only test_web` 会匹配 `test_web.py`、`test_web_auth.py`、`test_web_console.py` 三个文件，属预期。

### 5.1 `q05-kvm/agent/tests/test_web.py`（改，+4 check）

位置：`check("单帧 JPEG", …)`（L136–138）之后加 PNG 块；首页断言（L132–134）后加 `#shot` 断言。

| ID | 断言 | 命令 | 期望 |
|---|---|---|---|
| T1 | `req(base + "/frame.jpg?fmt=png&w=0")` → `st == 200`、`ctype == "image/png"`、`body[:8] == b"\x89PNG\r\n\x1a\n"` | `python3 tools/run_tests.py --only test_web.py --timeout 300` | `ok` |
| T2 | 同上 body 的 `body[12:16] == b"IHDR"`、`int.from_bytes(body[16:20],"big") == 320`、`int.from_bytes(body[20:24],"big") == 180`（假设备 `FakeScreen` 320×180） | 同上 | `ok` |
| T3 | `req(base + "/frame.jpg?fmt=png&w=160")` → 宽 160、高 90（证明 `w=0` 是「不缩放」而不是默认值巧合） | 同上 | `ok` |
| T4 | 首页 body 含 `b'id="shot"'`（证明运行中的服务读到新 HTML，无需重启） | 同上 | `ok` |

实现注意：不要改 `req()` 的返回签名（现有调用点很多）；如需响应头，用一次 `urllib.request.urlopen` 单独读 `Cache-Control`（可选，不加断言也可以，`_send` 已统一发 `no-store`）。

### 5.2 `q05-kvm/agent/tests/test_web_console.py`（新增）

不 import `q05kvm.web`（避免拉 cv2/numpy），直接读 `os.path.join(AGENT, "q05kvm", "web_console.html")`。

| ID | 断言 | 期望 |
|---|---|---|
| T5 | 内联 `<script>`（唯一一段，`<script>` 无属性）抽出后写临时 `.js`，`node --check` 通过；`shutil.which("node") is None` 时打印 `node not found, 跳过语法检查` 并记一条 `ok`（沿用 `test_docs_links.py:40-43` 的约定） | `ok` / skip-ok |
| T6 | `#shot` 在 `#bar` 切片内，且不在 `#panel` 切片内；`#bar` 内顺序 `id="ver"` < `id="shot"` < `id="btnFocus"`；标签含 `type="button"`、`>截图<`、`title="复制采集框当前帧（源分辨率无损 PNG）"` | `ok` |
| T7 | 截图段（`// ---------- 截图 ----------` → `// ---------- 启动 ----------`）含 `/frame.jpg?fmt=png&w=0&t=`、`Date.now()`、正则 `cache:\s*['"]no-store['"]` | `ok` |
| T8 | 截图段（剥注释后）**不含** `&q=`、`sharp` | `ok` |
| T9 | 截图段含 `new ClipboardItem`、`navigator.clipboard.write`、`'image/png'`；不含 `async function shotCurrentFrame` | `ok` |
| T10 | 截图段含 `getUint32(16)`、`getUint32(20)`、`slice(0, 24)` | `ok` |
| T11 | 截图段含 `已复制 `、`×`、` PNG`、`画面无信号`、`剪贴板不可用，已下载 PNG`、`截图失败：` | `ok` |
| T12 | 截图段含 `createObjectURL`、`revokeObjectURL`、`.download`、`q05-shot-`、`setTimeout` | `ok` |
| T13 | 截图段含 `shotBusy`、正则 `disabled\s*=\s*true`、`finally`、`.blur()`；HTML 含 `button:disabled` | `ok` |
| T14 | 截图段（剥注释后）不含 `rawMode`、`jpegQ`、`gcanvas`、`\bimg\b`、`fsrOn`、`applyFit`（模式无关） | `ok` |
| T15 | 截图段（剥注释后）不含 `toDataURL`、`toBlob`、`drawImage`、`canvas`（禁止前端重编码） | `ok` |
| T16 | 整段脚本不含 `async function shotCurrentFrame`；HTML 只有一个 `<script`、无 `<script src`、无 `import(`/`require(`（无前端依赖） | `ok` |
| T17 | 截图段含 `reloadForAuth()` 与 `401`；整段脚本 `lastNoSignal` 出现 ≥2 次、含 `no_signal` | `ok` |

实现注意：断言范围要落在**截图段**而不是全文件（否则 `poll()` 里的 `reloadForAuth()` 会让 T17 空转）；片段切不出来时直接 FAIL（不要 fallback 到全文件），这样段落标记一旦丢失测试会立刻报警。

### 5.3 负路径与手工项

N1–N9（§2.2）中：N1、N2、N3、N4、N5、N6、N7、N8、N9 的**前端可自动部分**由 T7–T17 覆盖；运行时行为（真实浏览器兼容、剪贴板、下载）只能靠 §2.3 手工 E2E。二者都必须在 PR 里记录，缺一视为未完成。

### 5.4 回归与 CI

| 命令 | 期望 |
|---|---|
| `python3 tools/run_tests.py` | 全量 `N passed, 0 failed, 0 timed out` + `compileall OK`，退出码 0 |
| `python3 tools/run_tests.py --require-node` | 同上（CI 用） |
| `gh pr checks <PR>` | `tests` pass、`secrets` pass |
| `python3 tools/scan_secrets.py` | 无 FAIL 级命中（新增文档/测试不得出现高置信前缀） |

---

## 6. DOC-SYNC（逐条，无「看情况」）

| 文件 | 动作 | 精确位置 | Owner |
|---|---|---|---|
| `README.md` | 改 | 「这套东西能干什么」表（L89–98）中，在 `\| 一条命令启动 \| ✅ \|`（L98）**之前**插入 `\| 一键截图到剪贴板（源分辨率无损 PNG）\| ✅ \|` | DEV |
| `q05-kvm/README.md` | 改 | §4「浏览器里」操作表（L148–155）末尾追加 `\| 截图 \| 复制采集框当前帧为源分辨率无损 PNG；剪贴板不可用时下载 PNG；无信号时照常复制并在状态栏标注 \|` | DEV |
| `q05-kvm/README.md` | 改 | §5（L167–168）「键盘、鼠标、组合键、灯、USB 口路由都在这一页上」→「键盘、鼠标、组合键、灯、USB 口路由、截图都在这一页上」 | DEV |
| `q05-kvm/agent/README.md` | **不改** | 理由：该文件只描述 Python/agent 工具层（`cli shot` 落盘、Toolkit、OCR），不描述浏览器控制台 UI；本轮无 Python/agent 工具变化。在此加截图说明会造出第二处操作说明，和 §4 表漂移 | — |
| `docs/missions/Q05-SHOT-01/PACKET.md` | 已改 | 本文件（Review 所有，DEV 不改） | Review |
| `docs/missions/Q05-SHOT-01/LEDGER.md` | 不改 | Owner-Agent 收口/合并时更新（结果总览、DOC-SYNC 记录、MISSION-EVIDENCE）；DEV 不写，避免单分支多写者 | ORCH |
| `docs/Q05_CODE_REVIEW_2026-12-01.md` / `.html`、`q05-kvm/RECAP.html` | 不改 | 时间点文档/回顾页，不维护 UI 功能清单；改它们属于历史文档改写 | — |

Review 合并前用 `git diff --name-status main...HEAD` 反查：允许出现的路径只有 §1.5 前 5 项 + 本 PACKET；出现 `web.py`、`.venv`、`firmware`、`sessions`、`attic`、历史文档 → `REVISE`。

---

## 7. 风险 / 停止条件 / 回滚

### 7.1 剪贴板权限与 secure context

- 服务只允许回环 Host（`web.py:49-58`、`511-517`），`127.0.0.1`/`localhost`/`[::1]` 都是 potentially-trustworthy origin，`navigator.clipboard` 可用。
- Chromium/Tabbit 对聚焦页面的 `clipboard-write` 自动放行；若系统/浏览器策略拒绝 → 回退下载（N5/N6）。
- 风险：`clipboard.write` 完成前用户切走窗口，Chromium 可能抛 `NotAllowedError` → 回退下载，不静默。

### 7.2 帧时序

`console.frame()` 返回服务端最新采集帧，与页面显示最多差 1 帧（~15ms @65fps）。截图语义是「服务端当前帧」，不是「我屏幕上这一像素」。接受，写进 PR 描述。

### 7.3 fps 抖动

见 §4.2。可接受阈值：单击后 `#fps` 不出现持续下跌（> 2s）；若可感知卡顿，停手报告，不改 `web.py` 私自优化。

### 7.4 无信号

见 §4.1。占位帧尺寸仍为采集尺寸（1920×1080），文案会标注；`no_signal` 陈旧窗口 ≤2s。

### 7.5 真机 E2E 被浏览器权限阻塞

按 `LEDGER.md` 备用验收：人工点一次并粘贴确认 + `osascript -e 'clipboard info'`（或粘贴结果截图）作为证据；在 `MISSION-EVIDENCE` 写明工具限制。若连人工粘贴都失败 → 视为功能未达成，`REVISE`/不合并，回到 Packet 讨论（可能需要方案 b，但那是新范围）。

### 7.6 UI 挤压

`#bar` 单行 `overflow:hidden`、`gap:10px`；新增 2 字按钮约 54px。窄窗口下先被裁掉的是右侧 `#log`（`margin-left:auto` 吃掉剩余空间），`#shot` 在 `#log` 左侧仍可见。接受；**不要**再往 `#bar` 加第二个按钮。若 `#shot` 在 1280px 常见窗口下已不可见 → 停止条件（需重新设计工具栏）。

### 7.7 传输/服务端

`/frame.jpg` 在独立的 HTTP 线程里做 PNG 编码（~25–55ms）与 1.2MB 回环；与 MJPEG/RAW 并发时可能瞬时掉 1–2 帧。不做优化、不加缓存、不写盘。

### 7.8 停止条件（任一命中就停手回报 Owner-Agent）

1. 必须改 `q05-kvm/agent/q05kvm/web.py` 或重启正在运行的服务才能满足验收；
2. 必须引入前端依赖/构建步骤/外链资源；
3. 必须改传输层（YUY2/WebGL/`/stream.mjpg`/`/raw`）或采集参数；
4. 必须改 Manifest（范围、角色、自主级）或违背 human-owner 已批准口径；
5. 剪贴板在真机上无法通过同步栈形态工作，且回退下载也无法满足 issue 验收。

### 7.9 回滚

纯前端 + 测试 + 文档，无服务端改动、无数据/状态迁移。回滚 = `git revert <merge commit>`（或 revert 实现提交）；刷新页面即回 v19；已下载的 PNG 在用户下载目录，不涉及仓库。服务无需重启。

---

## 8. 不做的事（明确禁止）

- 不改 `q05-kvm/agent/q05kvm/web.py`（包括“顺手”给 `encode()` 加参数、给路由加限流、绕开 `_sent`）。
- 不重启/停止 8000 端口服务；不新建服务器实例。
- 不引入任何前端依赖、CDN、构建步骤、`<script src>`、`import`。
- 不加框选/区域截图、快捷键、截图历史/暂存、JPEG/降采样选项、水印/时间戳叠加。
- 不服务端存图、不写 `sessions/`、不动 `firmware/`、`.venv/`、`attic/`。
- 不做 Mac↔Windows 跨机剪贴板、不碰 `mailsend`/`AgentLink`。
- 不改 `applyFit`/`fsrTargetSize`/`drawRaw`/`gcanvas`/`#screen` 的显示与坐标逻辑。
- 不加浮层/toast；反馈只写 `#log`。
- 不为截图额外请求 `/status`（复用现有 2s 轮询值）。
- 不发版、不改仓库可见性、不改 git 历史。
- 不改 `docs/missions/Q05-SHOT-01/LEDGER.md`、`MISSION.md`、`TEAM_CHARTER.md`、`mission.json`。
- 不改本 PACKET（实现中发现契约不成立 → 停手，由 Review 出新版本）。

---

## 9. Patch 复核清单（给后续 Review）

- [ ] `git diff --name-status main...HEAD` 的路径 ⊆ §1.5；`web.py` 无 diff。
- [ ] `#shot` 在 `#bar`、`#ver` 与 `#btnFocus` 之间，不在 `#panel`。
- [ ] `shotCurrentFrame` 非 async；`new ClipboardItem` + `navigator.clipboard.write` 在同步栈；MIME 只有 `image/png`。
- [ ] URL 精确 `/frame.jpg?fmt=png&w=0&t=` + `cache:'no-store'`；无 `q`/`sharp`。
- [ ] 宽高来自 `getUint32(16/20)`，无硬编码尺寸。
- [ ] 四种文案逐字一致；回退有下载、有提示；401 → `reloadForAuth()`。
- [ ] `shotBusy` + `disabled` + `blur()` + `finally` 复位；无定时器、无「已复制 ✓」。
- [ ] `lastNoSignal` 声明在 `fpsEl` 之前，`poll()` 内赋值；无信号只加提示不拒绝。
- [ ] `#ver` v20。
- [ ] 新测试被 `tools/run_tests.py --list` 发现；无 pytest 依赖；node 缺失时按约定跳过并说明。
- [ ] 测试断言落在截图段内（T7–T17 不靠全文件空转通过）。
- [ ] 无 `console.log`/调试残留；无 token/凭据出现在页面或测试。
- [ ] DOC-SYNC 三处逐字落地；`git diff` 里没有历史文档或禁止路径。
- [ ] PR 内记录：精确命令 + 结果、E2E 证据（`#log`、`osascript`/`sips`、下载文件名）、剩余风险。

---

## 10. 证据（本次 Packet 的只读核对）

复核时间 2026-12-02（Asia/Shanghai），分支工作树 `mission/Q05-SHOT-01/29-screenshot-clipboard`，基线 `main@6fa478c`。复核开始时工作树干净（随后只新增本 `PACKET.md`，未提交）；未重启服务、未跑测试、未 `git add`。

1. 运行中的服务：`lsof -nP -iTCP:8000 -sTCP:LISTEN` → `python3.1` pid 16809 监听 `127.0.0.1:8000`；`GET /` → 200，服务端返回的页面 `#ver` 为 `v19`。
2. `GET /frame.jpg?fmt=png&w=0&t=…`（带 `GET /` 下发的 cookie）→ 200、`Content-Type: image/png`、`Content-Length: 1,266,014`（另一次 1,265,889，画面在变）、`Cache-Control: no-store, no-cache, must-revalidate`、总耗时 0.117s；PNG magic/IHDR 校验通过，尺寸 **1920×1080**。
3. `GET /status` → `size [1920,1080]`、`no_signal false`、`last_error null`、`capture.width/height 1920/1080`、`pixel_format yuvs`、`fps 0.0`（当前处于原始模式，服务端 JPEG 帧统计为 0，见 §4.2）。
4. `python3 tools/run_tests.py --list --only test_web` → 当前匹配 `test_web.py`、`test_web_auth.py`；新增 `test_web_console.py` 后自动变成 3 个，无需改 runner。
5. `test_docs_links.py:40-50` 已确立 `node --check` 门禁与「无 node 时跳过并说明」的仓库约定，新测试沿用同一形态。
6. 环境：`node v24.21.0`；`run_tests.py` 会优先使用 `q05-kvm/agent/.venv/bin/python`（本机存在）。
