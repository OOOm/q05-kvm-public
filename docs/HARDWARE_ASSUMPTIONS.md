# 硬件验收假设清单

本文件列出 **目前只有离线（假设备 / 假 provider / 纯函数）证据、尚未在真机上验证** 的假设。
设备到位后先跑：

```bash
python3 tools/hw_accept.py --list
python3 tools/hw_accept.py --check all          # 只读项，不改被控端状态
python3 tools/hw_accept.py --check input-move --allow-input   # 会真的移动鼠标
python3 tools/hw_accept.py                      # 无参数 = dry-run，不访问设备
```

每一项都写清：假设、依赖代码、假设不成立的后果、验证方法、当前状态。
**没有真机结论之前，不要对外声称这些功能已硬件验证。**

---

## 1. #6：USB 写超时与「可重放」假设

### A6-1 绝对坐标包补发不会造成重复事件

- **假设**：固件把 `CMD_MOUSE_ABS` 当作「绝对位置 + HID 状态快照」；写超时后补发一帧
  `buttons=0, wheel=0` 的同一坐标包，与只发一次等价，不会产生第二次点击/移动副作用。
- **依赖代码**：`q05-kvm/agent/q05kvm/device.py` 的 `_replayable()` / `_send()`。
- **不成立的后果**：如果固件把绝对包转成相对增量，补发会多走一段/多点一次；
  `_replayable` 的「纯移动可重放」前提失效。
- **怎么验证**：
  1. 连接真机，`./kvm native`；
  2. 把鼠标移到某个**无副作用**区域，记录当前位置；
  3. 在 `KVM._send` 的写路径人为触发一次 `USBTimeoutError`（临时用调试器/假设备包装，
     或拔插 USB 线制造掉线）；
  4. 观察是否出现「一次移动变成两次」，以及日志里是否出现 `KVMWriteUncertain`。
  5. 只读探针：`python3 tools/hw_accept.py --check usb-speed` 确认链路是 USB3。
- **当前状态**：未验证（仅 `tests/test_usb_timeout.py` 的假设备逻辑）。

### A6-2 不可重放报文在不确定时不会自动重发

- **假设**：键盘、带按键/滚轮的鼠标包、`CMD_RESET` 在超时后只抛
  `KVMWriteUncertain`，不重放；调用方（agent/web）能把它当成「可能已执行」处理。
- **依赖代码**：`device.py::_replayable` / `_send`；`tests/test_usb_timeout.py`。
- **不成立的后果**：如果实际路径仍重放，可能出现双击、重复字符、重复复位。
- **怎么验证**：
  1. 真机上打开一个可清空的输入框；
  2. 用 `tests/test_usb_timeout.py` 的注入思路，在真实 `KVM` 上让某个键盘包首次
     `write()` 抛超时，观察目标端是否只收到一次；
  3. 确认异常文本是 `KVMWriteUncertain`，且 `web.py` 的 `/input` 返回
     `{"ok": false, "error": "KVMWriteUncertain: ..."}`。
- **当前状态**：未验证（离线测试只覆盖假 USB 设备）。

---

## 2. #7：重连后的鼠标状态

### A7-1 `_pos` / `_buttons` 跨 `_reopen()` 保留是安全的

- **假设**：USB 重枚举后，被控端指针不会因为 Mac 侧重新认领设备而移动；保留
  `_pos`（最后一次确认的绝对坐标）与 `_buttons` 仍能正确描述目标端状态。
- **依赖代码**：`device.py` 的 `__init__`、`_send_at()`、`_reopen()`。
- **不成立的后果**：下一次滚轮/移动会把光标甩到旧位置；或误以为某个键还按着。
- **怎么验证**：
  1. `python3 tools/hw_accept.py --check input-move --allow-input`，记下指针位置；
  2. 拔掉 KVM 的 Type-C 再插回（等待枚举完成）；
  3. 不移动鼠标，直接 `./.venv/bin/python -m q05kvm.cli scroll 1`；
  4. 观察目标端指针是否仍在原位置附近，而不是跳到左上角/旧坐标。
