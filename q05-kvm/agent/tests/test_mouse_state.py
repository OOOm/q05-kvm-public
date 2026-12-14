#!/usr/bin/env python3
"""鼠标状态模型：_pos / _buttons 的唯一权威与提交时机（#7 / Q05-07）。

全离线：用假 _send 记录报文，不碰 USB。

    python tests/test_mouse_state.py
"""

from __future__ import annotations

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import device  # noqa: E402
from q05kvm import protocol as P  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
results: list[bool] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


class Recorder(device.KVM):
    """只替换 _send：记录成功发出的包，可按谓词注入异常。"""

    def __init__(self, fail=None) -> None:
        super().__init__(screen_size=(1920, 1080))
        self.sent: list[bytes] = []
        self.fail = fail

    def _send(self, pkt: bytes, *, replayable: bool | None = None) -> None:
        if self.fail is not None and self.fail(pkt):
            raise device.KVMWriteUncertain(
                "injected", packet=pkt, cause=RuntimeError("injected"))
        self.sent.append(bytes(pkt))


class ReopenRecorder(Recorder):
    """让 _reopen 走真实流程，只替换 open/close/restore。"""

    def open(self):
        self.dev = object()
        return self

    def close(self) -> None:
        self.dev = None

    def _restore_target(self) -> bool:
        return True


def mouse(pkt: bytes) -> tuple[int, int, int, int]:
    """返回 (buttons, ax, ay, wheel)。"""
    return (pkt[2], pkt[3] | (pkt[4] << 8), pkt[5] | (pkt[6] << 8), pkt[7])


def catch(fn) -> BaseException | None:
    try:
        fn()
    except BaseException as exc:  # noqa: BLE001 - 测试要检查异常类型
        return exc
    return None


def main() -> int:
    print("鼠标状态模型")

    # M1 多步移动必须保持 buttons，末步到目标，_pos 同步。
    k = Recorder()
    k.move(900, 700, steps=5, buttons=P.MBTN_LEFT)
    ms = [mouse(p) for p in k.sent]
    want = k._to_abs(900, 700)
    check("M1 多步移动保持 buttons 且末步到目标",
          len(ms) == 5
          and all(m[0] == P.MBTN_LEFT for m in ms)
          and (ms[-1][1], ms[-1][2]) == want
          and k._pos == want,
          f"n={len(ms)} buttons={[m[0] for m in ms]} last={(ms[-1][1], ms[-1][2])}")

    # M2a 插值从 _pos 起；M2b 发送失败时 _pos 不前进（提交时机）。
    k = Recorder()
    k._pos = (100, 100)
    k.move(900, 700, steps=4)
    first = mouse(k.sent[0])
    target = k._to_abs(900, 700)
    interp_ok = (100 < first[1] < target[0] and 100 < first[2] < target[1])

    k_bad = Recorder(fail=lambda p: p[0] == P.CMD_MOUSE_ABS)
    k_bad._pos = (111, 222)
    exc = catch(lambda: k_bad.move(900, 700, steps=4))
    pos_ok = isinstance(exc, device.KVMWriteUncertain) and k_bad._pos == (111, 222)
    check("M2 插值从 _pos 起 + 失败不提交 _pos",
          interp_ok and pos_ok,
          f"first={first[1:3]} pos_after_fail={k_bad._pos}")

    # M3 drag 全程走 _send_at：0 → LEFT…LEFT → 0，末包到终点，_pos 同步。
    k = Recorder()
    k.drag(100, 100, 900, 700)
    ms = [mouse(p) for p in k.sent]
    buttons = [m[0] for m in ms]
    end = k._to_abs(900, 700)
    check("M3 drag 包序列与终点正确",
          buttons[0] == 0 and buttons[1] == P.MBTN_LEFT
          and all(b == P.MBTN_LEFT for b in buttons[1:-1])
          and buttons[-1] == 0
          and (ms[-1][1], ms[-1][2]) == end
          and k._pos == end and k._buttons == 0,
          f"n={len(ms)} buttons={buttons} last={(ms[-1][1], ms[-1][2])}")

    # M4 drag 后滚轮必须用 drag 终点坐标，证明 _pos 真的更新了。
    k = Recorder()
    k.drag(100, 100, 900, 700)
    end = k._pos
    k.sent.clear()
    k.scroll(3)
    wheel = mouse(k.sent[-1])
    check("M4 drag 后 scroll 使用终点坐标",
          (wheel[1], wheel[2]) == end and wheel[3] != 0,
          f"wheel={wheel} end={end}")

    # M5 button_down 后滚轮仍带 LEFT，不误松键。
    k = Recorder()
    k.button_down(500, 400, P.MBTN_LEFT)
    k.sent.clear()
    k.scroll(3)
    wheel = mouse(k.sent[-1])
    check("M5 button_down 后 scroll 保持按键",
          wheel[0] == P.MBTN_LEFT and k._buttons == P.MBTN_LEFT,
          f"buttons={wheel[0]} state={k._buttons}")

    # M6 旧字段必须已删除。
    k = Recorder()
    check("M6 已删除 _last_x/_last_y",
          not hasattr(k, "_last_x") and not hasattr(k, "_last_y"))

    # M7 hscroll 中途异常也必须松开 Shift，且异常继续上抛。
    k = Recorder(fail=lambda p: p[0] == P.CMD_MOUSE_ABS and p[7] != 0)
    exc = catch(lambda: k.hscroll(3))
    keyboards = [p for p in k.sent if p[0] == P.CMD_KEYBOARD]
    released = bool(keyboards) and keyboards[-1][2] == 0
    pressed = any(p[2] == 0x02 for p in keyboards)
    check("M7 hscroll 异常仍释放 Shift",
          isinstance(exc, device.KVMWriteUncertain) and pressed and released,
          f"{type(exc).__name__} shift_press={pressed} shift_release={released}")

    # M8 _reopen 前后 _pos/_buttons 完全不变，也不自动补发。
    k = ReopenRecorder()
    k._pos = (123, 456)
    k._buttons = P.MBTN_LEFT
    sent_before = len(k.sent)
    ok = k._reopen(tries=1, delay=0)
    check("M8 _reopen 保留 _pos/_buttons 且不补发",
          ok is True and k._pos == (123, 456) and k._buttons == P.MBTN_LEFT
          and len(k.sent) == sent_before,
          f"ok={ok} pos={k._pos} buttons={k._buttons} sent={len(k.sent)}")

    # M9 既有 test_scroll.py 回归。
    proc = subprocess.run(
        [sys.executable, os.path.join(HERE, "test_scroll.py")],
        capture_output=True, text=True, timeout=120,
    )
    check("M9 test_scroll.py 回归", proc.returncode == 0,
          (proc.stdout or proc.stderr).strip().splitlines()[-1] if proc.stdout or proc.stderr else "")

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败（共 {len(results)} 项）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
