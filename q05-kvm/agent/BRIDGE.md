# 屏幕当串口：Mac agent ↔ Windows agent，零网络

把被控端的聊天窗口当一条慢速文本串口：Mac 侧打字提问、OCR 读回答。适合「Windows 上只有
GUI agent、没有 CLI」的场景。

```bash
# 在 q05-kvm/agent
./.venv/bin/python -m q05kvm.cli shot /tmp/calib.png      # 先量坐标（原生分辨率）
./.venv/bin/python run_bridge.py --input 960,1040 --ping  # 探活：看到 pong 说明链路通
./.venv/bin/python run_bridge.py --input 960,1040 --transcript 0,100,1920,900 "把周报总结成三点"
```

哨兵协议、三个 OCR 坑、可靠性设计与安全提醒见 [通道·聊天窗口哨兵](../../docs/guide/channels.md#chat-sentinel)。
