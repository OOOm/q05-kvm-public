# 鼠标轮询 10ms → 1ms 补丁

只改两个描述符字节，其余与原固件完全一致；鼠标/滚轮的轮询周期从 10ms 提到 1ms：

| 固件地址 | 含义 | 原值 | 新值 |
|---|---|---|---|
| `0x267A` | 端点 0x82（绝对鼠标）bInterval | `0x0A`（10ms） | `0x01`（1ms） |
| `0x2693` | 端点 0x83（相对鼠标）bInterval | `0x0A`（10ms） | `0x01`（1ms） |

产物 `KVM-Card-Mini-bInterval1ms.hex`，哈希见 `firmware/SHA256.txt`。**已验证可用（2026-11-06）**。
刷机流程见 [上手·刷机](../../docs/getting-started.md#flash)，补丁细节与重编译见
[开发·固件补丁](../../docs/development.md#firmware-patch)。
