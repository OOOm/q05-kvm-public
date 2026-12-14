"""
Q0.5 (CH582F) USB KVM 设备驱动。

依赖: pyusb + libusb(由 libusb-package 提供，不需要 brew)

用法:
    with KVM().open() as kvm:
        kvm.click(960, 540)
        kvm.type_text("hello")
"""

from __future__ import annotations

import time
from typing import Iterator

import usb.core
import usb.util

from . import keymap, protocol as P

# libusb-package 自带各平台 libusb 二进制，避免装系统库
try:
    import libusb_package

    _BACKEND = libusb_package.get_libusb1_backend()
except Exception:  # pragma: no cover - 系统里已有 libusb 时走默认后端
    _BACKEND = None


class KVMError(RuntimeError):
    pass


class KVMWriteUncertain(KVMError):
    """写入结果不确定：报文可能已送达，未重放。由调用方决定是否重试。"""

    def __init__(self, msg: str, *, packet: bytes, cause: BaseException) -> None:
        super().__init__(msg)
        self.packet = packet
        self.cause = cause


def _replayable(pkt: bytes) -> bool:
    """按报文内容判断能否安全重放（_send 的默认策略）。

    只有"绝对坐标 + 无按键 + 无滚轮"的鼠标包，和纯查询/幂等开关可以重放；
    键盘是边沿事件、滚轮是相对增量、RESET 会二次打断 MCU，都不能重放。
    """
    if len(pkt) != P.PKT_LEN:
        return False
    cmd = pkt[0]
    if cmd == P.CMD_MOUSE_ABS:            # [2]=buttons [7]=wheel
        return pkt[2] == 0 and pkt[7] == 0
    return cmd in (P.CMD_READ_LEDS, P.CMD_SET_RGB, P.CMD_USB_SWITCH)


