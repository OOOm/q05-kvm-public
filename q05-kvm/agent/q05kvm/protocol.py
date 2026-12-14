"""
CH582F KVM 10-byte vendor protocol.

对应 WebUSB 固件分支 (ElluIFX/KVM-Card-Mini-PySide6, branch `web`)。

线协议:
    上位机 --EP1 OUT (0x01)--> MCU    10 字节命令包
    MCU    --EP1 IN  (0x81)--> 上位机  10 字节响应包

包结构:
    buf[0]     命令码
    buf[1..9]  负载(最多 9 字节)

固件侧解析见 Firmware/HID_CompliantDev/src/Main.c : DevEP1_OUT_Deal()
"""

from __future__ import annotations

# ---------------------------------------------------------------- 设备标识
VID = 0x413D
PID = 0x2107
EP_OUT = 0x01
EP_IN = 0x81
PKT_LEN = 10
ABS_MAX = 0x7FFF  # 绝对坐标上限 (HID 逻辑最大值 32767)

# ---------------------------------------------------------------- 命令码
CMD_KEYBOARD = 0x01   # 8 字节 HID 键盘报告放在 buf[2..9]
CMD_MOUSE_ABS = 0x02  # 6 字节绝对鼠标报告放在 buf[2..7]
CMD_READ_LEDS = 0x03  # 读键盘指示灯 + MCU 状态
CMD_RESET = 0x04      # 软复位 MCU
CMD_SET_RGB = 0x05    # WS2812B 灯色
CMD_MOUSE_REL = 0x07  # 4 字节相对鼠标报告
CMD_USB_SWITCH = 0x6F # USB 切换 (sub-cmd 在 buf[2])

# ---------------------------------------------------------------- 修饰键位
MOD_LCTRL = 0x01
MOD_LSHIFT = 0x02
MOD_LALT = 0x04
MOD_LGUI = 0x08  # Windows / Command
MOD_RCTRL = 0x10
MOD_RSHIFT = 0x20
MOD_RALT = 0x40
MOD_RGUI = 0x80

# ---------------------------------------------------------------- 鼠标按键
MBTN_LEFT = 0x01
MBTN_RIGHT = 0x02
MBTN_MIDDLE = 0x04
MBTN_BACK = 0x08
MBTN_FORWARD = 0x10


def _pkt(cmd: int, *payload: int) -> bytes:
    """构造 10 字节命令包。"""
    buf = bytearray(PKT_LEN)
    buf[0] = cmd & 0xFF
    for i, b in enumerate(payload[: PKT_LEN - 1]):
        buf[i + 1] = b & 0xFF
    return bytes(buf)


def keyboard_packet(modifiers: int, keys: list[int]) -> bytes:
    """8 字节 HID 键盘报告置于 buf[2..9]。

    [0]=修饰键  [1]=保留  [2..7]=最多 6 个键码 (6KRO)
    """
    keys = list(keys)[:6]
    keys += [0] * (6 - len(keys))
    return _pkt(CMD_KEYBOARD, 0x00, modifiers, 0x00, *keys)


def abs_mouse_packet(buttons: int, x: int, y: int, wheel: int = 0) -> bytes:
    """6 字节绝对鼠标报告。

    [0]=按键  [1..2]=X (LE16)  [3..4]=Y (LE16)  [5]=滚轮 (i8)
    x / y 取值范围 0 .. 32767，由被控端 OS 映射到屏幕分辨率。
    """
    x = max(0, min(ABS_MAX, int(x)))
    y = max(0, min(ABS_MAX, int(y)))
    return _pkt(
        CMD_MOUSE_ABS,
        0x00,
        buttons,
        x & 0xFF,
        (x >> 8) & 0xFF,
        y & 0xFF,
        (y >> 8) & 0xFF,
        wheel & 0xFF,
    )


def rel_mouse_packet(buttons: int, dx: int, dy: int, wheel: int = 0) -> bytes:
    """4 字节相对鼠标报告，dx/dy 为有符号字节 (-127..127)。"""
    clamp = lambda v: max(-127, min(127, int(v))) & 0xFF
    return _pkt(CMD_MOUSE_REL, 0x00, buttons, clamp(dx), clamp(dy), clamp(wheel))


def read_leds_packet() -> bytes:
    return _pkt(CMD_READ_LEDS, 0x00)


def reset_packet() -> bytes:
    return _pkt(CMD_RESET, 0x00)


def rgb_packet(r: int, g: int, b: int) -> bytes:
    return _pkt(CMD_SET_RGB, 0x00, r, g, b)


def switch_packet(sub: int) -> bytes:
    """sub: 0=悬空/断电 1=切上位机 2=切被控端 3=状态查询"""
    return _pkt(CMD_USB_SWITCH, 0x00, sub)


def parse_led_response(data: bytes) -> dict | None:
    """解析 0x03 响应。

    byte2 = 键盘指示灯 (bit0=Num bit1=Caps bit2=Scroll)
    byte3 = MCU 状态标志
    byte4 = LED 自动模式 (1=auto 0=manual)
    """
    if len(data) < 5 or data[0] != CMD_READ_LEDS:
        return None
    bits = data[2]
    flags = data[3]
    return {
        "num_lock": bool(bits & 0x01),
        "caps_lock": bool(bits & 0x02),
        "scroll_lock": bool(bits & 0x04),
        "flags": flags,
        "mcu_ready": bool(flags & 0x01),
        "usb1_ok": bool(flags & 0x02),
        "usb2_ok": bool(flags & 0x04),
        "kbd_active": bool(flags & 0x08),
        "mouse_active": bool(flags & 0x10),
        "led_auto": bool(data[4]),
    }


def parse_switch_response(data: bytes) -> dict | None:
    """解析 0x6F/0x03 状态查询响应。"""
    if len(data) < 6 or data[0] != CMD_USB_SWITCH or data[2] != 3:
        return None
    return {"power": data[3], "direction": data[4], "enable": data[5]}
