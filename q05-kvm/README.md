# 向日葵 Q0.5 → 开源 USB KVM（Mac 控 Windows）

把 ¥100 的向日葵 Q0.5 刷成开源固件，用 Mac 的浏览器直接控制另一台 Windows 机器。
目标机**不装任何软件**，能进 BIOS、能看开机自检、能装系统；全流程在 Mac 上完成。

---

## 1. 刷机（最短路径）

拆壳、按住 BOOT 插 USB-C 进 ISP，以下命令都在 `q05-kvm/` 目录执行：

```bash
# 在 q05-kvm 目录
python3 tools/verify_artifacts.py     # 先核对产物哈希（应输出 3 个 OK）
./tools/wchisp flash firmware/KVM-Card-Mini-HIDpatch.hex
```

买什么、接线、校验与 `Win + P` 见 [上手·刷机](../docs/getting-started.md#flash)；
「不可逆但不会变砖」见 [上手·风险](../docs/getting-started.md#risk)。

## 2. 启动控制台

```bash
# 在 q05-kvm 目录
./kvm                     # 启动 Python 控制台（自动选模式）
open http://127.0.0.1:8000
```

页面就是 `agent/q05kvm/web_console.html`，由 `q05kvm.web` 提供。
每个控件的语义见 [浏览器控制台·控件](../docs/guide/web-console.md#controls)，
接口与参数见 [HTTP/WS 接口·路由](../docs/reference/http-api.md#routes)。

## 3. 浏览器控制台（唯一支持路径）

键盘、鼠标、组合键、灯、截图都在这一页上；页面**没有** USB 口路由控件，
切换主从用 `python3 -m q05kvm.cli usb-master|usb-target|usb-status`（在 `q05-kvm/agent` 下）。

> 旧的独立 WebUSB 客户端已归档到 `attic/webclient-webusb/`，**不支持**，
> 不要再按老教程去用（它的 `relMode` 与符号输入仍是错的）。
> Android / USB-OTG 排在 v1 之后：见 #13。

## 4. 技术细节去哪看

- 产品定位、能力表与明确不做什么 → [产品概览](../docs/product/overview.md#capability)
- 拓扑、视频/输入链路、控制面线程、认证、无信号 → [架构](../docs/architecture.md#topology)
- 控制器实测上限、USB2/USB3 差异 → [架构·视频](../docs/architecture.md#video)
- 固件补丁、重编译、产物校验 → [开发·固件补丁](../docs/development.md#firmware-patch)
- 固件产物来历与 SHA256 → [开发·固件](../docs/development.md#firmware)
- 症状 → 处置 → [故障排查](../docs/operations/troubleshooting.md)

## 5. 用 Agent 控制（不经过浏览器）

```bash
# 在 q05-kvm/agent
python3 -m venv .venv && ./.venv/bin/pip install -r requirements.lock.txt
./.venv/bin/python -m q05kvm.doctor     # 六段体检
./.venv/bin/python -m q05kvm.cli probe  # 看设备在不在
```

安装、16 个工具与审批见 [Python 直控](../docs/guide/agent.md#why) 与 [agent/README.md](agent/README.md)。

## 6. 出处

- 固件/WebClient：<https://github.com/ElluIFX/KVM-Card-Mini-PySide6>（`web` 分支）
- 硬件溯源：<https://github.com/Jackadminx/KVM-Card-Mini>
- Q0.5 刷机先例：<https://github.com/binnehot/KVM_over_USB_Q05>
- 刷机工具：wchisp 0.3.0（macOS arm64，sha256 cbe71a71…）<https://github.com/ch32-rs/wchisp>