- **当前状态**：未验证（仅 `tests/test_mouse_state.py` 的 M8 假设备）。

### A7-2 异常路径 best-effort 释放按键能覆盖真机卡键

- **假设**：`click()`/`drag()` 在 `KVMWriteUncertain` 时补发的 `buttons=0`（用最后确认的
  `_pos`）足以让目标端松开；若设备已掉线，则无副作用。
- **依赖代码**：`device.py::click` / `drag` 的 `except` 分支。
- **不成立的后果**：目标端可能残留按下状态，直到下一次 `button_up()` 或人工点击。
- **怎么验证**：真机拖拽过程中拔线，重连后检查目标端是否仍按着左键；再执行
  `button_up(960,540)` 确认能恢复。
- **当前状态**：未验证（异常释放路径只有假设备测试）。

---

## 3. #8：AVFoundation 格式 / 帧率 / watchdog

### A8-1 设备接受我们选的格式与 min/max 时长

- **假设**：`setActiveFormat_` 接受 `_pick_format()` 选中的 format；
  `setActiveVideoMaxFrameDuration_` 接受对应端点时长（个别固件只支持一个时长）。
- **依赖代码**：`q05kvm/avf.py` 的 `_pick_format()` / `_set_durations()` /
  `_apply_format_while_running()`；`q05kvm/video.py::force_format()`。
- **不成立的后果**：打不开 native 模式；或回落到 OpenCV（画质/延迟变差）；
  或被设备拒绝后在 `_apply` 抛 `AVFError`。
- **怎么验证**：
  1. `./kvm native`，观察启动日志的 `requested→effective` 和像素格式；
  2. `python3 tools/hw_accept.py --check fps-readback`，确认回读的
     `activeVideoMinFrameDuration` / `fps_now` 与 effective 一致；
  3. 若日志出现「设置 maxFrameDuration 失败…回落到 minFrameDuration」，记录该固件行为。
- **当前状态**：未验证（仅 `tests/test_fps_policy.py` 纯函数测试）。

### A8-2 `_apply_format_while_running` 的回落路径可用

- **假设**：会话启动后再设 activeFormat/时长能真正生效；max 时长被拒时回落
  `minFrameDuration` 不会让画面不可用。
- **依赖代码**：`avf.py::_apply_format_while_running()`。
- **不成立的后果**：画面回到 MJPEG/低帧率，或启动时直接抛错。
- **怎么验证**：`./kvm native` 后连续运行 10 分钟，观察 `/status` 的
  `capture.pixel_format`、`fps_configured`、`fps_actual` 是否稳定。
- **当前状态**：未验证。

### A8-3 watchdog 阈值 `0.75×configured` 与 3 次退避的手感

- **假设**：`max(5.0, 0.75 × configured)` 能把「真掉帧」与「固定帧率正常抖动」分开；
  连续 3 次不健康后进入 60s `backoff` 不会掩盖真实故障。
- **依赖代码**：`avf.py::_watchdog_loop()`；`q05kvm/fps.py::health_threshold` /
  `watchdog_step`。
- **不成立的后果**：配置 30fps 时每 10s 误自愈一次；或真实掉帧后长时间不恢复。
- **怎么验证**：`./kvm` 跑 30+ 分钟，轮询 `/status`，观察
  `capture.watchdog`（`ok`/`backoff`）、`capture.heals`、`fps_actual`；
  人为把分辨率/线材降到 USB2 制造掉帧，确认 3 次后 `backoff` 不再持续重设。
- **当前状态**：未验证（`tests/test_fps_policy.py` 只验证纯函数状态机）。

### A8-4 `_pick_format` 新打分不会换到不可用 format

- **假设**：从「最高 maxFrameRate」改为「精确优先/最近端点」后，真机上仍选到
  画面正常、延迟可接受的 format；不会因为优先 30fps 区间而牺牲画质。
