# 安全边界与残余风险

> 上级：[文档地图](../README.md)

先给结论：**这套东西是给一台受管控机器开的带外通道，不是一套加固过的远程管理平台。** 它挡住了「你浏览器里另一个网页偷偷打 127.0.0.1」，但挡不住「同一台 Mac 上的其他本地账号/进程」。需要真正的隔离时，请在操作系统层做（独立账号、整机授权、物理隔离）。

<a id="boundary"></a>
## 信任边界

| 层 | 现状 | 证据 |
|---|---|---|
| 网络 | 只监听回环地址，`--host` 除 `127.0.0.1`/`localhost`/`::1` 外直接拒绝启动（退出码 2） | `web.py::check_bind_host` |
| 浏览器 | `Host` 校验挡 DNS rebinding；`Origin` 校验挡跨站请求；Cookie 用 `SameSite=Strict` | ✅ 已验证（离线，`q05-kvm/agent/tests/test_web_auth.py`） |
| 本机进程/账号 | **无隔离**：`GET /` 免令牌下发 Cookie，同机任何能访问回环端口的进程/账号都能控制 KVM | 见下 A1-1 |
| 传输 | 明文 HTTP（回环，不出网卡）；没有 TLS | 代码事实 |
| 被控端 | 系统眼里只是一个 USB 键盘 + 鼠标 + 摄像头，不装任何软件 | 硬件事实 |

**A1-1（已知设计边界，不是待验证假设）**：控制面 Cookie 只校验 `Host`，`GET /` 免令牌即发 Cookie，因此同一台机器上的其他本地账号也能拿到 Cookie 并控制 KVM。OS 级隔离（钥匙串、系统授权、0600 令牌文件）不在当前范围，详见 [硬件验收假设](../HARDWARE_ASSUMPTIONS.md) 第 5 节。

推论：**不要把服务通过反向代理、端口转发或隧道暴露到局域网/公网**。`Host` 白名单会让这类访问 400，绕过它需要改代码——那已经超出本仓库的安全假设。远程访问是明确的非目标。

<a id="token"></a>
## 令牌与 Cookie

- 令牌是**进程内随机值**：`secrets.token_urlsafe(32)`，不落盘、不进 URL，服务重启即轮换（旧页面全部 401，刷新一次恢复）。
- `GET /` 是唯一免令牌入口：只校验 `Host`，然后无条件下发
  `Set-Cookie: q05_token=<token>; HttpOnly; SameSite=Strict; Path=/`。
- **当前刻意不加 `Secure`**：回环走 HTTP，加与不加都属有意取舍，不是遗漏。
- `SameSite=Strict`：从其它站点跳转过来的请求不会带上 Cookie。
- 拒绝时只回原因码（`{"ok":false,"error":"stale_cookie"}`），**不回显** Cookie、Origin、Host 或令牌；服务端日志同样只打原因码。
- 页面侧：401 → 自动 `location.reload()` 一次拿新 Cookie；`sessionStorage` 里的一次性标记防止服务真的挂掉时无限刷新。

<a id="host-origin"></a>
## Host / Origin 校验顺序

顺序固定 **Host → Origin → Cookie**，任一失败立即返回：

| 检查 | 通过条件 |
|---|---|
| `Host` | 恰好 1 个，且等于回环地址 + 端口 |
| `Origin` | 缺失时：`GET` 放行、`POST`/WS 拒绝；存在时必须等于 `http://` + 回环地址 + 端口；`null` 单独拒 |
| `Cookie` | `q05_token` 与进程内令牌等值（常量时间比较） |

