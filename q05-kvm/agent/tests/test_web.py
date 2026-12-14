#!/usr/bin/env python3
"""本地 Web 控制台的测试：用假设备起真服务，验接口。

不动真硬件、不开摄像头——所以可以在任何环境下跑。
"""

from __future__ import annotations

import json
import os
import sys
import threading
import urllib.parse
import urllib.request

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import web  # noqa: E402

results: list[bool] = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


class FakeKVM:
    def __init__(self):
        self.calls = []

    def click(self, x, y, button=1): self.calls.append(("click", x, y, button))
    def move(self, x, y, buttons=0): self.calls.append(("move", x, y, buttons))
    def button_down(self, x, y, button=1): self.calls.append(("down", x, y, button))
    def button_up(self, x, y): self.calls.append(("up", x, y))
    def scroll(self, n): self.calls.append(("scroll", n))
    def combo(self, c): self.calls.append(("combo", c))
    def key_down(self, code, mods): self.calls.append(("down", code, mods))
    def key_up(self, modifiers=0): self.calls.append(("up", modifiers))
    def set_modifiers(self, mods): self.calls.append(("mods", mods))


class FakeScreen:
    def __init__(self): self.n = 0
    def grab(self):
        self.n += 1
        return np.full((180, 320, 3), 40 + (self.n % 5), np.uint8)


_SESSION: dict[str, str] = {}


def _auth(url: str) -> tuple[str, str]:
    """像真浏览器一样先 GET / 拿引导 cookie。

    #1 之后控制台要求令牌：没有 cookie 的请求一律 401。
    """
    parts = urllib.parse.urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    cookie = _SESSION.get(base)
    if not cookie:
        with urllib.request.urlopen(base + "/", timeout=5) as r:
            cookie = r.headers.get("Set-Cookie", "").split(";")[0]
        _SESSION[base] = cookie
    return cookie, base


def req(url, data=None):
    cookie, origin = _auth(url)
    headers = {"Cookie": cookie}
    if data is None:
        try:
            with urllib.request.urlopen(
                    urllib.request.Request(url, headers=headers), timeout=5) as r:
                return r.status, r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            return e.code, e.read(), ""
    body = json.dumps(data).encode()
    headers.update({"Content-Type": "application/json", "Origin": origin})
    r = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, resp.read(), ""
    except urllib.error.HTTPError as e:
        return e.code, e.read(), ""


def _bare_modifier_sends(base, calls) -> bool:
    """单按 Ctrl/Shift 必须真的发一个"只带修饰位"的报告。

    否则 Windows 不知道 Ctrl 被按住，Ctrl+点击 就无法多选文件。
    """
    before = len(calls)
    req(base + "/input", {"kind": "key", "key": "Control", "down": True, "ctrl": True})
    sent = calls[before:]
    req(base + "/input", {"kind": "key", "key": "Control", "down": False})
    return sent == [("mods", 0x01)]