- **依赖代码**：`avf.py::_pick_format()`；`video.py::force_format()`。
- **不成立的后果**：native 模式换到另一个 format，出现花屏/掉帧/更高延迟。
- **怎么验证**：`./kvm native` 对比修改前后启动日志中的 format、分辨率、fps、
  像素格式；`--check fps-readback` 记录回读值。
- **当前状态**：未验证。

---

## 4. #9：真实 TTY 审批

### A9-1 TTY 审批在真实被控端场景可用

- **假设**：有 TTY 时 `TTYApprover` 的 y/N、EOF、超时逻辑可用；审批人能根据
  `tool + 坐标 + len/hash` 做出判断；拒绝后模型不重复尝试。
- **依赖代码**：`q05kvm/policy.py::TTYApprover`、`q05kvm/tools.py::Toolkit.call`；
  `run_agent.py` 的 approver 注入。
- **不成立的后果**：危险操作被误批/误拒；或审批提示在真实终端里不可读。
- **怎么验证**：
  1. 在真实终端（非 CI、非管道）设置 `Q05_BASE_URL/Q05_API_KEY/Q05_MODEL`；
  2. 让 agent 执行一次 `click_text` / `type_text`（dangerous）；
  3. 观察 `[审批] ... [y/N]` 提示，分别测试 `y`、`n`、Ctrl-D、超时；
  4. 确认拒绝时目标端没有任何输入，结果里 `error=approval_denied`。
- **当前状态**：未验证（CI 是非交互，恒 DENY；`tests/test_tool_policy.py` 用假 provider）。

---

## 5. #1：浏览器来源边界（不是 OS 边界）

### A1-1 同机其他本地账号可以拿到 Cookie 并控制

- **假设/边界**：控制面 Cookie 只校验 `Host`，不校验来源进程/用户；`GET /` 免令牌
  下发 Cookie。因此**同一台机器上的其他本地账号/进程**也能通过
  `http://127.0.0.1:<port>/` 拿到 Cookie，从而控制 KVM。
- **依赖代码**：`q05kvm/web.py::_serve_index()` 的 Set-Cookie；`_host_reason` /
  `_cookie_state`。
- **不成立的后果**：如果误以为这是 OS 级隔离，会在多用户机器上高估安全性。
- **怎么验证**（在另一本地账号下，假设端口 8000）：
  ```bash
  curl -i -c /tmp/q05-cookie.txt http://127.0.0.1:8000/ | grep -i set-cookie
  curl -s -b /tmp/q05-cookie.txt http://127.0.0.1:8000/status
  ```
  能拿到 `set-cookie` 与 `/status` 即证明边界成立。
- **当前状态**：设计边界已写明；**OS 级隔离（钥匙串/系统授权/0600 令牌文件）不在当前范围**，需要时另开 issue。

---

## 6. 已经用离线证据覆盖的（不是“全都没测”）

以下有可重复的离线测试/门禁，不需要等硬件：

| 范围 | 证据 |
|---|---|
| USB 写超时三态 / 可重放分类 | `q05-kvm/agent/tests/test_usb_timeout.py`（T1–T10，假设备 + 变异自检） |
| 鼠标状态模型 / 重连保留 | `q05-kvm/agent/tests/test_mouse_state.py`（M1–M9，假 KVM） |
| 帧率策略 / watchdog 状态机 | `q05-kvm/agent/tests/test_fps_policy.py`（P1–P14，纯函数） |
| 工具白名单 / 审批 / 审计脱敏 | `q05-kvm/agent/tests/test_tool_policy.py`（A1–A16，假 provider） |
| 控制面令牌 / Origin / Host / 413 | `q05-kvm/agent/tests/test_web_auth.py`（假设备 + 真端口） |
| 产物哈希 / 清单完整性 | `q05-kvm/agent/tests/test_artifacts.py` + `tools/verify_artifacts.py` |
| 全量离线门禁 | `make check`（含 compileall）与 CI |

这些证明的是**逻辑正确性**，不等于**硬件行为正确**；本文件上半部分的假设仍需真机确认。
