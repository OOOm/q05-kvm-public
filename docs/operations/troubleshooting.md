# 故障排查

> 上级：[文档地图](../README.md)

按「症状 → 原因 → 动作」组织。先记住三个现场：

| 现场 | 命令 / 位置 |
|---|---|
| 页面状态栏 | 顶部工具栏右侧的 `#log`，所有提示与错误都写这里；fps 位显示 `ERR` 说明 `/status` 请求失败 |
| 服务日志 | `logs/webconsole.log`；跟踪用 `./kvm log`（默认 40 行，`./kvm log 100` 看更多） |
| 服务状态 | `./kvm status`；设备体检 `./kvm check`；`curl -s http://127.0.0.1:8000/status`（需 Cookie） |

```bash
# 在 q05-kvm 目录
./kvm status
./kvm log 100
./kvm check
```

<a id="no-signal"></a>
## 画面无信号 / 彩条 / 黑屏

| 症状 | 原因 | 动作 |
|---|---|---|
| 彩色竖条 | 被控端关机或 HDMI 没接时，采集芯片自己输出的 SMPTE 彩条（芯片行为，改不了） | 正常现象；服务端默认替换成占位帧。想关掉替换只能在直接起服务时加 `python -m q05kvm.web --no-bars`（`./kvm` 不转发这个开关） |
| 占位帧「无信号」 | 服务端连续 3 帧识别为彩条后切换（`NO SIGNAL` 只出现在「没有摄像头」那条路径） | 看被控端是否开机、HDMI 是否插紧 |
| 刚刷完机就彩条、按键也没反应 | 刷机拔插后 Windows 丢了外接显示器，没有自动切回 | **在被控端按 `Win + P`，选「复制」或「扩展」**，再测输入 |
| 黑屏但 `/status` 正常 | 浏览器标签被后台节流，或 WebGL 初始化失败 | 切回前台；状态栏出现 `WebGL 不可用…` 时说明已退回 JPEG 通道 |
| 只有一个窗口有画面 | USB 线只供电不走数据，或插的是 USB2 口 | 换**数据线** + USB3 口（线材影响见 [架构·视频链路](../architecture.md#video)） |

<a id="fps"></a>
## 帧率低 / 卡顿

按顺序查：

1. **先看是不是被夹档**：`/status` 里 `capture.fps_effective` 明显小于 `fps_requested`，说明线材/格式把帧率压下来了。解法是换 USB3 数据线，或改用 MJPEG 模式（`./kvm fast`）。
2. **看是不是 USB2**：`./kvm check` 会报链路速度（`./kvm status` 不报）。未压缩模式对线材极敏感，`./kvm native` 跑不动时先用 `./kvm fast` 顶着。
3. **看是不是显示侧在拖**：`/status` 的 `write_ms` 变大会拖慢发送（浏览器来不及解码），关掉其它标签页、缩小窗口再试。
4. **看采集格式**：需要实际格式/分辨率时跑 `./kvm probe` —— 它会**先停掉服务**（探测要独占设备），看完记得重新 `./kvm`。
5. **看门狗**：`/status` 的 `capture.watchdog` 若长期停在 `backoff`，说明自愈在反复重设格式；这条路径只有离线证据（⚠️ 未验证，见 [假设 A8-3](../HARDWARE_ASSUMPTIONS.md)）。

<a id="offset"></a>
## 点击位置偏移

根因几乎总是**分辨率链没对齐**：被控端输出分辨率 = 采集卡拿到的分辨率 = 创建 `KVM(screen_size=...)` 时喂的值。

```bash
# 在 q05-kvm/agent
./.venv/bin/python -m q05kvm.cli shot /tmp/calib.png   # 先量真实尺寸
```

- 打开 `/tmp/calib.png`，看像素尺寸是否等于你以为的分辨率；不等就改 `screen_size`。
- 浏览器里的 `1:1`、放大档位、窗口大小**只影响显示**，坐标换算按显示尺寸映射回原生像素，不会因为缩放而偏。
- `doctor` 能先把依赖→USB→设备→摄像头整条链路过一遍。

<a id="keys"></a>
## 按键/打字异常

| 症状 | 原因 | 动作 |
|---|---|---|
| 按什么都没反应 | 键盘没被捕获；或焦点在别的窗口 | 点一下画面（状态栏出现 `键盘已转发到 Windows`），再按 `Esc` 释放 |
| 同时按多个键会丢 | 键盘端点只有 6KRO | 一次不超过 6 个普通键 |
| 输入的全是大写 / 大小写反了 | 被控端 CapsLock 状态 | `Toolkit.type_text` / `cli type` 会先 `ensure_caps_off()`；直接调 `KVM.type_text()` 需用 `type_text_verified()` |
| `?` `:` 和全角字符打不出 | 按字符反推会失败 | 页面按**物理键位**（`event.code`）转发，用页面就正常；自写脚本别按字符查表 |
| 中文打不进去 | HID 键盘没有输入法 | 键盘只能打 US 布局 ASCII；中文走外部剪贴板方案（🔧 计划/外部，见 [通道](../guide/channels.md#mail)） |
| Python 报 `ValueError` | `char_to_hid()` 遇到不支持的字符，宁报错不静默 | 换 ASCII，或先用 OCR 确认目标框状态 |

<a id="screenshot"></a>
## 截图按钮不工作

对照状态栏文案：

| 文案 | 原因 | 动作 |
|---|---|---|
| `已复制 1920×1080 PNG` | 成功 | 直接粘到目标应用验证 |
| `已复制 … PNG（画面无信号）` | 复制到的是占位帧 | 先解决 [无信号](#no-signal)，再截 |
| `剪贴板不可用，已下载 PNG（…）` | 浏览器没有 `navigator.clipboard`/`ClipboardItem`，或写剪贴板被拒 | 去下载目录取 `q05-shot-*.png`；也可以换 Chromium 内核浏览器再试 |
| `截图失败：HTTP 500` | 服务端取帧/编码失败 | `./kvm log` 看服务端异常；确认采集卡还在 |
| `截图失败：不是 PNG（text/html）` | 请求没打到 `/frame.jpg`（例如被重定向/需要登录） | 刷新页面重拿 Cookie；确认没有反向代理 |
| `截图失败：认证已过期，请刷新页面` | 取图 401（服务重启后令牌轮换） | 页面会自动刷新一次；仍失败就硬刷新 |

截图行为与回退细节见 [控制台·截图](../guide/web-console.md#screenshot)。**成功路径 ✅ 已验证**（human-owner 手动点击/粘贴，2026-12-03，本机可用）；上表覆盖失败与回退分支。

<a id="auth"></a>
## 401 / 打不开页面

- **页面 401**：服务重启过（令牌是进程内随机的），旧 Cookie 全部失效。重新打开 `http://127.0.0.1:<port>/` 即可拿新 Cookie；页面本身也会自动刷新一次。
- **`{"ok":false,"error":"no_cookie"}`**：直接在另一个进程里 curl 时没带 Cookie，先 `curl -c` 拿一张。
- **`bad_host`**：你用的不是回环地址（例如 `http://192.168.x.x:8000`），或经过反向代理改了 `Host`。这是设计如此，不要绕过。
- **`too_many_ws`**：已经有另一个标签页占着 `/ws`。第二个标签页的输入会退回 `POST /input`，能用但按下/松开不保证顺序。**同时只开一个控制台标签页**。
- **`不认识的命令`**：`./kvm` 的子命令拼错，跑 `./kvm help` 看清单。

<a id="camera"></a>
## 摄像头权限

- 权限弹窗的对象是**终端 App**（Terminal / iTerm / VS Code），不是 `python`。在「系统设置 → 隐私与安全性 → 摄像头」里给那个 App 打勾。
- 授权后要**重启那个终端**，否则进程继承的仍是旧权限。
- 只想先验证输入、不想碰摄像头：`python -m q05kvm.web --no-camera`，或 `python -m q05kvm.doctor --no-camera`。
- 换终端、换用户、换机器都要重新授权一次。

<a id="port"></a>
## 端口被占用 / 服务起不来

```bash
# 在 q05-kvm 目录
./kvm stop                                  # 先收掉本项目旧实例
lsof -nP -iTCP:8000 -sTCP:LISTEN            # 看是谁占着 8000
Q05_PORT=8010 ./kvm                         # 换端口启动（页面地址同步变）
```

- `./kvm stop` 用 `pkill -f q05kvm.web`，会命中**所有**命令行含 `q05kvm.web` 的进程（不止本项目那一个）；别的程序占着端口要先自己处理。
- `./kvm` 启动前会自动清理旧实例，日志写 `logs/webconsole.log`。
- 起服务用的是 `q05-kvm/agent/.venv/bin/python`，venv 缺失会直接报错（重建见 [上手](../getting-started.md#python)）。

<a id="agent-pitfalls"></a>
## Python 直控的六个坑

1. **USB vendor 设备是独占的**：控制台服务（`./kvm`）开着时，另一个 `q05kvm.cli` 进程打不开设备，报「接口被占用」。浏览器本身不碰 USB，占设备的是那个 Python 服务——两者只能选一个。
2. **摄像头权限给的是进程/App**，见 [摄像头权限](#camera)。
3. **CapsLock 会让打字全错**：`Toolkit.type_text` / `cli type` 会先 `ensure_caps_off()`；直接调 `KVM.type_text()` 不会纠正，要用 `type_text_verified()`。
4. **只能打 US 布局 ASCII**：不支持的字符直接抛 `ValueError`，不会静默丢弃。
5. **视觉判断会出错**：小图标、低对比度文字、加载动画中间态都可能看错。关键步骤后用 OCR 或模板匹配二次确认；每次动作后等 100–200ms 再截图，否则抓到的是上一帧。
6. **分辨率链要对齐**：见 [点击位置偏移](#offset)。

<a id="input-bugs"></a>
## 三个真机输入 bug（设计已规避）

这三条只在真实硬件 + 真实 Windows 上暴露，抓不到的单测很多，记下来免得改回去：

1. **组合键不能塞进一个报告**。真实键盘是四步：先按修饰键 → 再按主键 → 先松主键 → 最后松修饰键。Windows 对 Ctrl+Alt+Del 这类安全序列要求修饰键先被注册，合并发送会被静默丢弃（接口回 `ok:true`，Windows 毫无反应）。
2. **修饰键必须先于主键注册**。`Shift + /` 也要先发一个只有修饰位的报告，否则小写能打、`?` `:` 和大写全打不出。
3. **按物理键位转发，不要按字符**。中文输入法开着时 `Shift + /` 的 `event.key` 是全角 `？`（U+FF1F），按字符查表必失败。

另外，按下与松开是**两次独立请求**，间隔可能只有几毫秒；服务端必须补足最短按住时长，否则被控端 1ms 轮询 + 缓冲区覆盖只会看到「松开」那一帧。实现值见 [架构·输入链路](../architecture.md#input)。

## 相关

- [浏览器控制台](../guide/web-console.md#controls)
- [HTTP/WS 接口](../reference/http-api.md#errors)
- [安全边界](security.md#host-origin)