def main() -> int:
    print("Web 控制台")

    # ---- 键名解析 ----
    code, extra = web.resolve_key("a")
    check("字母 a", code == 0x04 and extra == 0, f"{code:#x} {extra:#x}")
    code, extra = web.resolve_key("A")
    check("大写 A 带 shift", code == 0x04 and extra == 0x02, f"{code:#x} {extra:#x}")
    code, extra = web.resolve_key("Enter")
    check("回车", code == 0x28, f"{code:#x}")
    code, extra = web.resolve_key("ArrowLeft")
    check("方向键", code == 0x50, f"{code:#x}")
    code, extra = web.resolve_key("F5")
    check("功能键", code == 0x3E, f"{code:#x}")
    try:
        web.resolve_key("中")
        check("中文按键被拒", False)
    except ValueError:
        check("中文按键被拒", True)

    # ---- 起服务 ----
    kvm = FakeKVM()
    console = web.Console(kvm, FakeScreen(), size=(320, 180))
    srv = web.make_server(console, 0)          # 0 = 随机端口
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    check("服务已启动", port > 0, f"port={port}")

    try:
        st, body, ctype = req(base + "/")
        check("首页可访问", st == 200 and b"<html" in body.lower(), f"{st} {len(body)}B")
        check("页面含捕获按钮", b"data-combo" in body)
        check("页面含截图按钮", b'id="shot"' in body)

        st, body, ctype = req(base + "/frame.jpg")
        check("单帧 JPEG", st == 200 and ctype == "image/jpeg" and body[:2] == b"\xff\xd8",
              f"{st} {len(body)}B")

        # ---- PNG：截图复用 /frame.jpg?fmt=png&w=0（w=0 = 不缩放）----
        st, body, ctype = req(base + "/frame.jpg?fmt=png&w=0")
        check("单帧 PNG", st == 200 and ctype == "image/png"
              and body[:8] == b"\x89PNG\r\n\x1a\n", f"{st} {ctype} {len(body)}B")
        pw = int.from_bytes(body[16:20], "big") if len(body) >= 24 else 0
        ph = int.from_bytes(body[20:24], "big") if len(body) >= 24 else 0
        check("PNG 是无损 IHDR 尺寸", len(body) >= 24 and body[12:16] == b"IHDR"
              and pw == 320 and ph == 180, f"{pw}x{ph}")

        # w=160 必须真的缩到 160×90，证明确实是 w=0 才"不缩放"
        st, body, ctype = req(base + "/frame.jpg?fmt=png&w=160")
        pw = int.from_bytes(body[16:20], "big") if len(body) >= 24 else 0
        ph = int.from_bytes(body[20:24], "big") if len(body) >= 24 else 0
        check("PNG 按 w=160 缩放", st == 200 and ctype == "image/png"
              and pw == 160 and ph == 90, f"{st} {ctype} {pw}x{ph}")

        # MJPEG 流：只读一点，确认是 multipart
        cookie, _origin = _auth(base + "/stream.mjpg")
        r = urllib.request.urlopen(
            urllib.request.Request(base + "/stream.mjpg", headers={"Cookie": cookie}),
            timeout=5)
        chunk = r.read(200)
        r.close()
        check("MJPEG 流可读", b"--frame" in chunk and b"image/jpeg" in chunk, str(chunk[:40]))

        st, body, _ = req(base + "/status")
        j = json.loads(body)
        check("状态接口", st == 200 and j["size"] == [320, 180], str(j))

        # ---- 输入转发 ----
        st, body, _ = req(base + "/input", {"kind": "click", "x": 10, "y": 20, "button": 1})
        check("点击转发", st == 200 and ("click", 10, 20, 1) in kvm.calls, str(kvm.calls[-1]))

        st, body, _ = req(base + "/input", {"kind": "click", "x": 5, "y": 6, "button": 2})
        check("右键转发", ("click", 5, 6, 2) in kvm.calls)

        st, body, _ = req(base + "/input", {"kind": "move", "x": 7, "y": 8})
        check("移动转发", ("move", 7, 8, 0) in kvm.calls)

        st, body, _ = req(base + "/input", {"kind": "scroll", "amount": -3})
        check("滚轮转发", ("scroll", -3) in kvm.calls)

        st, body, _ = req(base + "/input", {"kind": "combo", "combo": "ctrl+alt+delete"})
        check("组合键转发", ("combo", "ctrl+alt+delete") in kvm.calls)

        st, body, _ = req(base + "/input",
                          {"kind": "key", "key": "a", "down": True, "ctrl": True})
        check("按键按下带修饰", ("down", 0x04, 0x01) in kvm.calls, str(kvm.calls[-1]))

        st, body, _ = req(base + "/input",
                          {"kind": "key", "key": "A", "down": True, "ctrl": True})
        check("大写自动补 shift", ("down", 0x04, 0x01 | 0x02) in kvm.calls, str(kvm.calls[-1]))

        st, body, _ = req(base + "/input", {"kind": "key", "key": "Enter", "down": False})
        check("按键松开", any(c[0] == "up" for c in kvm.calls), str(kvm.calls))

        # ---- 依赖 Shift 的字符（? : 大写）----
        kvm.calls.clear()
        req(base + "/input", {"kind": "key", "key": "?", "down": True, "shift": True})
        check("Shift 先单独注册", kvm.calls and kvm.calls[0] == ("mods", 0x02), str(kvm.calls))
        check("再发 Shift+斜杠", ("down", 0x38, 0x02) in kvm.calls, str(kvm.calls))
        req(base + "/input", {"kind": "key", "key": "?", "down": False})
        # 松主键时仍按着的 Shift 必须保留在报告里，否则后续 Shift 组合会失灵
        check("松开主键时保留 Shift", kvm.calls[-1] == ("up", 0x02), str(kvm.calls[-1]))
        # 真正松开 Shift 才会清零
        req(base + "/input", {"kind": "key", "key": "Shift", "down": False})
        check("松开 Shift 后清零", kvm.calls[-1] == ("mods", 0) and console._mods == 0,
              str(kvm.calls[-1]))

        kvm.calls.clear()
        req(base + "/input", {"kind": "key", "key": ":", "down": True, "shift": True})
        check("冒号 = Shift+分号", ("mods", 0x02) in kvm.calls and ("down", 0x33, 0x02) in kvm.calls,
              str(kvm.calls))
        req(base + "/input", {"kind": "key", "key": ":", "down": False})
        req(base + "/input", {"kind": "key", "key": "Shift", "down": False})

        kvm.calls.clear()
        req(base + "/input", {"kind": "key", "key": "A", "down": True, "shift": True})
        check("大写 A = Shift+A", ("mods", 0x02) in kvm.calls and ("down", 0x04, 0x02) in kvm.calls,
              str(kvm.calls))
        req(base + "/input", {"kind": "key", "key": "A", "down": False})

        # 连续两个大写：修饰键不该重复注册（状态机记住了）
        kvm.calls.clear()
        req(base + "/input", {"kind": "key", "key": "B", "down": True, "shift": True})
        mods_calls = [c for c in kvm.calls if c[0] == "mods"]
        check("修饰键状态机生效", len(mods_calls) == 1, str(mods_calls))
        req(base + "/input", {"kind": "key", "key": "B", "down": False})
        req(base + "/input", {"kind": "key", "key": "Shift", "down": False})

        # 最短按住时间：快速按下再松开也要撑住
        import time as _t
        kvm.calls.clear()
        t0 = _t.time()
        req(base + "/input", {"kind": "key", "key": "x", "down": True})
        req(base + "/input", {"kind": "key", "key": "x", "down": False})
        dt = _t.time() - t0
        check("松开被延迟到最短按住时间", dt >= 0.025, f"{dt*1000:.0f}ms")

        check("裸修饰键会发送修饰位", _bare_modifier_sends(base, kvm.calls), str(kvm.calls[-3:]))

        # ---- 全角字符（中文输入法）必须按物理键位转发 ----
        kvm.calls.clear()
        req(base + "/input", {"kind": "key", "key": "？", "code": "Slash",
                              "down": True, "shift": True})
        check("全角问号 = 物理 Slash+Shift",
              ("down", 0x38, 0x02) in kvm.calls, str(kvm.calls))
        req(base + "/input", {"kind": "key", "key": "？", "code": "Slash", "down": False})

        kvm.calls.clear()
        req(base + "/input", {"kind": "key", "key": "：", "code": "Semicolon",
                              "down": True, "shift": True})
        check("全角冒号 = 物理 Semicolon+Shift",
              ("down", 0x33, 0x02) in kvm.calls, str(kvm.calls))
        req(base + "/input", {"kind": "key", "key": "：", "code": "Semicolon", "down": False})

        kvm.calls.clear()
        req(base + "/input", {"kind": "key", "key": "Ａ", "code": "KeyA",
                              "down": True, "shift": True})
        check("全角大写 A = 物理 KeyA+Shift",
              ("down", 0x04, 0x02) in kvm.calls, str(kvm.calls))
        req(base + "/input", {"kind": "key", "key": "Ａ", "code": "KeyA", "down": False})

        # 物理键位优先于字符：即使 key 是怪字符，只要有 code 就能发
        kvm.calls.clear()
        req(base + "/input", {"kind": "key", "key": "\u00e9", "code": "KeyE", "down": True})
        check("怪字符但有物理键位也能发",
              ("down", 0x08, 0x00) in kvm.calls, str(kvm.calls))
        req(base + "/input", {"kind": "key", "key": "\u00e9", "code": "KeyE", "down": False})

        # 没有 code 时仍能按字符兜底（半角 ASCII）
        kvm.calls.clear()
        req(base + "/input", {"kind": "key", "key": "a", "down": True})
        check("无 code 时按字符兜底", ("down", 0x04, 0x00) in kvm.calls, str(kvm.calls))
        req(base + "/input", {"kind": "key", "key": "a", "down": False})

        st, body, _ = req(base + "/input", {"kind": "nope"})
        check("未知类型报错", st == 400, f"{st}")

        st, body, _ = req(base + "/nope")
        check("404", st == 404)

        # ---- 拖拽：按下 -> 带按键位移动 -> 松开 ----
        kvm.calls.clear()
        req(base + "/input", {"kind": "down", "x": 100, "y": 200, "button": 1})
        req(base + "/input", {"kind": "move", "x": 150, "y": 250, "buttons": 1})
        req(base + "/input", {"kind": "move", "x": 200, "y": 300, "buttons": 1})
        req(base + "/input", {"kind": "up", "x": 220, "y": 320})
        seq = [(c[0],) for c in kvm.calls]
        check("拖拽顺序 按下→移动→移动→松开",
              seq == [("down",), ("move",), ("move",), ("up",)], str(seq))
        check("起点坐标正确", kvm.calls[0] == ("down", 100, 200, 1), str(kvm.calls[0]))
        check("移动时按着左键",
              all(c[3] == 1 for c in kvm.calls if c[0] == "move" and len(c) == 4),
              str([c for c in kvm.calls if c[0] == "move"]))
        check("终点松开", kvm.calls[-1] == ("up", 220, 320))

        # 右键拖拽也要能带按键位
        kvm.calls.clear()
        req(base + "/input", {"kind": "down", "x": 1, "y": 2, "button": 2})
        req(base + "/input", {"kind": "move", "x": 3, "y": 4, "buttons": 2})
        req(base + "/input", {"kind": "up", "x": 3, "y": 4})
        check("右键也能拖", kvm.calls[0][3] == 2 and kvm.calls[1][3] == 2, str(kvm.calls))

        # ---- 鼠标按下/松开也不能太快（多线程服务端不保证顺序）----
        import time as _t2
        kvm.calls.clear()
        t0 = _t2.time()
        req(base + "/input", {"kind": "down", "x": 10, "y": 20, "button": 2})
        req(base + "/input", {"kind": "up", "x": 10, "y": 20})
        dt = _t2.time() - t0
        check("右键按住被延迟到最短时长", dt >= 0.030, f"{dt*1000:.0f}ms")
        seq = [c[0] for c in kvm.calls]
        check("按下一定在松开之前", seq == ["down", "up"], str(seq))

        check("事件计数", console.events >= 15, str(console.events))
    finally:
        srv.shutdown()
        srv.server_close()

    # ---- 没有摄像头时不能崩 ----
    console2 = web.Console(FakeKVM(), None, size=(320, 180))
    frame = console2.frame()
    check("无摄像头时给占位图", frame.shape == (180, 320, 3), str(frame.shape))

    class BrokenScreen:
        def grab(self): raise RuntimeError("camera gone")

    console3 = web.Console(FakeKVM(), BrokenScreen(), size=(320, 180))
    check("摄像头报错时降级", console3.frame().shape == (180, 320, 3))
    check("记住错误信息", "camera gone" in (console3.last_error or ""))

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
