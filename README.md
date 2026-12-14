# Q05 · 向日葵 Q0.5 近场 KVM

把一块 ¥128 的向日葵 Q0.5 刷上开源固件，让 Mac 能像坐在它面前一样操作一台
不能装任何软件的 Windows 电脑。

---

## 目录

```
Q05/
├── README.md              ← 你在这里（仓库门面）
├── docs/                  ← 主文档集（从 docs/README.md 开始）
└── q05-kvm/               ← 全部代码与固件
    ├── kvm                主入口脚本（./kvm / native / fast / safe / max / stop / status / log / check / probe）
    ├── start.sh           旧入口，转发到 kvm
    ├── README.md          入口 + 深度链接
    ├── RECAP.html         带示意图的回顾页面（浏览器直接打开）
    ├── firmware/          固件与补丁说明
    ├── tools/wchisp       刷机工具（wchisp 0.3.0，macOS arm64）
    ├── agent/             Python 驱动 + Web 控制台 + 测试
    ├── provision/         首次配置
    └── logs/              运行日志
```

> 本公开仓库只包含代码与文档。板子实拍照片与完整的 AI 对话记录属于个人
> 调试资料，未包含在这里。

## 快速开始

需要 Python ≥3.12；换到新目录要重建 venv（`.venv` 里写死了绝对路径）。
安装只认 `requirements.lock.txt`，完整步骤见 [上手](docs/getting-started.md#python)。

```bash
# 在仓库根目录
cd q05-kvm/agent
python3 -m venv .venv
./.venv/bin/pip install -r requirements.lock.txt
cd ..

./kvm            # 自动检测 USB 速度选模式并启动
./kvm status     # 看画面/帧率/信号
./kvm check      # 设备体检
```

**注意**：服务必须从**有摄像头权限的终端**启动（macOS 的 TCC 权限跟 App 走）。

## 文档

主文档集在 [`docs/README.md`](docs/README.md)。按你的角色选一条路：

| 你是 | 从这里开始 |
|---|---|
| 新用户 | [产品概览](docs/product/overview.md#what) → [上手](docs/getting-started.md#prepare) → [控制台](docs/guide/web-console.md#controls) → [FAQ](docs/faq.md) |
| 日常使用者 | [控制台](docs/guide/web-console.md#controls) → [故障排查](docs/operations/troubleshooting.md) → [FAQ](docs/faq.md) |
| Agent 开发者 | [架构](docs/architecture.md#topology) → [Python 直控](docs/guide/agent.md#why) → [HTTP/WS 接口](docs/reference/http-api.md#routes) |
| 维护者 | [开发](docs/development.md#layout) → [架构](docs/architecture.md#topology) → [命令行](docs/reference/cli.md#kvm) |
| 安全/运维 | [安全边界](docs/operations/security.md#boundary) → [故障排查](docs/operations/troubleshooting.md#auth) → [架构·认证](docs/architecture.md#auth) |

## 这套东西能干什么

| 能力 | 状态 |
|---|---|
| 1080p60 未压缩画面（USB3） | ✅ 已验证（真机，2026-11，详见 [产品概览](docs/product/overview.md#capability)） |
| 键鼠/组合键/中文全角/拖拽/滚轮 | ✅ 已验证（真机，2026-11，详见 [产品概览](docs/product/overview.md#capability)） |
| 一键截图到剪贴板（源分辨率无损 PNG） | ✅ 已验证（human-owner 手动点击/粘贴，2026-12-03，issue #29） |

完整能力表与明确不做什么见 [产品概览](docs/product/overview.md#capability)。

## 硬件速查

- 采集芯片是 USB3 的，**必须用 USB3 线**，否则未压缩模式只有 10fps
- 刷机后 Windows 会丢外接显示，要在被控端按 `Win + P` 切回来
- 拓扑与数据流见 [架构](docs/architecture.md#topology)

## 开发与自检

测试入口、CI 门禁、产物校验与贡献流程见 [开发与测试](docs/development.md#test-ci)。
