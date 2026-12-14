#!/usr/bin/env python3
"""USB 写超时的三态处理与"按报文内容判定可重放"（#6 / Q05-06）。

全离线：用假 USB 设备模拟 write 超时 / USBError / 重连失败。

    python tests/test_usb_timeout.py
"""

from __future__ import annotations

import os
import sys

import usb.core

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import device  # noqa: E402
from q05kvm import protocol as P  # noqa: E402

results: list[bool] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


class FakeDev:
    """按脚本依次返回 ok / timeout / error；记录每次写入。"""

    def __init__(self, script: list[str] | None = None) -> None:
        self.script = list(script or [])
        self.writes: list[bytes] = []
        self.reads = 0

    def write(self, ep, data, timeout=1000):
        self.writes.append(bytes(data))
        action = self.script.pop(0) if self.script else "ok"
        if action == "timeout":
            raise usb.core.USBTimeoutError("fake write timeout")
        if action == "error":
            raise usb.core.USBError("fake write error")
        return len(data)

    def read(self, ep, size, timeout=None):
        self.reads += 1
        raise usb.core.USBTimeoutError("fake read timeout")


class ScriptedKVM(device.KVM):
    """_reopen 由测试控制，方便断言它有没有被调用。"""

    def __init__(self, dev: FakeDev | None, reopen_ok: bool = False) -> None:
        super().__init__(screen_size=(1920, 1080))
        self.dev = dev
        self.reopen_ok = reopen_ok
        self.reopen_calls = 0

    def _reopen(self, tries: int = 5, delay: float = 0.3) -> bool:
        self.reopen_calls += 1
        if self.reopen_ok:
            self.dev = FakeDev()
        return self.reopen_ok


class ReopenKVM(device.KVM):
    """走真实的 _reopen/_restore_target，只替换 open。"""

    def __init__(self, restore_ok: bool) -> None:
        super().__init__(screen_size=(1920, 1080))
        self.restore_ok = restore_ok
        self.opens = 0

    def open(self):
        self.opens += 1
        self.dev = FakeDev([] if self.restore_ok else ["error"])
        return self


def catch(fn) -> BaseException | None:
    try:
        fn()
    except BaseException as exc:  # noqa: BLE001 - 测试要检查异常类型
        return exc
    return None