class KVM:
    """一个 Q0.5/CH582F 的同步驱动。非线程安全。"""

    def __init__(
        self,
        vid: int = P.VID,
        pid: int = P.PID,
        screen_size: tuple[int, int] = (1920, 1080),
        key_delay: float = 0.012,
        read_timeout_ms: int = 300,
    ) -> None:
        self.vid = vid
        self.pid = pid
        self.screen_w, self.screen_h = screen_size
        self.key_delay = key_delay
        self.read_timeout_ms = read_timeout_ms
        self.dev: usb.core.Device | None = None
        # 最后一次"确认下发成功"的绝对坐标和按键状态，是鼠标状态的唯一权威。
        # 滚轮包必须带上 _pos，否则光标会跳到 (0,0)；拖拽中的滚轮必须带 _buttons，
        # 否则会把按住的键误松开。
        self._pos: tuple[int, int] = (0, 0)
        self._buttons: int = 0

    # ------------------------------------------------------------ 生命周期
    def open(self) -> "KVM":
        dev = usb.core.find(idVendor=self.vid, idProduct=self.pid, backend=_BACKEND)
        if dev is None:
            raise KVMError(
                f"没找到设备 {self.vid:04x}:{self.pid:04x}。\n"
                "  1) 确认 KVM 的『主控』口已插到 Mac\n"
                "  2) 确认刷的是 WebUSB 固件（不是原厂固件）\n"
                "  3) 如果浏览器 WebClient 还开着，先把那个标签页关掉——USB 设备是独占的"
            )
        try:
            dev.set_configuration()
        except usb.core.USBError:
            pass  # 已经配置过
        try:
            usb.util.claim_interface(dev, 0)
        except usb.core.USBError as e:
            raise KVMError(f"接口被占用: {e}") from e
        self.dev = dev
        return self

    def close(self) -> None:
        if self.dev is not None:
            try:
                usb.util.release_interface(self.dev, 0)
                usb.util.dispose_resources(self.dev)
            except Exception:
                pass
            self.dev = None

    def __enter__(self) -> "KVM":
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------------------ 底层收发
    def _reopen(self, tries: int = 5, delay: float = 0.3) -> bool:
        """USB 掉线后重新认领设备。

        设备被系统重新枚举时（拔插、休眠唤醒、供电抖动），旧句柄会变成
        "No such device"，所有后续写入都失败——表现就是"画面正常但点不动"。
        这里丢掉旧句柄、重新 find + claim，并把 USB-A 复用器切回被控端。

        open() 成功但 _restore_target() 失败也算重连失败：否则会出现
        "写入全部成功、被控端一条键鼠都收不到"的半死状态。
        """
        self.close()
        for _ in range(tries):
            try:
                self.open()
            except Exception:
                time.sleep(delay)
                continue
            if self._restore_target():
                return True
            self.close()
            time.sleep(delay)
        return False

    def _restore_target(self) -> bool:
        """把 USB-A 复用器切回被控端，返回是否成功。

        直接写设备，不走 _send——否则重连流程里再触发重连会递归。
        丢掉这一步的后果实测过：写入全部成功，但被控端一条键鼠都收不到，
        因为复用器已经复位成"断开"（direction=0）。
        """
        if self.dev is None:
            return False
        try:
            self.dev.write(P.EP_OUT, P.switch_packet(2), timeout=1000)
            time.sleep(0.25)
            return True
        except Exception:
            return False

    def _send(self, pkt: bytes, *, replayable: bool | None = None) -> None:
        """写一包，并区分"已送达 / 未送达 / 不确定"。

        默认按报文内容判断可否重放（_replayable），调用点可用
        replayable=True/False 覆盖。不确定时默认不重放、抛
        KVMWriteUncertain，由调用方决定是否重试。
        """
        replayable = _replayable(pkt) if replayable is None else replayable
        if self.dev is None and not self._reopen():
            raise KVMError("设备未打开，自动重连失败")      # 确定未送达
        try:
            self.dev.write(P.EP_OUT, pkt, timeout=1000)
            return                                         # 确定已送达
        except usb.core.USBTimeoutError as e:              # 必须写在 USBError 前面
            if replayable:
                try:
                    self.dev.write(P.EP_OUT, pkt, timeout=1000)
                except usb.core.USBError as e2:
                    raise KVMWriteUncertain(
                        f"写 EP_OUT 超时，重放仍失败: {e2}",
                        packet=pkt, cause=e2) from e2
                return
            raise KVMWriteUncertain(
                f"写 EP_OUT 超时，结果不确定（未重放）: {e}",
                packet=pkt, cause=e) from e
        except usb.core.USBError as e:
            first = e
        # 掉线自愈：先重连；只有可重放的报文才补发一次。
        if not self._reopen():
            raise KVMWriteUncertain(
                f"写 EP_OUT 失败且重连失败（未重放）: {first}",
                packet=pkt, cause=first) from first
        if not replayable:
            raise KVMWriteUncertain(
                f"写 EP_OUT 失败，报文可能已送达（未重放）: {first}",
                packet=pkt, cause=first) from first
        try:
            self.dev.write(P.EP_OUT, pkt, timeout=1000)
        except usb.core.USBError as e:
            raise KVMWriteUncertain(
                f"重放仍失败: {e}", packet=pkt, cause=e) from e

    def _recv(self, timeout_ms: int | None = None) -> bytes | None:
        if self.dev is None:
            raise KVMError("设备未打开")
        try:
            data = self.dev.read(
                P.EP_IN, 64, timeout=timeout_ms or self.read_timeout_ms
            )
            return bytes(data)
        except usb.core.USBTimeoutError:
            return None
        except usb.core.USBError as e:
            raise KVMError(f"读 EP_IN 失败: {e}") from e

    def _query(self, pkt: bytes) -> bytes | None:
        """发一条会回包的查询，把超时当"无响应"而不是错误。"""
        self._recv(timeout_ms=50)  # 清掉可能的陈旧响应
        self._send(pkt)
        return self._recv()

    # ------------------------------------------------------------ 状态
    def status(self) -> dict | None:
        """读键盘指示灯与 MCU 状态。设备没回包时返回 None。"""
        resp = self._query(P.read_leds_packet())
        return P.parse_led_response(resp) if resp else None

    def reset_mcu(self) -> None:
        """软复位 MCU（等价于界面上的『重置 MCU』）。"""
        self._send(P.reset_packet())
        time.sleep(1.0)
        try:
            self.dev.reset()
        except Exception:
            pass

    def set_rgb(self, r: int, g: int, b: int) -> None:
        self._send(P.rgb_packet(r, g, b))

    # ------------------------------------------------------ USB-A 口的路由
    # 板子上有一颗 USB 切换芯片，控制那个 USB-A 口接到哪一头：
    #   接到被控端 -> 插在 USB-A 上的 U 盘会出现在 Windows 里（搬文件用）
    #   接到上位机 -> U 盘出现在 Mac 里
    # 注意：这个开关只影响 USB-A 那个口，不影响 Type-C 上跑的键鼠/视频。
    def usb_switch(self, mode: str) -> None:
        """mode: 'target' 接被控端 / 'master' 接上位机 / 'float' 断开断电。"""
        sub = {"float": 0, "master": 1, "target": 2}[mode.lower()]
        self._send(P.switch_packet(sub))
        time.sleep(0.3)

    def usb_status(self) -> dict | None:
        """查询 USB-A 口的路由状态（power / direction / enable）。"""
        resp = self._query(P.switch_packet(3))
        return P.parse_switch_response(resp) if resp else None

    # ------------------------------------------------------------ 键盘
    def _kbd(self, modifiers: int, keys: list[int]) -> None:
        self._send(P.keyboard_packet(modifiers, keys))

    def set_modifiers(self, modifiers: int) -> None:
        """只按下修饰键、不带任何主键。

        真实键盘按 Shift 时会先发一个"只有修饰位"的报告，
        然后再发"修饰位 + 主键"。合并成一个报告 Windows 会忽略。
        """
        self._kbd(modifiers, [])

    def key_down(self, code: int, modifiers: int = 0) -> None:
        self._kbd(modifiers, [code])

    def key_up(self, modifiers: int = 0) -> None:
        """松开按键。

        modifiers 要保留当前仍按下的修饰键——真实键盘在松开普通键时，
        Ctrl/Shift 依然是按下的状态。原来这里无条件发 0，
        导致按住 Ctrl 打一个字之后 Ctrl 就被"松开"了。
        """
        self._kbd(modifiers, [])

    def tap(self, code: int, modifiers: int = 0, hold: float | None = None) -> None:
        """按一下再松开。"""
        self.key_down(code, modifiers)
        time.sleep(hold if hold is not None else self.key_delay)
        self.key_up()
        time.sleep(0.005)

    def combo(self, combo: str, hold: float = 0.012, settle: float = 0.006) -> None:
        """按组合键，如 'ctrl+alt+delete' / 'win+r' / 'enter'。

        必须模拟真实键盘的按键顺序，不能把修饰键和主键塞进同一个报告：

            1. [修饰键]            先单独按下 Ctrl/Alt/Win
            2. [修饰键 + 主键]      再按主键
            3. [修饰键]            先松开主键
            4. []                  最后松开修饰键

        为什么：Windows 对某些组合（尤其是 Ctrl+Alt+Del 这种安全序列）
        要求修饰键**先被注册**，单报告直接给组合会被忽略。
        一开始我就是那样写的，结果所有组合键都不生效。

        等待时长原本是 22/45ms（保守），实测键盘端点轮询只有 1ms，
        压到 6/12ms 依然 100% 成功，单次组合键从 116ms 降到约 46ms。
        """
        mods, code = keymap.parse_combo(combo)

        if code == 0x00:                 # 只按修饰键，如单独的 win
            self._kbd(mods, [])
            time.sleep(hold)
            self._kbd(0, [])
            return

        if mods:
            self._kbd(mods, [])
            time.sleep(settle)
        self._kbd(mods, [code])
        time.sleep(hold)
        if mods:
            self._kbd(mods, [])
            time.sleep(settle)
        self._kbd(0, [])
        time.sleep(0.01)

    def ensure_caps_off(self) -> bool:
        """若被控端 CapsLock 是开的，按一下关掉。

        返回 True 表示做过修正。打字前调用一次可以避免大小写反转。
        """
        st = self.status()
        if st and st["caps_lock"]:
            self.tap(keymap.NAMED["capslock"])
            time.sleep(0.1)
            return True
        return False

    def type_text(self, text: str, interval: float | None = None) -> int:
        """逐字符输入。返回实际发送的字符数。

        只支持 US 布局的可打印 ASCII。遇到不支持的字符会抛 ValueError
        （不会静默丢弃，避免 agent 以为打成功了）。
        """
        delay = self.key_delay if interval is None else interval
        sent = 0
        for ch in text:
            code, need_shift = keymap.char_to_hid(ch)
            self.tap(code, P.MOD_LSHIFT if need_shift else 0, hold=delay)
            sent += 1
        return sent

    def type_text_verified(self, text: str) -> int:
        """打字前先确认 CapsLock 状态，适合 agent 反复输入密码/命令的场景。"""
        self.ensure_caps_off()
        return self.type_text(text)

    # ------------------------------------------------------------ 鼠标
    def _to_abs(self, x: int, y: int) -> tuple[int, int]:
        """像素坐标 -> 0..32767 绝对坐标。"""
        x = max(0, min(self.screen_w - 1, int(x)))
        y = max(0, min(self.screen_h - 1, int(y)))
        ax = round(x * P.ABS_MAX / max(1, self.screen_w - 1))
        ay = round(y * P.ABS_MAX / max(1, self.screen_h - 1))
        return ax, ay

    def _send_at(self, buttons: int, ax: int, ay: int, wheel: int = 0) -> None:
        """在指定绝对坐标发一个鼠标包；只有发送成功才提交状态。

        这是 _pos / _buttons 的唯一写入口。_send() 抛异常（包括
        KVMWriteUncertain）时保持旧值——记录的是"已确认下发"的状态，
        不是"想过要发"的状态。
        """
        self._send(P.abs_mouse_packet(buttons, ax, ay, wheel))
        self._pos = (ax, ay)
        self._buttons = buttons

    def move(self, x: int, y: int, steps: int = 1, buttons: int = 0) -> None:
        """移动鼠标到像素坐标 (x, y)。

        buttons 非 0 时表示"按住某个键在移动"——拖拽就靠这个。
        steps > 1 时会插值分多步移动，个别系统需要这个来触发 hover 事件。
        插值起点是 _pos（最后确认的位置），不是 (0,0)，也保留传入的 buttons。
        """
        ax, ay = self._to_abs(x, y)
        if steps <= 1:
            self._send_at(buttons, ax, ay)
            return
        sx, sy = self._pos
        for i in range(1, steps + 1):
            ix = round(sx + (ax - sx) * i / steps)
            iy = round(sy + (ay - sy) * i / steps)
            self._send_at(buttons, ix, iy)
            time.sleep(0.004)

    def click(
        self, x: int, y: int, button: int = P.MBTN_LEFT, count: int = 1,
        hold: float = 0.03,
    ) -> None:
        """在像素坐标 (x, y) 点击。"""
        ax, ay = self._to_abs(x, y)
        try:
            for i in range(count):
                self._send_at(0, ax, ay)                # 先移动到位
                time.sleep(0.01)
                self._send_at(button, ax, ay)           # 按下
                time.sleep(hold)
                self._send_at(0, ax, ay)                # 松开
                if i + 1 < count:
                    time.sleep(0.08)                    # 双击间隔
        except Exception:
            # down 包不确定时 up 不会发出，best-effort 松开，避免目标端卡键。
            try:
                self._send_at(0, *self._pos)
            except Exception:
                pass
            raise

    def double_click(self, x: int, y: int, button: int = P.MBTN_LEFT) -> None:
        self.click(x, y, button, count=2)

    def right_click(self, x: int, y: int) -> None:
        self.click(x, y, P.MBTN_RIGHT)

    def button_down(self, x: int, y: int, button: int = P.MBTN_LEFT) -> None:
        """在一个位置按下不放（拖拽的起点）。"""
        ax, ay = self._to_abs(x, y)
        self._send_at(button, ax, ay)

    def button_up(self, x: int, y: int) -> None:
        """在指定位置松开所有按键（拖拽的终点）。"""
        ax, ay = self._to_abs(x, y)
        self._send_at(0, ax, ay)

    def drag(self, x1: int, y1: int, x2: int, y2: int, steps: int = 12) -> None:
        """按住左键从 (x1,y1) 拖到 (x2,y2)。"""
        ax1, ay1 = self._to_abs(x1, y1)
        ax2, ay2 = self._to_abs(x2, y2)
        try:
            self._send_at(0, ax1, ay1)
            time.sleep(0.03)
            self._send_at(P.MBTN_LEFT, ax1, ay1)
            time.sleep(0.05)
            for i in range(1, steps + 1):
                ix = round(ax1 + (ax2 - ax1) * i / steps)
                iy = round(ay1 + (ay2 - ay1) * i / steps)
                self._send_at(P.MBTN_LEFT, ix, iy)
                time.sleep(0.012)
            time.sleep(0.03)
            self._send_at(0, ax2, ay2)
        except Exception:
            # 拖拽中途失败时目标端可能还按着左键，best-effort 松开再抛。
            try:
                self._send_at(0, *self._pos)
            except Exception:
                pass
            raise

    def hscroll(self, amount: int) -> None:
        """横向滚动。

        固件的 HID 描述符里只有 Wheel(0x38)，没有 AC Pan(0x0238)，所以拿不到
        原生水平滚轮。这里用 Windows 通用的「Shift + 滚轮」代替：浏览器、
        Office、资源管理器都认这个组合。

        amount 正数向右、负数向左。
        """
        if not amount:
            return
        try:
            self._kbd(0x02, [])      # 先单独按下 Shift（真实键盘的注册顺序）
            time.sleep(0.006)
            # Shift+滚轮里，滚轮正数=向上=向左，所以要取反
            self.scroll(-int(amount))
            time.sleep(0.004)
        finally:
            # 无论滚动是否抛异常，都必须松开 Shift，否则目标端会一直按着。
            self._kbd(0, [])         # 松开 Shift

    def scroll(self, amount: int) -> None:
        """滚轮。正数向上滚，负数向下滚。

        两个关键点：

        1. **一个包带多格**。HID 滚轮是相对值（8 位有符号），一次报 6 格
           和报 6 次 1 格，Windows 的结果一样，但后者要排队：
           鼠标端点每 10ms 才被轮询一次，发得比这快就会互相覆盖。
           6 格分开发要 60ms，合成一包只要 ~10ms。

        2. **必须带当前坐标**。绝对鼠标协议每个包都要位置，填 (0,0) 会把
           光标甩到左上角。
        """
        if not amount:
            return
        # 单次上限 9 格：再多就得分块等很久，而且前端本来也只发这么点
        total = max(-9, min(9, int(amount)))
        ax, ay = self._pos

        # 分块发送：一块最多 PHI 格，块间隔刚好等于被控端的轮询周期。
        # 一块发完就睡，保证每个包都被取走；块内合并，避免一帧跳太多格。
        CHUNK = 3          # 每块最多 3 格
        GAP = 0.011        # 略大于 10ms 的轮询间隔
        left = total
        while left:
            step = max(-CHUNK, min(CHUNK, left))
            self._send_at(self._buttons, ax, ay, step & 0xFF)
            left -= step
            if left:
                time.sleep(GAP)


def list_wch_devices() -> Iterator[str]:
    """列出总线上所有 WCH 设备（排障用）。"""
    for d in usb.core.find(find_all=True, backend=_BACKEND):
        if d.idVendor in (0x413D, 0x1A86, 0x4348):
            yield f"{d.idVendor:04x}:{d.idProduct:04x}  {d.manufacturer} / {d.product}"
