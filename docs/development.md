# 开发与测试

> 上级：[文档地图](README.md) · 相关：[架构](architecture.md#topology) · [命令行](reference/cli.md#kvm)

面向要改代码、修 CI、刷固件的人。产品怎么用不在这里，见 [上手](getting-started.md#run)。

<a id="layout"></a>
## 仓库结构

```
Q05/
├── README.md              仓库门面（入口 + 链接）
├── ROADMAP.md             时间线与下一步
├── Makefile               make check → tools/run_tests.py
├── docs/                  主文档集（你在这里）
│   ├── missions/          Mission 台账（历史，只读）
│   └── remote-ops.md      历史总纲（只链接，不改）
├── tools/                 run_tests.py / scan_secrets.py / hw_accept.py / check_docs_links.py
├── board/                 板子照片
├── sessions/              与 AI 的完整对话（敏感，勿提交）
└── q05-kvm/
    ├── kvm                统一入口脚本（10 种模式）
    ├── start.sh           兼容转发 → kvm
    ├── agent/             Python 驱动 + Web 控制台 + 测试
    │   ├── q05kvm/        device / screen / avf / protocol / keymap / web / tools / policy ...
    │   ├── tests/         test_*.py（自动发现，不写死清单）
    │   ├── windows/       Windows 端 REPL + QR 渲染端（含 npm 依赖）
    │   └── requirements.lock.txt
    ├── firmware/          两个可刷 hex + SHA256.txt + _broken/
    ├── build/build_mac.sh 固件构建脚本（源码不在本仓库）
    ├── tools/             wchisp、verify_artifacts.py
    ├── provision/         摆渡包生成（stage.py）
    └── logs/              运行日志（gitignore）
```

<a id="deps"></a>
## 依赖与环境

```bash
# 在 q05-kvm/agent 目录
python3 -m venv .venv
./.venv/bin/pip install -r requirements.lock.txt
```

- 需要 Python ≥3.12（lock 里 `numpy==2.5.4` 的下限；本机用 3.14.7 验证）。
- **安装只认 `requirements.lock.txt`**：它钉死完整依赖。`requirements.txt` 只声明直接依赖与下限。
- 改依赖后必须在**干净 venv** 里重新生成 lock，别在开发机的 `.venv` 里做（会把多余包带进去）：

```bash
# 在 q05-kvm/agent 目录
python3 -m venv /tmp/q05-lock
/tmp/q05-lock/bin/pip install -r requirements.txt
/tmp/q05-lock/bin/pip freeze > requirements.lock.txt
```

- `libusb-package` 自带 libusb 二进制，不需要 brew。
- `.venv` 不随仓库复制（写死了绝对路径），换目录就要重建。

<a id="test-ci"></a>
## 测试与 CI

所有离线测试走一个入口，**自动发现** `q05-kvm/agent/tests/test_*.py`，不写死清单：

```bash
# 在仓库根目录
make check                                   # 等价于 tools/run_tests.py，退出码 0 = 全过
python3 tools/run_tests.py --fail-fast       # 本地快循环
python3 tools/run_tests.py --only test_web_auth --timeout 300
python3 tools/run_tests.py --list            # 列出每条可运行命令
```

7 个开关：

| 开关 | 作用 |
|---|---|
| `--fail-fast` | 第一个失败/超时就停 |
| `--only <子串>` | 只跑文件名含该子串的测试，可重复 |
| `--exclude <glob>` | 按 glob 排除（匹配文件名或路径），可重复 |
| `--list` | 只列发现到的测试 |
| `--timeout <秒>` | 单脚本超时，默认 180 |
| `--python <路径>` | 指定解释器（优先级最高） |
| `--require-node` | 找不到 node 按环境错误退出（CI 用） |

解释器优先级：`--python` > `Q05_PYTHON` > `q05-kvm/agent/.venv/bin/python` > 当前解释器。
退出码：`0` 全过；`1` 有失败/超时（含 compileall 失败）；`2` 环境错误（找不到测试 / node / 解释器）。

`run_tests.py` 最后会跑一次 `compileall`，覆盖 `q05-kvm/agent/q05kvm`、`tests`、三个 `run_*.py`、`q05-kvm/tools`、`tools`。

CI 两个 job（`.github/workflows/ci.yml`）：

| job | 平台 | 内容 |
|---|---|---|
| `tests` | macOS | setup-python 3.14 + 按 lock 安装 + `node -v` + `npm ci`（`q05-kvm/agent/windows`）+ `run_tests.py --require-node` |
| `secrets` | Ubuntu | `python3 tools/scan_secrets.py` |

CI 里设了 `Q05_LINK_SIM_TIMEOUT=30`（虚拟机的 Vision OCR 比本机慢约 3 倍，默认 12s 不够）。合并前 `gh pr checks <PR>` 两个 check 必须全绿——仓库是 private + free 计划，不支持把 check 设为 required，这是流程约定。

<a id="artifacts"></a>
## 产物校验

固件与刷机工具都钉了哈希，清单是 `q05-kvm/firmware/SHA256.txt`（3 条：两个 hex + `tools/wchisp`）。

```bash
# 在 q05-kvm 目录
python3 tools/verify_artifacts.py          # 期望：3 个产物全部通过
python3 tools/verify_artifacts.py --self-test
```

退出码：`0` 全部通过；`1` 哈希不符；`2` 文件缺失；`3` 清单问题（格式坏、路径逃逸、重复条目、清单未覆盖已跟踪产物）。`q05-kvm/agent/tests/test_artifacts.py` 在离线测试里复跑同一套校验。

<a id="firmware"></a>
## 固件产物与来历

| 文件 | 是什么 |
|---|---|
| `firmware/KVM-Card-Mini-HIDpatch.hex` | ElluIFX 官方 release 1.5 原版二进制，只改 **1 个字节**：配置描述符 `bInterfaceClass: 0x03 (HID) → 0xFF (厂商自定义)`，让 macOS 不接管接口、pyusb 才能 `claim_interface` |
| `firmware/KVM-Card-Mini-bInterval1ms.hex` | 在 HIDpatch 上再改 **2 个字节**（端点轮询 10ms → 1ms），见 [固件补丁](#firmware-patch) |
| `firmware/_broken/KVM-Card-Mini-WebUSB.hex` | 反面教材：用本机 GCC 15 编出来的，刷入后设备不枚举（**不要刷**） |

协议、中断、时序全部是上游作者用 MounRiver GCC 8.2 编译并验证过的原版；哈希以 `firmware/SHA256.txt` 为准，不在此重复。

<a id="firmware-build"></a>
## 重新编译固件（不推荐）

```bash
# 在 q05-kvm 目录
bash build/build_mac.sh
```

- 工具链：xPack `riscv-none-elf-gcc` 的 macOS arm64 包（脚本里默认 `/tmp/tc/xpack-riscv-none-elf-gcc-15.2.0-1`，路径不同就改 `TOOLCHAIN=`）。
- **本仓库只带构建脚本，不带固件源码**：`src/Main.c`、`StdPeriphDriver/`、`RVMSIS/`、`Lib/`、`Ld/` 需要按上游 `ElluIFX/KVM-Card-Mini-PySide6`（`web` 分支）的目录结构放到 `q05-kvm/build/` 下才编得动。
- 关键坑：`-march` 必须带 `_zicsr`（`rv32imac_zicsr`），否则新版 GCC 编不过 `csrr`。

> ⚠️ **不要用本机 GCC（Homebrew / GCC 13+）重新编译。** 源码里的中断函数写作 `__attribute__((interrupt("WCH-Interrupt-fast")))`，这是 MounRiver 的私有扩展；新版 GCC 只报一条 warning 然后**忽略**它，所有中断函数被编成普通函数（缺 `mret`），刷进去设备根本不枚举。验证记录见 `firmware/_broken/README.md`。

<a id="firmware-patch"></a>
## 固件补丁：鼠标轮询 10ms → 1ms

只动两个字节，其余与原固件完全一致：

| 固件地址 | 含义 | 原值 | 新值 |
|---|---|---|---|
| `0x267A` | 端点 `0x82`（绝对鼠标）的 `bInterval` | `0x0A`（10ms） | `0x01`（1ms） |
| `0x2693` | 端点 `0x83`（相对鼠标）的 `bInterval` | `0x0A`（10ms） | `0x01`（1ms） |

- 键盘端点本来就是 1ms；改的是两个鼠标端点。
- **已验证可用（2026-11-06）**：刷入后输入完全正常，键盘鼠标都能用。
- 配合网页端 3ms 的鼠标移动节流，被控端每秒可取 1000 次报告（见 [架构·输入链路](architecture.md#input)）。
- **刷完必须在被控端按 `Win + P` 切回外接显示**：刷机要拔板子，Windows 会丢外接显示器且不会自动切回，画面变彩条、按键没反馈，极易误判成补丁把输入搞坏。

<a id="contribute"></a>
## 贡献与提交门禁

提交前至少跑：

```bash
# 在仓库根目录
python3 tools/run_tests.py --fail-fast     # 或 make check 跑全量
python3 tools/scan_secrets.py              # 无 FAIL 级命中
```

- 改文档还要跑 `python3 tools/check_docs_links.py`（相对链接、显式 `<a id>` 锚点、禁止图片）；它不是可选项，`test_docs_links.py` 里有一个 check 会调它。
- **不新增二进制**：截图、`board/` 之外的照片、任何图片都不进仓库；图用 ASCII 或 Mermaid，同一张图全仓只放一处。
- **历史/证据文档不改**：`docs/remote-ops.md`、`docs/HARDWARE_ASSUMPTIONS.md`、`docs/Q05_CODE_REVIEW_*`、`docs/*PLAYBOOK.html`、`q05-kvm/RECAP.html`、已关闭的 `docs/missions/**` 只链接、不重写。
- 不提交 `sessions/`、`shots/`、`logs/`、`.venv/`、`node_modules/`。
- 产物改动要同步 `firmware/SHA256.txt` 并跑 `verify_artifacts.py`。
- 一个分支一个 PR；PR 写清改动、原因、影响面、精确测试命令与结果、剩余风险。合并门槛：Review APPROVE + CI 两项全绿。

## 相关

- [架构](architecture.md#topology)
- [命令行](reference/cli.md#kvm)
- [故障排查](operations/troubleshooting.md)
