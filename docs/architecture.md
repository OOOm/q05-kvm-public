# 架构

> 上级：[文档地图](../README.md) · 相关：[HTTP/WS 接口](reference/http-api.md#routes) · [安全边界](operations/security.md#boundary)

三条链路：**画面**（HDMI → UVC → 浏览器）、**输入**（浏览器 → USB vendor 包 → HID）、**控制面**（回环 HTTP/WebSocket）。拓扑图全仓只在本页出现一份，其他文档链接到对应小节。

<a id="topology"></a>
## 硬件拓扑

```
Windows（被控端）
  │ HDMI out                    │ USB（键鼠）
  ▼                             ▼
┌──────────────────── Q0.5 ────────────────────┐
│  HDMI-in ──> MS2131（USB 3.0 采集，UVC）      │
│  USB「被控」──> CH582F（USB 1.1 全速，HID）   │
│                       │                       │
│                 SL2.1s HUB（USB 2.0）          │
│                       │                       │
│  USB-A（切换芯片，固件 0x6F）← 摆渡用          │
└───────────────────────┼───────────────────────┘
                        │ USB-C（USB3 数据线）
                        ▼
                       Mac（主控端）
```

| 部件 | 角色 | 关键事实 |
|---|---|---|
| MS2131 | 采集芯片 | 走**独立的超高速对**，不经那颗 USB 2.0 HUB；所以换 USB3 线能解锁未压缩 |
| CH582F | 键鼠 | 全速 12Mbps，帧周期 1ms；固件改成厂商自定义接口类（`0xFF`），pyusb 才能 `claim_interface` |
| SL2.1s | USB 2.0 HUB | 只挂在低速侧；画面高速通道不经过它 |
| USB-A + 切换芯片 | 摆渡口 | 可在 Mac / 被控端之间路由 U 盘，靠固件 `0x6F` 命令；⚠️ 硬件行为未实测（见 [PROVISION](../q05-kvm/provision/PROVISION.md)） |

被控端不装任何软件：插上就是「一个键盘 + 一个鼠标 + 一个摄像头」。

<a id="video"></a>
## 视频链路

```
HDMI ──> MS2131 ──> 采集后端 ──> Console.frame() ──┬──> /frame.jpg（单帧编码）
                    (YUY2/MJPEG)                  ├──> /stream.mjpg（每客户端循环）
                                                  └──> /raw feeder 线程（YUY2 原始字节）
```

### 两个采集后端

| 后端 | 怎么开 | 像素格式 | 说明 |
|---|---|---|---|
| AVFoundation 原生（`q05kvm.avf`） | 默认（`--backend auto`/`avf`） | YUY2（`yuvs`）等 | 直接 `AVCaptureSession`，**会话启动之后**再切 `activeFormat` 才生效 |
| OpenCV（`q05kvm.screen`） | AVF 不可用或 `--backend opencv` | MJPEG | OpenCV 打开设备时会把格式重置回 MJPEG，**拿不到未压缩** |

AVF 路径的格式选择按「精确优先/最近端点」打分（`_pick_format`），先设 `activeVideoMin/MaxFrameDuration` 再回读生效值；`--no-force-format` 可让系统自己协商。

> 格式选择、帧时长回读与回落路径只有离线证据：⚠️ 未验证，见 [假设 A8-1～A8-4](HARDWARE_ASSUMPTIONS.md)。

### 实测档位

同一块板子，换一根线描述符里的能力完全不同：

| 项目 | 实测 | 能否再提 |
|---|---|---|
| 最高分辨率 | **1920×1080** | ❌ 描述符里没有更高档位 |
| 采集帧率 | **60 fps** | ❌ 芯片标称上限 |
| 未压缩 YUY2 1080p | **60 fps**（USB3） | ❌ 已到顶；USB2 线下只有 5–10 fps |
| MJPEG 1080p | 10–60 fps（USB3）/ 10–50 fps（USB2） | ❌ UVC 只暴露背光/亮度/对比度/增益 |

清晰和流畅可以同时要，前提是 USB3 线。

### 帧率策略与看门狗

- `choose_frame_rate` 从设备支持的时长区间里挑最接近目标的一档；被夹档时 `fps_clamped=true`，启动日志和 `/status` 都会显示 `requested→effective`。
- 看门狗每 8s 醒来，采 2s 窗口算实测帧率；低于 `max(5.0, 0.75 × configured)` 判不健康。
- 连续不健康先 `heal`（重设格式）最多 3 次，仍不健康就进 `backoff`，60s 内不再重设——避免「每 10 秒自愈一次」的假故障刷屏。
- ⚠️ 阈值手感与回落行为未验证，见 [假设 A8-3](HARDWARE_ASSUMPTIONS.md)。

<a id="input"></a>
## 输入链路

```
浏览器事件 ──> /ws（JSON，主路）──> Console.handle_input（单锁串行）
      └────> POST /input（WebSocket 未连时的退路）
                                   │
                                   ▼
                    KVM：EP1 写 10 字节 vendor 包
                                   │
                                   ▼
              CH582F ──> 被控端 HID（键盘/鼠标端点）
```

- **为什么用长连接**：每个鼠标事件一次 HTTP 请求，100Hz 就是每秒 100 个，而且按下/松开可能被多线程打乱顺序；`/ws` 天然有序。HTTP POST 只是退路。
- **鼠标移动合帧**：页面把 `mousemove` 按 **3ms**（约 330Hz）合一次，配合固件 1ms 轮询；拖拽时同一包带上按钮位，避免被判成「取消拖拽」。
- **滚轮累积量化**：触控板一次轻扫会产生几十个 wheel 事件，按像素量累积满一格才发一格。
- **最短按住**：键盘 `min_hold = 0.03`（30ms），鼠标 `min_btn_hold = 0.035`（35ms）。按下与松开是两次独立请求，间隔可能只有几毫秒，不补足的话被控端 1ms 轮询 + 缓冲区覆盖只会看到「松开」那一帧。
- **组合键四步**：先单独按修饰键 → 带主键 → 先松主键 → 最后松修饰键。Ctrl+Alt+Del 这类安全序列要求修饰键**先被注册**，合并成一个报告会被静默丢弃。
- **物理键位**：页面发 `event.code`（如 `Slash`），服务端查 `CODE_TO_HID`；只有拿不到 code 时才按字符反推（仅半角 ASCII）。这样全角/半角、不同键盘布局都由被控端输入法决定。
- **6KRO**：键盘端点同时最多 6 个普通键，超了会丢。
- **CapsLock**：`ensure_caps_off()` 先读键盘指示灯再纠正；`Toolkit.type_text` 与 `cli type` 会调用，直接调 `KVM.type_text()` 不会（用 `type_text_verified()`）。
- **坐标链**：被控端输出分辨率 = 采集分辨率 = `KVM(screen_size=...)`。页面用「显示尺寸 → 原生像素」换算，1:1 与放大只影响显示。

固件的鼠标轮询补丁把两个端点从 10ms 改成 1ms（改 2 个字节，`0x267A`/`0x2693`），详见 [开发·固件补丁](development.md#firmware-patch)。

> USB 写超时后的「可重放」假设、重连后的鼠标状态保留，都只有离线证据：⚠️ 未验证，见 [假设 A6-1/A6-2/A7-1/A7-2](HARDWARE_ASSUMPTIONS.md)。

<a id="web"></a>
## Web 控制面

`q05kvm.web` 用标准库 `ThreadingHTTPServer`：**每个连接一个线程**，输入处理在 `Console.lock` 下串行。

| 组件 | 行为 |
|---|---|
| 页面 `GET /` | 每次请求重新读 `web_console.html`（改前端刷新即生效，不用重启）；同时下发新 Cookie |
| `/frame.jpg` | 当场取最新帧编码一次；`w=0` 不缩放，`fmt=png` 走无损 PNG |
| `/stream.mjpg` | 每客户端一个循环：有新帧才编码发送，采集卡住超过 0.5s 才补发；PNG 模式限速到约 18fps |
| `/raw` feeder | **一个后台线程**把最新帧转成 YUY2 放进槽里，所有 `/raw` 客户端共享同一份 payload；无连接时 0.1s 空转一次 |
| `/ws` | 单连接槽（`threading.Lock`），第二条直接 429；帧上限 64 KiB，超限发 close 1009 |
| `/status` | 页面每 2s 轮询，给 fps、`no_signal`、`capture.*` |

细节（参数、状态码、错误码）在 [HTTP/WS 接口](reference/http-api.md#routes)，不在此重复。

<a id="auth"></a>
## 认证调用链

```
启动：check_bind_host(--host) ──非回环──> 退出码 2
请求：Host 校验 ──> Origin 校验 ──> Cookie 校验 ──> 业务处理
        │             │               │
    400 bad_host   403 bad_origin   401 no_cookie / stale_cookie
```

- 顺序固定，先失败先返回；`GET /` 是唯一免令牌入口（只校验 Host，然后发 Cookie）。
- `GET` 允许缺 `Origin`（`img` 这类同源标签的请求不带），但带了不合法 Origin 仍拒；`POST` 与 WebSocket 强制要求 `Origin`。
- 令牌是进程内随机值，重启即轮换；Cookie 为 `HttpOnly; SameSite=Strict; Path=/`，**无 `Secure`**（回环 HTTP）。
- 这是**浏览器边界**，不是 OS 边界：同机其他账号能拿到 Cookie，见 [安全边界](operations/security.md#boundary)。

<a id="no-signal"></a>
## 无信号判定

被控端关机或 HDMI 未接时，MS2131 自己输出一张 SMPTE 彩条（芯片行为，改不了）。服务端识别后替换成安静的占位帧：

| 步 | 判据 |
|---|---|
| 1 | **竖直方向完全一致**：抽 5 行与中位数行比较，偏差 ≤14 才算（真实画面做不到） |
| 2 | 横向 5–14 个**大色块**（按边缘段计数，不是按变化像素） |
| 3 | 每个色块是**高饱和色或纯白/纯黑**（彩条里两类都有） |
| 4 | **连续 3 帧**命中才切换 `no_signal=true`；恢复时立即清零 |

宁可漏判（显示彩条）也不误判（盖掉真实画面）。`--no-bars` 可整体关掉替换。占位帧尺寸取**实际帧的 `shape`**，所以 `/frame.jpg`、`/stream.mjpg`、`/raw` 的尺寸契约不变。

## 相关

- [HTTP/WS 接口](reference/http-api.md#routes)
- [浏览器控制台](guide/web-console.md#controls)
- [开发与测试](development.md#layout)
