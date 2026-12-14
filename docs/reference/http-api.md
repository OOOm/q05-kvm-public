# HTTP / WebSocket 接口

> 上级：[文档地图](../README.md)

`q05kvm.web` 在回环地址上起一个 `ThreadingHTTPServer`，同时提供引导页、单帧图、MJPEG 流、状态、输入和两条 WebSocket 通道。本页是**路由、参数、状态码的唯一事实源**；控件怎么用见 [浏览器控制台](../guide/web-console.md#controls)，认证设计见 [安全边界](../operations/security.md#host-origin)。

`GET /` 只带 `Cache-Control: no-store`；其余响应（走 `_send`）额外带 `Cache-Control: no-store, no-cache, must-revalidate`、`Pragma: no-cache`、`Expires: 0`——前端改动刷新即可生效，不依赖缓存策略。

<a id="routes"></a>
## 路由总表

| 方法 | 路径 | 认证 | 成功响应 |
|---|---|---|---|
| GET | `/`、`/index.html` | **免令牌**，只校验 `Host` | `200 text/html` + `Set-Cookie: q05_token=…` |
| GET | `/ws` | `Host` + `Origin` + `Cookie`，且只允许 1 条连接 | `101`，之后是 JSON 文本帧 |
| GET | `/raw` | `Host` + `Origin` + `Cookie`，**无**单连接限制 | `101`，之后是二进制帧（YUY2 原始数据） |
| GET | `/frame.jpg` | `Host` + `Cookie`（`Origin` 可缺失；带了不合法仍拒） | `200 image/jpeg` 或 `image/png` |
| GET | `/stream.mjpg` | 同 `/frame.jpg` | `200 multipart/x-mixed-replace; boundary=frame` |
| GET | `/status` | 同 `/frame.jpg` | `200 application/json` |
| POST | `/input` | `Host` + `Origin` + `Cookie` | `200 {"ok":true}` |
| 其它 | 任意未知路径 | — | `404 text/plain: not found` |

- 非 `GET`/`POST` 的方法一律 `405 bad_method`，并带 `Allow: GET, POST`；`POST` 到 `/input` 以外的路径是 `404 not_found`（JSON 体）。
- `GET /` 是唯一的免令牌入口：它无条件下发一张新 Cookie，服务重启后旧页面靠它恢复。

<a id="frame"></a>
## GET /frame.jpg

单帧抓图，同时服务 JPEG 与 PNG 两种编码。查询参数：

| 参数 | 默认 | 取值与行为 |
|---|---|---|
| `w` | `0` | `max(0, w)`。`0` = **不缩放**，输出采集源分辨率；`>0` = 等比缩到该宽度（`INTER_AREA`）。例：`w=1280` 把 1920 缩到 1280×720 |
| `q` | `60` | `max(30, min(100, q))`，只对 JPEG 生效（PNG 无损，忽略此项） |
| `sharp` | `0` | `0`/`false`/`off`/空 → `0`（不锐化）；`1`/`true`/`on` → `1`（轻度）；其它值 → `2`（更强） |
| `fmt` | `jpg` | `png` → `image/png`（无损，压缩级别 1，约 1 MB/帧）；其它任意值 → JPEG（PIL 编码，`quality` 生效，色度抽样 4:2:2） |

- 无信号时**仍返回 200**，内容是占位帧（不是彩条），见 [无信号](../guide/web-console.md#no-signal)。
- 编码失败时服务端返回 `200` 但 body 为空；前端靠 Content-Type + PNG 魔数拦住，不要假定 `200` 就有图。
- `fmt=png` 的 JPEG/PNG 判断只看字符串是否等于 `png`（不区分大小写）。

```bash
# 在仓库根目录：先拿 Cookie，再取一张源分辨率 PNG
curl -s -c /tmp/q05-cookie.txt http://127.0.0.1:8000/ -o /dev/null
curl -s -b /tmp/q05-cookie.txt 'http://127.0.0.1:8000/frame.jpg?fmt=png&w=0' -o /tmp/q05-frame.png
```

<a id="status"></a>
## GET /status

状态轮询用（控制台每 2 秒一次）。顶层 8 个键：

| 键 | 类型 | 含义 |
|---|---|---|
| `events` | int | 已成功转发的输入事件计数（单调递增） |
| `last_error` | string \| null | 最近一次错误（如 USB 写入超时），成功一次后清空 |
| `size` | `[w, h]` | 控制台配置的坐标空间（`--size`，默认 1920×1080）；实际采集尺寸看 `capture.width/height` |
| `fps` | float | 最近约 1.5s 内实际发出的帧率；统计异常时为 `-1.0` |
| `no_signal` | bool | 当前是否判定为无信号（彩条已被替换成占位帧） |
| `write_ms` | float | 写 MJPEG 帧的耗时滑动平均（毫秒），反映客户端消化能力 |
| `raw_clients` | int | 当前挂着的 `/raw` 连接数 |
| `capture` | object | 采集器细节，见下；**始终是对象**，没有采集器时各子键为 `null` |

`capture` 的 13 个子键（都可能因设备/后端不同为 `null`）：

| 子键 | 含义 |
|---|---|
| `width`、`height` | 采集器上报的真实分辨率 |
| `fps`、`fps_actual` | 实测帧率（`fps_live` 优先，退回 `fps_actual`） |
| `fps_requested`、`fps_configured`、`fps_effective` | 请求值、配置值、生效值 |
| `fps_clamped` | 是否被线材/格式夹到更低档 |
| `watchdog` | `ok` / `backoff` 等看门狗状态（⚠️ 未验证，A8-3） |
| `frames` | 采集帧计数 |
| `pixel_format` | 实际像素格式（如 `yuvs`/`2vuy`） |
| `fourcc` | 实际 FOURCC |
| `heals` | 自愈次数 |

<a id="input"></a>
## POST /input 与 `kind` 枚举

请求体是 JSON，`Content-Type` 必须是 `application/json`（否则 415）。`/ws` 的文本帧用**同一套**消息格式；控制台优先走 `/ws`，连不上才退回 `POST /input`。

| `kind` | 必填参数 | 可选参数 | 作用 |
|---|---|---|---|
| `key` | `key` 或 `code` | `down`（默认 `true`）、`ctrl`/`shift`/`alt`/`meta` | 按物理键位发一次按键；`code` 优先，`key` 兜底（仅半角 ASCII） |
| `click` | `x`、`y` | `button`（默认 1；2=右，4=中） | 在像素坐标点一下 |
| `move` | `x`、`y` | `buttons`（按钮位图，默认 0） | 移动指针 |
| `down` | `x`、`y` | `button`（默认 1） | 按下（拖拽起始） |
| `up` | `x`、`y` | — | 松开；服务端会补足最短按住时长 |
| `scroll` | `amount` | — | 垂直滚轮，正数向上 |
| `hscroll` | `amount` | — | 水平滚轮 |
| `release` | — | — | 释放所有修饰键与主键（页面失焦时用） |
| `combo` | `combo`（如 `ctrl+alt+delete`） | `hold`（≥0.004）、`settle`（≥0.003） | 四步发组合键 |
| `reset` | — | — | 复位 MCU 并重连 USB（页面**没有**暴露这个按钮） |
| `usbswitch` | — | `mode`（默认 `target`） | 切换 USB-A 口归属（`master`/`target`/`float`） |
| `usbstatus` | — | — | 查询当前路由，返回 `{"ok":true,"status":…}` |
| `rgb` | `r`、`g`、`b` | — | 设置板载灯颜色；控制台的「灯」滑杆只改 `g` |

- 未知 `kind`：`POST` 返回 **400** 与 `{"ok":false,"error":"未知类型 X"}`；`/ws` 回一条 `{"type":"error","msg":…}`，连接不断。
- `POST /input` 的 body 上限 64 KiB，超过直接 **413 too_large**（不读 body，直接关连接）。
- `Content-Length` 非法/负数 → 400 `bad_length`；JSON 解析失败 → 400 `{"ok":false,"error":"bad json"}`。

```bash
# 在仓库根目录：带 Origin 的一次点击（POST 必须带合法 Origin）
curl -s -b /tmp/q05-cookie.txt \
  -H 'Content-Type: application/json' -H 'Origin: http://127.0.0.1:8000' \
  -d '{"kind":"click","x":960,"y":540}' http://127.0.0.1:8000/input
```

<a id="auth"></a>
## 认证与拒绝

校验顺序固定为 **Host → Origin → Cookie**，先失败先返回：

| 步骤 | 失败 | 状态码 + 原因码 |
|---|---|---|
| Host 必须是 `127.0.0.1:<port>` / `localhost:<port>` / `[::1]:<port>`，且只能有 1 个 `Host` 头 | 否 | `400 bad_host` |
| `Origin` 存在时必须等于 `http://` 加同一组回环地址；`null` 单独拒绝 | 否 | `403 bad_origin` / `403 null_origin` |
| `Origin` 缺失：`GET` 放行，`POST`/WS 拒绝 | 否 | `403 no_origin` |
| Cookie `q05_token` 必须存在且与进程内令牌等值 | 缺失 | `401 no_cookie` |
| | 不匹配 | `401 stale_cookie` |

- Cookie 属性：`HttpOnly; SameSite=Strict; Path=/`，**当前刻意不加 `Secure`**（回环走 HTTP）。
- 401 时控制台自动刷新一次页面重新拿 Cookie（`sessionStorage` 里有一次性标记，避免服务真挂了导致刷新死循环）。
- WS 握手同样走这套校验，因此浏览器发起的 `/ws`、`/raw` 必须带 `Origin`。

<a id="ws"></a>
## WebSocket：`/ws` 与 `/raw`

| | `/ws`（输入） | `/raw`（画面） |
|---|---|---|
| 用途 | 输入事件，天然有序 | 零压缩 YUY2 原始帧 |
| 帧类型 | 文本帧，JSON（格式同 `/input`） | 二进制帧，opcode `0x82` |
| 并发 | **只允许 1 条**，第二条直接 `429 too_many_ws` | 多客户端共享同一份编码结果，无单连接限制 |
| 单帧上限 | 64 KiB；超限服务端发 **close 1009**（message too big）后断开 | 1080p 时每帧 4,147,200 字节；>65535 字节用 64 位长度头 |
| 超时 | 空闲 300s 断开（防占线程） | 发送超时 3s 后断开（客户端不读时不再钉死线程） |

- `/raw` 不是「每帧一条固定消息」：服务端只在采集产生新帧时才发，同一份 payload 会被多个连接共享。
- `/ws` 收到非法 JSON 会静默跳过该帧，不断连接；收到 ping 会回 pong。

<a id="errors"></a>
## 错误码速查

| HTTP | 原因码 | 触发 |
|---|---|---|
| 400 | `bad_host` | `Host` 缺失/重复/不在回环白名单 |
| 400 | `bad_length` | `Content-Length` 非法或负数 |
| 400 | `bad json` | `POST /input` 的 body 不是合法 JSON |
| 401 | `no_cookie` / `stale_cookie` | 没有 Cookie / 令牌过期（服务重启后） |
| 403 | `bad_origin` / `null_origin` / `no_origin` | Origin 不合法 / 为 `null` / `POST` 与 WS 缺失 |
| 404 | `not_found` | POST 到 `/input` 以外的路径 |
| 404 | （text/plain） | GET 未知路径，body 为 `not found` |
| 405 | `bad_method` | 非 GET/POST，响应带 `Allow: GET, POST` |
| 413 | `too_large` | `POST /input` 的 body 超过 64 KiB |
| 415 | `bad_content_type` | `Content-Type` 不是 `application/json` |
| 429 | `too_many_ws` | 已有 `/ws` 连接时再连一条 |

拒绝响应体统一为 `{"ok": false, "error": "<原因码>"}`，**不回显** Cookie、Origin、Host 或令牌。例外：`GET` 未知路径返回 `404 text/plain: not found`。

## 相关

- [浏览器控制台](../guide/web-console.md#controls)
- [安全边界](../operations/security.md#host-origin)
- [架构](../architecture.md#web)
