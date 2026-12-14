# ⚠️ 不要刷这个

这里的 `KVM-Card-Mini-WebUSB.hex` 是用 **xPack GCC 15.2** 交叉编译的，
**刷进去之后设备不会枚举**（实测 413d:2107 完全消失，总线上只剩 MS2131 采集芯片）。

## 原因

固件里的中断函数写作：

```c
__attribute__((interrupt("WCH-Interrupt-fast")))
```

`"WCH-Interrupt-fast"` 是 **MounRiver GCC 8.2（WCH 定制）** 的私有扩展。
GCC 13+ 只认 `"machine"` / `"supervisor"` / `"user"`，遇到这个值会：

> warning: argument to 'interrupt' attribute is not '"user"', '"supervisor"', or '"machine"'

**这是警告不是错误**，所以编译"成功"了。但属性被忽略 → 所有中断服务函数被当作普通函数编译
→ 缺少 `mret` 和现场保护 → 芯片一上电就被第一个中断打死。

反汇编可以确认：整份固件里 `mret` 只出现 1 次，且那一处在启动代码里，中断函数里一个都没有。

## 正确的做法

用 `../KVM-Card-Mini-HIDpatch.hex`：

- 二进制来自 ElluIFX 官方 release 1.5（用 MounRiver 编译，中断完整，`mret` × 3）
- 只改了 **1 个字节**：配置描述符里的 `bInterfaceClass`，`0x03`(HID) → `0xFF`(厂商自定义)
- 目的：让 macOS 不接管这个接口，pyusb 才能 `claim_interface`

## 教训

交叉编译别人的固件时，**不能只看"编译成功 + 大小合理 + 描述符完整"就交付**。
必须反汇编验证关键运行时契约（中断函数有没有 `mret`）。