def main() -> int:
    print("USB 写超时三态")

    # T1 带按键的鼠标包超时：不可重放，write 1 次，不重连。
    dev = FakeDev(["timeout"])
    k = ScriptedKVM(dev)
    exc = catch(lambda: k._send_at(P.MBTN_LEFT, 100, 100))
    check("T1 带按键鼠标超时→不确定、不重放",
          isinstance(exc, device.KVMWriteUncertain)
          and len(dev.writes) == 1 and k.reopen_calls == 0
          and isinstance(getattr(exc, "cause", None), usb.core.USBTimeoutError),
          f"{type(exc).__name__} writes={len(dev.writes)} reopen={k.reopen_calls}")

    # T2 纯移动包超时一次后成功：可重放，write 2 次，位置前进。
    dev = FakeDev(["timeout", "ok"])
    k = ScriptedKVM(dev)
    exc = catch(lambda: k._send_at(0, 512, 256))
    check("T2 纯移动超时后补发成功",
          exc is None and len(dev.writes) == 2 and k._pos == (512, 256),
          f"{type(exc).__name__ if exc else 'ok'} writes={len(dev.writes)} pos={k._pos}")

    # T3 键盘包超时：不可重放。
    dev = FakeDev(["timeout"])
    k = ScriptedKVM(dev)
    exc = catch(lambda: k._send(P.keyboard_packet(0, [0x04])))
    check("T3 键盘超时→不确定、不重放",
          isinstance(exc, device.KVMWriteUncertain) and len(dev.writes) == 1,
          f"{type(exc).__name__} writes={len(dev.writes)}")

    # T4 滚轮包（wheel≠0）超时：不可重放。
    dev = FakeDev(["timeout"])
    k = ScriptedKVM(dev)
    exc = catch(lambda: k._send_at(0, 100, 100, wheel=1))
    check("T4 滚轮超时→不确定、不重放",
          isinstance(exc, device.KVMWriteUncertain) and len(dev.writes) == 1,
          f"{type(exc).__name__} writes={len(dev.writes)}")

    # T5 内容判定表。
    table = [
        (P.abs_mouse_packet(0, 1, 2), True, "纯移动"),
        (P.abs_mouse_packet(P.MBTN_LEFT, 1, 2), False, "带按键"),
        (P.abs_mouse_packet(0, 1, 2, wheel=1), False, "带滚轮"),
        (P.keyboard_packet(0, [0x04]), False, "键盘"),
        (P.read_leds_packet(), True, "READ_LEDS"),
        (P.reset_packet(), False, "RESET"),
        (P.rgb_packet(1, 2, 3), True, "SET_RGB"),
        (P.switch_packet(2), True, "USB_SWITCH"),
        (P.rel_mouse_packet(0, 1, 1), False, "相对鼠标"),
        (b"\x7f" + b"\x00" * 9, False, "未知命令"),
        (b"\x02", False, "长度不符"),
    ]
    bad = [(name, device._replayable(pkt))
           for pkt, want, name in table if device._replayable(pkt) is not want]
    check("T5 可重放分类表", not bad, str(bad))

    # T6 显式覆盖 replayable=True：键盘超时后也补发一次。
    dev = FakeDev(["timeout", "ok"])
    k = ScriptedKVM(dev)
    exc = catch(lambda: k._send(P.keyboard_packet(0, [0x04]), replayable=True))
    check("T6 显式可重放覆盖生效",
          exc is None and len(dev.writes) == 2,
          f"{type(exc).__name__ if exc else 'ok'} writes={len(dev.writes)}")

    # T7 一般 USBError + 重连失败：KVMWriteUncertain，不是裸 KVMError。
    dev = FakeDev(["error"])
    k = ScriptedKVM(dev, reopen_ok=False)
    exc = catch(lambda: k._send(P.keyboard_packet(0, [0x04])))
    check("T7 USBError + 重连失败→不确定",
          type(exc) is device.KVMWriteUncertain
          and len(dev.writes) == 1 and k.reopen_calls == 1,
          f"{type(exc).__name__} writes={len(dev.writes)} reopen={k.reopen_calls}")

    # T8 设备未打开且重连失败：确定未送达，仍是 KVMError。
    k = ScriptedKVM(None, reopen_ok=False)
    exc = catch(lambda: k._send(P.read_leds_packet()))
    check("T8 设备未打开→KVMError（确定未送达）",
          type(exc) is device.KVMError and k.reopen_calls == 1,
          f"{type(exc).__name__} reopen={k.reopen_calls}")

    # T9 restore 失败时 _reopen 必须返回 False，而不是"open 成功就算成功"。
    bad_k = ReopenKVM(restore_ok=False)
    ok_k = ReopenKVM(restore_ok=True)
    bad = bad_k._reopen(tries=2, delay=0)
    good = ok_k._reopen(tries=1, delay=0)
    check("T9 restore 失败→_reopen 返回 False",
          bad is False and bad_k.opens == 2 and good is True and ok_k.opens == 1,
          f"bad={bad} opens={bad_k.opens} good={good} opens={ok_k.opens}")

    # T10 status() 的 READ_LEDS 超时一次：重放一次后读超时，返回 None。
    dev = FakeDev(["timeout", "ok"])
    k = ScriptedKVM(dev)
    st = k.status()
    check("T10 READ_LEDS 超时后重放、读无响应返回 None",
          st is None and len(dev.writes) == 2 and k.reopen_calls == 0,
          f"status={st} writes={len(dev.writes)} reopen={k.reopen_calls}")

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败（共 {len(results)} 项）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
