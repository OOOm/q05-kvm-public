#!/usr/bin/env python3
"""
不需要硬件的自检：协议封包 + 键位映射 + 工具 schema。

    python tests/test_offline.py

刷机前先跑这个，确认代码本身没问题，把"是代码错还是硬件错"分开。
"""

from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import protocol as P  # noqa: E402
from q05kvm import keymap  # noqa: E402
from q05kvm.tools import tool_specs  # noqa: E402

failures: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name} {detail}")
        failures.append(name)


def main() -> int:
    print("协议封包")
    pkt = P.keyboard_packet(0x02, [0x04])
    check("长度 10", len(pkt) == 10, str(len(pkt)))
    check("命令 0x01", pkt[0] == 0x01)
    check("修饰键在 [2]", pkt[2] == 0x02, hex(pkt[2]))
    check("键码在 [4]", pkt[4] == 0x04, hex(pkt[4]))
    check("6KRO 补零", pkt[9] == 0x00)

    pkt = P.abs_mouse_packet(P.MBTN_LEFT, 0x1234, 0x5678, -1)
    check("鼠标命令 0x02", pkt[0] == 0x02)
    check("按键在 [2]", pkt[2] == 0x01)
    check("X 低字节", pkt[3] == 0x34, hex(pkt[3]))
    check("X 高字节", pkt[4] == 0x12, hex(pkt[4]))
    check("Y 低字节", pkt[5] == 0x78, hex(pkt[5]))
    check("Y 高字节", pkt[6] == 0x56, hex(pkt[6]))
    check("滚轮 -1", pkt[7] == 0xFF, hex(pkt[7]))

    check("绝对坐标上限截断", P.abs_mouse_packet(0, 999999, 0)[4] == 0x7F)
    check("绝对坐标负值截断", P.abs_mouse_packet(0, -5, 0)[3] == 0x00)

    rel = P.rel_mouse_packet(0, -300, 300)
    check("相对鼠标命令 0x07", rel[0] == 0x07)
    check("相对 dx 截断到 -127", rel[3] == 0x81, hex(rel[3]))
    check("相对 dy 截断到 127", rel[4] == 0x7F, hex(rel[4]))

    resp = bytes([0x03, 0, 0x02, 0x1F, 0x01] + [0] * 5)
    led = P.parse_led_response(resp)
    check("解析 caps_lock", led and led["caps_lock"] is True)
    check("解析 mcu_ready", led and led["mcu_ready"] is True)
    check("解析 usb2_ok", led and led["usb2_ok"] is True)

    sw = P.switch_packet(2)
    check("切换命令 0x6F", sw[0] == 0x6F)
    check("切换子命令在 [2]", sw[2] == 2)
    resp = bytes([0x6F, 0, 3, 1, 0, 0] + [0] * 4)
    parsed = P.parse_switch_response(resp)
    check("解析 USB 路由状态", parsed is not None and parsed["power"] == 1)
    check("非查询响应不误判", P.parse_switch_response(bytes([0x6F, 0, 2] + [0] * 7)) is None)

    print("\n绝对坐标换算（1920x1080）")
    from q05kvm.device import KVM

    k = KVM.__new__(KVM)
    k.screen_w, k.screen_h = 1920, 1080
    check("左上角", k._to_abs(0, 0) == (0, 0), str(k._to_abs(0, 0)))
    check("右下角", k._to_abs(1919, 1079) == (0x7FFF, 0x7FFF), str(k._to_abs(1919, 1079)))
    cx, cy = k._to_abs(960, 540)
    check("中心≈半量程", abs(cx - 16384) < 30 and abs(cy - 16384) < 30, f"{cx},{cy}")

    print("\n键位映射")
    check("a", keymap.char_to_hid("a") == (0x04, False))
    check("A 需要 shift", keymap.char_to_hid("A") == (0x04, True))
    check("1", keymap.char_to_hid("1") == (0x1E, False))
    check("! 需要 shift", keymap.char_to_hid("!") == (0x1E, True))
    check("0", keymap.char_to_hid("0") == (0x27, False))
    check("回车", keymap.char_to_hid("\n") == (0x28, False))
    check("空格", keymap.char_to_hid(" ") == (0x2C, False))
    check("@ 需要 shift", keymap.char_to_hid("@") == (0x1F, True))

    mods, code = keymap.parse_combo("ctrl+alt+delete")
    check("组合键修饰位", mods == 0x05, hex(mods))
    check("组合键主键", code == 0x4C, hex(code))

    mods, code = keymap.parse_combo("win+r")
    check("win+r 修饰位", mods == 0x08)
    check("win+r 主键", code == 0x15)

    mods, code = keymap.parse_combo("ctrl+shift+esc")
    check("三键组合", mods == 0x03 and code == 0x29)

    try:
        keymap.char_to_hid("中")
        check("中文报错", False)
    except ValueError:
        check("中文报错", True)

    print("\n工具 schema")
    specs = tool_specs()
    check("工具数量 == 16", len(specs) == 16, str(len(specs)))
    for s in specs:
        fn = s["function"]
        check(f"schema {fn['name']}", s["type"] == "function" and "parameters" in fn)
    json.dumps(specs)  # 必须可序列化
    check("可 JSON 序列化", True)
    names = {s["function"]["name"] for s in specs}
    for required in ["screenshot", "click", "type_text", "key", "drag", "scroll"]:
        check(f"含 {required}", required in names)

    print()
    if failures:
        print(f"❌ {len(failures)} 项失败")
        return 1
    print("✅ 全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
