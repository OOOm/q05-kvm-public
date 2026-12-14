# 上手：从零到第一次看见画面

> 上级：[文档地图](../README.md) · 相关：[产品概览](product/overview.md#what) · [控制台](guide/web-console.md#start)

目标：从拆快递到在 Mac 上看到被控端画面并点一下。全程在 Mac 上完成，不需要 Windows，也不需要 MounRiver Studio。固件来历、重编译、完整排障不在这里，分别见 [开发](development.md#firmware-build) 和 [故障排查](operations/troubleshooting.md)。

<a id="prepare"></a>
## 准备

| 物品 | 说明 |
|---|---|
| 向日葵 Q0.5 | ¥80–128，官方店或电商 |
| HDMI 线 ×1 | 2.0 即可，1080p60 足够 |
| USB-C 线 ×1 | **必须是数据线**：很多线只供电不走数据；再接 Mac 的 USB3 口 |
| 撬棒 | 拆壳用，塑料的就行 |

原包装带一根双头 USB-C 线，但仍要自备一根 HDMI 和一根 USB-C，见 [接线](#wire)。

<a id="wire"></a>
## 接线

三根线，顺序错了会让人以为设备坏了：

1. **被控端 HDMI 输出 → Q0.5 的 HDMI-in**（采集画面的入口）。
2. **被控端 USB → Q0.5 标着「被控」的 Type-C**（把键鼠送回被控端）。
3. **Q0.5 标着「主控」的 Type-C → Mac**（Mac 侧会看到 UVC 摄像头 + 一个厂商自定义 USB 设备）。

Windows 侧免驱：插好会自动多出一个键盘、一个鼠标。Mac 侧第一次打开摄像头会弹权限框，见 [权限](#permissions)。拓扑与芯片分工见 [架构·拓扑](architecture.md#topology)。

<a id="flash"></a>
## 刷机

出厂固件会拦着第三方程序，必须换成开源固件。两个可刷版本：`KVM-Card-Mini-HIDpatch.hex`（原版 + 1 字节接口类补丁）和 `KVM-Card-Mini-bInterval1ms.hex`（再加 2 字节把鼠标轮询提到 1ms，推荐）。

### 1. 拆壳

没有螺丝。底板 8 个卡扣，撬棒从小缝慢慢撬，别用蛮力。

### 2. 进 ISP 模式

1. 按住板子上**唯一那颗按钮**（BOOT）不松手；
2. 把「主控 USB3.0」那个口用 USB-C 线插到 Mac；
3. 松开按钮。

顺序反了进不去 ISP——必须先按住再插。

### 3. 核对产物并确认芯片

```bash
# 在 q05-kvm 目录
python3 tools/verify_artifacts.py    # 期望：3 个 OK
./tools/wchisp info                  # 期望：Chip: CH582...
```

- 哈希不对就别刷，先查文件是不是被改动过。
- 报 `No WCH ISP USB device found` 说明没进 ISP 模式：拔掉重来，注意先按住再插。

### 4. 写入固件

```bash
# 在 q05-kvm 目录
./tools/wchisp flash firmware/KVM-Card-Mini-HIDpatch.hex
```

要 1ms 鼠标轮询就刷 `firmware/KVM-Card-Mini-bInterval1ms.hex`（先跑一次 `verify_artifacts.py`）。完成后拔掉，重新插「主控」口正常上电即可。

### 5. 必做的一步

**在被控端按 `Win + P`，选「复制」或「扩展」，把画面切回外接显示。** 刷机时拔过线，Windows 会丢外接显示器且不会自动切回；不切的话画面是彩条、按键也没反馈，很容易误判成刷坏了。

<a id="python"></a>
## Python 环境

只有 Mac 侧需要，且只有 `q05-kvm/agent` 一个环境。

```bash
# 在 q05-kvm/agent 目录
python3 -m venv .venv
./.venv/bin/pip install -r requirements.lock.txt
```

- 需要 Python ≥3.12（lock 里 `numpy==2.5.4` 的下限；本机用 3.14.7 验证）。
- **安装只认 `requirements.lock.txt`**：它钉死完整依赖。`requirements.txt` 只声明直接依赖与下限，供维护时重新生成 lock（见 [开发·依赖](development.md#deps)）。
- 不需要 brew：`libusb-package` 自带 libusb 二进制。
- `.venv` 不随仓库复制（里面写死了绝对路径），换目录就要重建。

<a id="run"></a>
## 第一次运行

```bash
# 在 q05-kvm 目录
./kvm            # 自动检测 USB 速度选模式，然后打开浏览器
```

浏览器会打开 <http://127.0.0.1:8000>。看到画面后：

1. 点一下画面 → 状态栏出现 `键盘已转发到 Windows`，键盘就交给被控端了；
2. 按 `Esc` 释放（状态栏 `键盘已释放`）；
3. 用顶部「截图」把当前帧复制进剪贴板，粘到任意应用验证。

常用命令：

```bash
# 在 q05-kvm 目录
./kvm status     # 画面/帧率/信号
./kvm check      # 设备体检
./kvm stop       # 停服务
./kvm log 100    # 看最近 100 行日志
```

没画面、帧率低、点击偏移的处置见 [故障排查](operations/troubleshooting.md#no-signal)。`./start.sh` 只是兼容旧习惯的转发，规范入口是 `./kvm`。

<a id="permissions"></a>
## 权限（macOS）

| 权限 | 授予对象 | 做法 |
|---|---|---|
| 摄像头 | **启动服务的终端 App**（Terminal / iTerm / VS Code），不是 `python` | 系统设置 → 隐私与安全性 → 摄像头 → 勾选那个 App，然后**重启该终端** |
| 屏幕录制/辅助功能 | 不需要 | 不做 macOS 屏幕录制：截图复制的是采集帧，不抓屏 |
| 网络 | 不需要 | 只监听回环地址 |

- 授权后必须重启终端，否则进程继承的仍是旧权限。
- 换终端、换 macOS 用户、换机器都要重新授权。
- 只想先确认输入链路、不想碰摄像头：`python -m q05kvm.web --no-camera`（或 `python -m q05kvm.doctor --no-camera`）。

<a id="risk"></a>
## 风险与不可逆

- **不可逆**：刷完开源固件就回不到向日葵原厂固件，这台设备不能再用向日葵官方软件，也不能退货。
- **但不会变砖**：CH58x 的 ISP 引导固化在 ROM 里，任何时候按住 BOOT 都能重刷，包括刷错了的情况。
- **不要用本机 GCC 重新编译固件**：源码里的中断属性是 MounRiver 私有扩展，新版 GCC 会忽略并产出不枚举的固件。原因与工具链见 [开发·重编译](development.md#firmware-build)。

## 相关

- [浏览器控制台](guide/web-console.md#controls)
- [产品概览](product/overview.md#capability)
- [故障排查](operations/troubleshooting.md#no-signal)