状态码与原因码（`400 bad_host` / `403 bad_origin` / `401 no_cookie` 等）以 [HTTP/WS 接口](../reference/http-api.md#auth) 为准，不在此重复。

为什么 `GET` 允许缺 `Origin`：HTML 的 `img`、`video`、`EventSource` 这类同源请求根本不带 `Origin`，强制要求会把正常页面挡在外面——这一层改由 `SameSite=Strict` + Cookie 兜住。`POST` 与 WebSocket 一定带 `Origin`，所以对它们强制校验。

<a id="approval"></a>
## Agent 侧的审批与审计

浏览器控制台之外，Python 工具层（`q05kvm.tools`）另有一套风险策略：`read` 自动放行但仍写审计，`dangerous` 必须人工审批才执行。全部工具的清单与风险分级见 [Python 直控·工具](../guide/agent.md#tools)——那是唯一 owner，此处只讲安全侧行为。

- **审批**：TTY 里弹 `[审批] … [y/N]`，120s 超时；`y`/`yes` 通过，`n`、EOF、超时、其它输入一律拒绝。
- **非交互**：`Q05_NONINTERACTIVE=1` 或 stdin 不是 TTY（CI、管道）时，`NonInteractiveApprover` **恒拒绝**所有危险动作。
- **授权绑定参数**：一次批准只对「工具名 + 参数摘要（sha256 前 16 位）」有效，单次消费、带 TTL，参数变了就得重新批。
- **审计**：JSONL，默认 `./logs/agent-audit.jsonl`（`Q05_AUDIT_LOG` 可改）；目录 0700、文件 0600，每条 `flush` + `fsync`。
- **脱敏**：`redact` 字段与屏幕文本只记 `{len, h}`（`h` = 进程内随机 salt 的 sha256 前 8 位），不落原文。读屏内容默认不进审计。

> **⚠️ 未验证**：TTY 审批在真实被控端场景的可用性只有离线证据（`tests/test_tool_policy.py` 用假 provider，CI 恒 DENY），真机交互未验证 —— 见 [硬件验收假设](../HARDWARE_ASSUMPTIONS.md) 第 4 节 A9-1。

<a id="pii"></a>
## 数据与隐私

| 数据 | 位置 | 风险 |
|---|---|---|
| 截图 | `q05kvm.cli shot <path>`、`Toolkit` 的 `./shots/` | 被控端**整屏内容**：密码框、邮件、私信都可能入镜 |
| 审计 | `./logs/agent-audit.jsonl` | 已脱敏，只留长度与哈希 |
| 会话日志 | `sessions/`（对话记录与原始 JSONL） | 完整对话 + 工具调用参数，可能含被控端文本 |
| 截图到剪贴板 | macOS 系统剪贴板 | 任何能读剪贴板的 App 都能拿到；剪贴板历史工具会留存 |

建议：

- 截图、`shots/`、`logs/`、`sessions/` 都当**敏感材料**，不要提交进仓库。
- 需要贴图给外部时，先确认画面里没有凭据/个人信息。
- 服务是 HTTP 回环，别在不可信的多用户机器上长期开着。

<a id="secrets"></a>
## 密钥扫描

```bash
# 在仓库根目录
python3 tools/scan_secrets.py            # 只扫 git ls-files 的当前工作树
```

- 高置信前缀（GitHub/AWS/Google/Slack 令牌、私钥头等）命中即 **FAIL**；`api_key=...` 这类启发式只报 WARN。
- 命中只打印「文件:行 + 规则 + 前 4 字符 + 长度」，不打印完整值。
- 误报写 `tools/secrets-allowlist.txt`，每行 `rule_id  path  sha256(完整值)`，并在 PR 写明理由；不要放明文。
- **不扫 git 历史**：历史里的疑似泄露属 #3，仍 DEFER。
- CI 的 `secrets` job（Ubuntu）跑同一脚本，与 `tests` job 一起构成合并门禁。

<a id="mail"></a>
## 邮件通道（外部/计划）

`docs/remote-ops.md` 描述的第二条通路（邮件命令执行器、`mailbridge/`、`remote-hub/`）**不在本仓库**：本仓库只有 KVM 侧的摆渡工具（`q05-kvm/provision/stage.py` 等）。

- 状态：🔧 计划/外部。仓库内没有任何可执行的 `mailbridge` 命令。
- 它的威胁模型比 KVM 更重：本质是「凭签名收信的远程命令执行器」，性质接近自建 C2。原文的判断与制度风险说明见 [远端操控总纲](../remote-ops.md) 第 7 节。
- 部署单在 [PROVISION.md](../../q05-kvm/provision/PROVISION.md)，属外部项目的施工记录，不是本仓库的能力承诺。

## 相关

- [HTTP/WS 接口](../reference/http-api.md#auth)
- [故障排查](troubleshooting.md#auth)
- [硬件验收假设](../HARDWARE_ASSUMPTIONS.md)
