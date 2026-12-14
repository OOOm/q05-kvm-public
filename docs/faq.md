# 常见问题

> 上级：[文档地图](README.md) · 相关：[产品概览](product/overview.md#what) · [故障排查](operations/troubleshooting.md)

20 个高频问题的短答。展开细节都在链接里，这里不重复。

先按症状找：

| 我想…… | 先看 |
|---|---|
| 从头开始装一遍 | [上手](getting-started.md#prepare) |
| 知道某个按钮干什么 | [控制台](guide/web-console.md#controls) |
| 画面/帧率/点击/按键出问题 | [故障排查](operations/troubleshooting.md) |
| 写自动化或接自己的 agent | [Python 直控](guide/agent.md#why) |
| 判断安不安全 | [安全边界](operations/security.md#boundary) |

**1. 需要一台 Windows 吗？**
需要被控端是 Windows（或任何带 HDMI 输出的机器），但不需要在它上面装任何软件。Mac 侧负责一切。

**2. 被控端要装驱动或客户端吗？**
不用。插上就是一个 USB 键盘、一个 USB 鼠标、一个 UVC 摄像头，系统自带驱动。

**3. 能进 BIOS、装系统、看蓝屏吗？**
能，这正是它和远程桌面的区别：走 HDMI 与 HID，不依赖被控端系统。见 [产品概览](product/overview.md#what)。

**4. 能打中文吗？**
不能直接打。HID 键盘上报的是物理键位，没有输入法；只支持 US 布局 ASCII。中文需要外部剪贴板方案（🔧 计划/外部，见 [通道](guide/channels.md#mail)）。

**5. 有声音吗？**
没有。音频要从 HDMI 另取，本项目只处理画面和键鼠。见 [产品概览·不做什么](product/overview.md#non-goals)。

**6. 能远程开机 / 重启吗？**
不能。Q0.5 没有 ATX 电源控制，死机只能到机器旁按电源键。

**7. 必须用 USB3 线吗？**
想要未压缩高帧率就必须。USB2 线只能跑压缩画面，帧率也低一档；`./kvm check` 会告诉你当前链路是 USB3 还是 USB2。见 [架构·视频链路](architecture.md#video)。

**8. 一定要刷机吗？**
要。原厂固件只认向日葵官方软件。刷机在 Mac 上完成，见 [上手·刷机](getting-started.md#flash)。

**9. 刷坏了会变砖吗？**
不会。CH58x 的 ISP 引导固化在 ROM 里，任何时候按住 BOOT 都能重刷。但刷完**回不到原厂固件**，设备不能再用向日葵软件、不能退货。见 [上手·风险](getting-started.md#risk)。

**10. 截图在哪？怎么用？验证过吗？**
顶部工具栏的「截图」按钮，点一下把采集框当前帧放进 macOS 剪贴板，直接粘贴即可。**✅ 已验证**（human-owner 手动点击/粘贴，2026-12-03，issue #29）。见 [控制台·截图](guide/web-console.md#screenshot)。

**11. 截图是什么分辨率、什么格式？**
采集源分辨率（真机 1920×1080）的无损 PNG，不受页面缩放、1:1、放大档位影响；来源是服务端当前帧，不是浏览器画布。剪贴板不可用时回退下载 `q05-shot-*.png`。

**12. 支持框选 / 区域截图吗？**
不支持，属明确非目标。只做「整帧复制」，因为框选交互会和「点画面即转发鼠标」冲突。

**13. 能让 Mac 和 Windows 共享剪贴板吗？**
本仓库不做。跨机剪贴板需要被控端常驻程序，违背「目标机不装软件」的前提；外部方案见 [通道·邮件](guide/channels.md#mail)。

**14. 能从外网 / 局域网访问吗？**
不能，也不要做。服务只监听回环地址，`--host` 非回环直接拒绝；远程访问是非目标。见 [安全边界](operations/security.md#boundary)。

**15. 同时开多个标签页会怎样？**
只有一条 `/ws` 输入连接，第二个标签页会拿到 429，输入退回 `POST /input`（能用但按下/松开不保证顺序）。**同时只开一个控制台标签页**。

**16. 第一次打开没画面 / 一直弹权限怎么办？**
摄像头权限给的是**启动服务的终端 App**（Terminal/iTerm/VS Code），授权后要重启终端。只想先验证输入、不想碰摄像头，可跑 `python -m q05kvm.doctor --no-camera`（`./kvm` 不转发这个参数）。见 [上手·权限](getting-started.md#permissions)。

**17. 为什么同时按很多键会丢？**
键盘端点只有 6KRO，一次最多 6 个普通键。见 [架构·输入链路](architecture.md#input)。

**18. 点击位置偏了怎么办？**
先对齐分辨率链：被控端输出 = 采集 = `KVM(screen_size=...)`；用 `q05kvm.cli shot` 量真实尺寸。见 [故障排查·偏移](operations/troubleshooting.md#offset)。

**19. 要买什么？大概多少钱？**
向日葵 Q0.5（¥80–128）+ HDMI 线 + 一根 USB-C **数据**线。清单见 [上手·准备](getting-started.md#prepare)。

**20. 开源吗？上游是谁？**
固件与协议参考上游 `ElluIFX/KVM-Card-Mini-PySide6` 的 `web` 分支；出处集中写在 [q05-kvm/README.md](../q05-kvm/README.md) 第 9 节。

## 相关

- [产品概览](product/overview.md#capability)
- [上手](getting-started.md#run)
- [故障排查](operations/troubleshooting.md)
