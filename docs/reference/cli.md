# 命令行参考

> 上级：[文档地图](../README.md) · 相关：[上手](../getting-started.md#run) · [通道](../guide/channels.md#terminal-frame)

命令查表，不讲原理。装环境见 [上手·Python](../getting-started.md#python)，报错见 [故障排查](../operations/troubleshooting.md)。

<a id="kvm"></a>
## `./kvm`（q05-kvm 目录）

统一入口。它会杀掉旧实例、起新服务、写日志到 `logs/webconsole.log`，并打开页面。

| 命令 | 作用 |
|---|---|
| `./kvm` | 自动检测 USB 速度选模式并启动 |
| `./kvm native` | 未压缩 YUY2 + 60fps（需要 USB3 线） |
| `./kvm fast` | MJPEG + 50fps（兼容任何线） |
| `./kvm safe` | MJPEG + 30fps（省资源） |
| `./kvm max` | **等同于 `native`**（帮助里「另需在页面上点『✦ 极致』」已过时，页面没有那个按钮） |
| `./kvm stop` | 停服务 |
| `./kvm status` | 打印画面尺寸/像素格式/采集 fps/发送 fps/信号/写延迟/最近错误 |
| `./kvm log [N]` | 查看最近 N 行日志（`tail -n N`，不是 follow），默认 40 行 |
| `./kvm check` | 设备体检：枚举 CH582F / MS2131 / 内部 HUB 并判断 USB 档位，再看服务状态 |
| `./kvm probe` | 采集格式探测（**会先停服务**：探测要求独占设备，否则格式停在别人协商的值上） |
| `./kvm start [模式]` | `start` 兼容别名，等价于 `./kvm <模式>` |

模式到参数的映射（`./kvm` 内部写死，会覆盖环境变量）：

| 模式 | FOURCC | fps | 后端 | 自动选择条件 |
|---|---|---|---|---|
| `native`（含 `max`） | `YUY2` | 60 | `avf` | USB 速度 = Super（5G） |
| `fast` | `MJPG` | 50 | `opencv` | USB 速度 = High（480M） |
| `safe` | `MJPG` | 30 | `opencv` | 手动指定 |

- 端口默认 `8000`，可用 `Q05_PORT` 覆盖；地址是 `http://127.0.0.1:<port>`。
- `./kvm check` 只做只读检查；`./kvm probe` 有副作用（停服务）。
- `./start.sh` 只是 `exec kvm "$@"` 的兼容转发，规范入口是 `./kvm`。

也可以直接起服务（调试用）：

```bash
# 在 q05-kvm/agent 目录
python -m q05kvm.web --port 8000
```

参数：`--port`、`--host`（只接受回环）、`--size`（默认 `1920x1080`）、`--camera`、`--fps`、`--backend {auto,opencv,avf}`、`--fourcc`（`MJPG`/`YUY2`）、`--no-bars`、`--no-force-format`、`--no-camera`。`--host` 非回环会以退出码 2 退出。

<a id="cli"></a>
## `python -m q05kvm.cli`（q05-kvm/agent 目录）

全局参数：`--camera <index>`（默认 0）、`--size <WxH>`（默认 `1920x1080`，必须与被控端分辨率一致）。

这两个是 argparse 的全局参数，**必须写在子命令之前**（写在子命令后面会被当成子命令参数而报错）。

| 子命令 | 参数 | 作用 |
|---|---|---|
| `probe` | — | 列出 WCH 设备 |
| `cam` | — | 扫描可用摄像头与分辨率（会弹摄像头权限） |
| `shot` | `<path>`（默认 `shot.png`）、`--scale`（默认 1.0） | 抓一张原生分辨率 PNG 存盘 |
| `status` | — | 读键盘指示灯/KVM 状态 |
| `click` | `x y`、`--right`、`--double` | 在像素坐标点击 |
| `type` | `<text>` | 逐字符输入（自动 `ensure_caps_off`；非 ASCII 抛错） |
| `key` | `<combo>` | 组合键，如 `ctrl+alt+delete` |
| `scroll` | `<amount>` | 滚轮，正数向上 |
| `rgb` | `r g b` | 设置板载灯颜色/亮度 |
| `usb-master` | — | USB-A 切到 Mac（往 U 盘拷东西） |
| `usb-target` | — | USB-A 切到被控端（Windows 看到盘） |
| `usb-status` | — | 查询 USB-A 当前路由 |

- 没有 `usb-float`：断电/悬空只在服务内部使用，CLI 不暴露。
- `KVMError`/`ScreenError` 时打印错误并以退出码 1 结束。

```bash
# 在 q05-kvm/agent 目录
./.venv/bin/python -m q05kvm.cli shot /tmp/calib.png
./.venv/bin/python -m q05kvm.cli --size 1920x1080 --camera 0 shot /tmp/calib.png
./.venv/bin/python -m q05kvm.cli click 960 540
./.venv/bin/python -m q05kvm.cli key ctrl+alt+delete
```

<a id="scripts"></a>
## 脚本（q05-kvm/agent 目录）

| 脚本 | 用途 | 关键参数 |
|---|---|---|
| `run_agent.py "<任务>"` | 内置视觉 agent 循环（OpenAI 兼容端点） | 环境变量见下；任务作为位置参数 |
| `run_bridge.py` | 聊天窗口哨兵通道 | `--input x,y`（必填）、`--transcript x,y,w,h`、`--size`、`--camera`、`--timeout`（默认 180）、`--ping`、`--instruction`、`--done-min-count`（默认 2） |
| `run_terminal.py` | 终端帧通道 | `--click x,y`、`--size`、`--camera`、`--timeout`（默认 300）、`--ping`、`--ask "<问题>"`，或直接给命令 |
| `q05kvm.doctor` | 六段体检 | `--no-camera`、`--no-terminal`、`--terminal-click x,y` |
| `windows/kvm_repl.py` | **被控端** Windows 侧 REPL | `--wrap`（默认 96）、`--page`（默认 26）、`--agent-argv-json`（推荐）或 `--agent-cmd`、`--log-file`、`--exec-timeout`（默认 900） |

```bash
# 在 q05-kvm/agent 目录
./.venv/bin/python run_agent.py "打开记事本，输入 hello world，然后确认"
./.venv/bin/python run_bridge.py --input 960,1040 --ping
./.venv/bin/python run_terminal.py --click 960,540 --ask "总结这份周报"
```

<a id="env"></a>
## 环境变量

| 变量 | 作用域 | 默认 | 含义 |
|---|---|---|---|
| `Q05_PORT` | `./kvm` | `8000` | 服务端口 |
| `Q05_FPS` | `q05kvm.web` | `50` | 目标帧率（`./kvm` 会覆盖） |
| `Q05_BACKEND` | `q05kvm.web` | `auto` | 采集后端（`./kvm` 会覆盖） |
| `Q05_FOURCC` | `q05kvm.web` | `MJPG` | 像素格式（`./kvm` 会覆盖） |
| `Q05_PYTHON` | `tools/run_tests.py` | 未设置时：`.venv/bin/python` → 当前解释器 | 指定测试解释器（优先级最高） |
| `Q05_LINK_SIM_TIMEOUT` | `tests/test_link_sim.py` | `12` | 哨兵预算秒数；CI 设 `30` |
| `Q05_BASE_URL` | `run_agent.py` | `https://api.openai.com/v1` | OpenAI 兼容端点 |
| `Q05_API_KEY` | `run_agent.py` | 空（必填） | API key |
| `Q05_MODEL` | `run_agent.py` | `gpt-4o` | 必须是多模态模型 |
| `Q05_MAX_STEPS` | `run_agent.py` | `25` | 循环步数上限 |
| `Q05_CAMERA` | `run_agent.py` | `0` | 摄像头 index |
| `Q05_SHOTS` | `run_agent.py` | `./shots` | 截图落盘目录 |
| `Q05_NONINTERACTIVE` | `run_agent.py`、`policy.py` | 空 | `1` = 危险动作恒拒绝 |
| `Q05_AUDIT_LOG` | `policy.py` | `./logs/agent-audit.jsonl` | 审计 JSONL 路径 |

## 退出码

| 命令 | 0 | 1 | 2 |
|---|---|---|---|
| `./kvm` | 成功 | 启动失败/服务没运行 | — |
| `python -m q05kvm.cli` | 成功 | `KVMError`/`ScreenError`/没扫到摄像头 | — |
| `python -m q05kvm.web` | 正常退出 | — | `--host` 非回环 |
| `python3 tools/run_tests.py` | 全过 | 有失败/超时（含 compileall） | 环境错误（找不到测试/node/解释器） |

## 相关

- [上手：第一次运行](../getting-started.md#run)
- [通道：终端帧与聊天哨兵](../guide/channels.md#overview)
- [开发与测试](../development.md#test-ci)
