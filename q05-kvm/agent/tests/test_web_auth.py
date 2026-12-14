#!/usr/bin/env python3
"""控制面安全边界（#1 / Q05-1-D2）。

假设备 + 真端口，只测"该拒绝的都拒绝了"：
token、Origin、Host、方法、Content-Type、帧大小、并发连接、空闲超时。

    python tests/test_web_auth.py
"""

from __future__ import annotations

import base64
import json
import os
import socket
import struct
import sys
import threading
import time
import urllib.error
import urllib.request

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import web  # noqa: E402

TOKEN = "test-token-0123456789abcdef"
results: list[bool] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


class FakeKVM:
    def click(self, *a, **k): pass
    def move(self, *a, **k): pass
    def button_down(self, *a, **k): pass
    def button_up(self, *a, **k): pass
    def scroll(self, *a, **k): pass
    def hscroll(self, *a, **k): pass
    def combo(self, *a, **k): pass
    def key_down(self, *a, **k): pass
    def key_up(self, *a, **k): pass
    def set_modifiers(self, *a, **k): pass
    def reset_mcu(self, *a, **k): pass
    def usb_switch(self, *a, **k): pass
    def usb_status(self, *a, **k): return {}
    def set_rgb(self, *a, **k): pass


class FakeScreen:
    def grab(self):
        return np.full((180, 320, 3), 40, np.uint8)


def start(**kw):
    console = web.Console(FakeKVM(), FakeScreen(), size=(320, 180))
    srv = web.make_server(console, 0, token=TOKEN, **kw)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def http(port: int, path: str, headers: dict | None = None,
         data: bytes | None = None, method: str | None = None,
         host: str = "127.0.0.1"):
    url = f"http://{host}:{port}{path}"
    r = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def good(port: int, origin: bool = True, cookie: bool = True) -> dict:
    h = {}
    if cookie:
        h["Cookie"] = f"q05_token={TOKEN}"
    if origin:
        h["Origin"] = f"http://127.0.0.1:{port}"
    return h


def err_of(body: bytes) -> str:
    try:
        return json.loads(body).get("error", "")
    except Exception:
        return ""


def ws_open(port: int, origin: str | None = None, cookie: str | None = None,
            path: str = "/ws") -> socket.socket:
    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    key = base64.b64encode(os.urandom(16)).decode()
    lines = [
        f"GET {path} HTTP/1.1",
        f"Host: 127.0.0.1:{port}",
        "Upgrade: websocket",
        "Connection: Upgrade",
        f"Sec-WebSocket-Key: {key}",
        "Sec-WebSocket-Version: 13",
    ]
    if origin is not None:
        lines.append(f"Origin: {origin}")
    if cookie is not None:
        lines.append(f"Cookie: q05_token={cookie}")
    s.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
    return s


def raw_request(port: int, payload: bytes, timeout: float = 5.0) -> str:
    """发原始 HTTP 报文，读回状态行 + 头（不读 body）。"""
    s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    try:
        s.sendall(payload)
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
        return buf.decode("latin1", "replace")
    finally:
        s.close()


def read_response(s: socket.socket,
                  timeout: float = 5.0) -> tuple[str, dict[str, str], bytes]:
    """读一个完整 HTTP 响应：状态行 + 头 + 按 Content-Length 声明的 body。

    只读到 b"\\r\\n\\r\\n" 是不够的：服务端的响应头和 body 是两次 write，
    可能落在两个 TCP 段里。body 没读干净时，下一次 recv 拿到的是残留的
    JSON 报文而不是 EOF——413 用例之前就在这上面 flaky。
    """
    s.settimeout(timeout)
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = s.recv(4096)
        if not chunk:
            break
        buf += chunk
    head, sep, body = buf.partition(b"\r\n\r\n")
    lines = head.decode("latin1", "replace").split("\r\n")
    status = lines[0] if lines else ""
    headers: dict[str, str] = {}
    if sep:
        for line in lines[1:]:
            name, colon, value = line.partition(":")
            if colon:
                headers[name.strip().lower()] = value.strip()
    try:
        declared = int(headers.get("content-length") or 0)
    except ValueError:
        declared = 0
    while len(body) < declared:
        chunk = s.recv(min(4096, declared - len(body)))
        if not chunk:
            break
        body += chunk
    return status, headers, body


def ws_status(s: socket.socket) -> str:
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = s.recv(512)
        if not chunk:
            break
        buf += chunk
    return buf.split(b"\r\n", 1)[0].decode("latin1")


def startup_stdout() -> tuple[str, str]:
    """跑一遍 main()，返回 (标准输出, 传进 make_server 的令牌)。

    设备与 HTTP 服务都被替换：这里只关心启动时**打印了什么**。
    ./kvm 会把 stdout 重定向进 logs/webconsole.log，所以令牌绝不能出现在输出里。
    """
    import contextlib
    import io

    import q05kvm.device as device_mod
    from q05kvm import web as web_mod

    seen: dict[str, str] = {}

    class FakeDevice:
        def __init__(self, *a, **k): pass
        def open(self): pass
        def close(self): pass
        def usb_switch(self, *a, **k): pass
        def usb_status(self): return {}

    class FakeServer:
        def serve_forever(self): raise KeyboardInterrupt
        def server_close(self): pass

    orig_device, orig_make = device_mod.KVM, web_mod.make_server

    def fake_make(console, port, host="127.0.0.1", **kw):
        seen["token"] = kw.get("token", "")
        return FakeServer()

    device_mod.KVM = FakeDevice
    web_mod.make_server = fake_make
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            web_mod.main(["--no-camera", "--port", "0"])
    finally:
        device_mod.KVM = orig_device
        web_mod.make_server = orig_make
    return out.getvalue(), seen.get("token", "")


def main() -> int:
    print("控制面安全边界")

    srv, port = start()
    base = f"http://127.0.0.1:{port}"

    try:
        # ---------- 引导页 ----------
        st, body, hdr = http(port, "/")
        sc = hdr.get("Set-Cookie", "")
        check("首页免令牌可访问", st == 200 and b"<html" in body.lower(), f"{st}")
        check("首页下发 HttpOnly/SameSite cookie",
              "HttpOnly" in sc and "SameSite=Strict" in sc, sc)
        check("首页 no-store", "no-store" in hdr.get("Cache-Control", ""))

        st, body, hdr = http(port, "/", headers={"Cookie": "q05_token=stale-value"})
        check("旧 cookie 也能被刷新（重启后恢复）",
              st == 200 and TOKEN in hdr.get("Set-Cookie", ""))

        # ---------- 令牌 ----------
        st, body, _ = http(port, "/status")
        check("无 cookie 拒绝 401", st == 401 and err_of(body) == "no_cookie", f"{st} {body[:60]}")

        st, body, _ = http(port, "/status", headers={"Cookie": "q05_token=wrong"})
        check("错误 cookie 拒绝 401 stale_token",
              st == 401 and err_of(body) == "stale_cookie", f"{st} {err_of(body)}")

        st, body, _ = http(port, "/frame.jpg")
        check("画面无 cookie 也拒绝", st == 401, f"{st}")

        st, body, ctype = http(port, "/frame.jpg", headers=good(port, origin=False))
        check("同源 <img>（不带 Origin）仍可用",
              st == 200 and ctype.get("Content-Type") == "image/jpeg", f"{st} {ctype}")

        st, body, _ = http(port, "/status", headers=good(port))
        check("带 cookie + Origin 可读状态", st == 200, f"{st}")

        # ---------- Origin ----------
        h = good(port, origin=False)
        h["Origin"] = "http://evil.example"
        st, body, _ = http(port, "/status", headers=h)
        check("跨站 Origin 拒绝", st == 403 and err_of(body) == "bad_origin", f"{st} {err_of(body)}")

        h = good(port, origin=False)
        h["Origin"] = "null"
        st, body, _ = http(port, "/status", headers=h)
        check("Origin: null 拒绝", st == 403 and err_of(body) == "null_origin", f"{st}")

        h = good(port)
        h["Origin"] = f"https://127.0.0.1:{port}"
        st, body, _ = http(port, "/status", headers=h)
        check("跨协议 Origin 拒绝", st == 403, f"{st}")

        # ---------- Host ----------
        h = good(port)
        h["Host"] = "evil.example:80"
        st, body, _ = http(port, "/status", headers=h)
        check("Host 不匹配拒绝 400", st == 400 and err_of(body) == "bad_host", f"{st} {err_of(body)}")

        # ---------- /input ----------
        payload = json.dumps({"kind": "key", "key": "a", "down": True}).encode()
        h = good(port)
        h["Content-Type"] = "application/json"
        st, body, _ = http(port, "/input", headers=h, data=payload)
        check("正常输入放行", st == 200, f"{st} {body[:60]}")

        h = good(port, origin=False)
        h["Content-Type"] = "application/json"
        st, body, _ = http(port, "/input", headers=h, data=payload)
        check("POST 缺 Origin 拒绝", st == 403 and err_of(body) == "no_origin", f"{st} {err_of(body)}")

        h = good(port, cookie=False)
        h["Content-Type"] = "application/json"
        st, body, _ = http(port, "/input", headers=h, data=payload)
        check("POST 无 cookie 拒绝", st == 401, f"{st}")

        h = good(port)
        h["Content-Type"] = "text/plain"
        st, body, _ = http(port, "/input", headers=h, data=payload)
        check("非 JSON Content-Type 拒绝 415", st == 415, f"{st} {err_of(body)}")

        st, body, _ = http(port, "/input", headers=good(port))
        check("GET /input 不执行（404）", st == 404, f"{st}")

        # 超大 body 用原始 socket 测（见下面"超大 body"一节）：
        # 服务端按设计不读就关连接，urllib 会先收到 RST。

        st, body, _ = http(port, "/nope", headers=good(port, origin=False))
        check("未知路径 404", st == 404, f"{st}")

        # ---------- WebSocket ----------
        s0 = ws_open(port, origin=f"http://127.0.0.1:{port}", cookie=None)
        line0 = ws_status(s0)
        check("/ws 无 cookie 拒绝 401", "401" in line0, line0)
        s0.close()

        s1 = ws_open(port, origin="http://evil.example", cookie=TOKEN)
        line1 = ws_status(s1)
        check("/ws 跨站 Origin 拒绝 403", "403" in line1, line1)
        s1.close()

        s2 = ws_open(port, origin=None, cookie=TOKEN, path="/raw")
        line2 = ws_status(s2)
        check("/raw 缺 Origin 拒绝 403", "403" in line2, line2)
        s2.close()

        s3 = ws_open(port, origin=f"http://127.0.0.1:{port}", cookie=TOKEN)
        check("/ws 正常握手 101", "101" in ws_status(s3))

        s4 = ws_open(port, origin=f"http://127.0.0.1:{port}", cookie=TOKEN)
        check("第二个 /ws 拒绝 429", "429" in ws_status(s4), "只允许一个输入通道")
        s4.close()
        s3.close()
        time.sleep(0.2)

        s5 = ws_open(port, origin=f"http://127.0.0.1:{port}", cookie=TOKEN)
        ws_status(s5)
        s5.sendall(b"\x81\x7f" + struct.pack(">Q", 200000) + b"\x00\x00\x00\x00")
        got = s5.recv(16)
        code = struct.unpack(">H", got[2:4])[0] if len(got) >= 4 else -1
        check("超大帧以 1009 关闭", code == 1009, f"code={code}")
        s5.close()

        # ---------- 空闲超时（独立服务，0.4s）----------
        srv2, port2 = start(ws_idle_timeout=0.4)
        try:
            s6 = ws_open(port2, origin=f"http://127.0.0.1:{port2}", cookie=TOKEN)
            ws_status(s6)
            time.sleep(1.2)
            closed = s6.recv(16) == b""
            check("空闲 /ws 被服务端断开", closed)
            s6.close()
        finally:
            srv2.shutdown()
            srv2.server_close()

        # ---------- 重复 Host（原始报文，urllib 拼不出来）----------
        dup = (f"GET /status HTTP/1.1\r\n"
               f"Host: 127.0.0.1:{port}\r\n"
               f"Host: evil.example\r\n"
               f"Cookie: q05_token={TOKEN}\r\n\r\n").encode()
        resp = raw_request(port, dup)
        check("重复 Host 头拒绝 400", "400" in resp.split("\r\n")[0],
              resp.split("\r\n")[0])

        # ---------- 负 Content-Length ----------
        neg = (f"POST /input HTTP/1.1\r\n"
               f"Host: 127.0.0.1:{port}\r\n"
               f"Origin: http://127.0.0.1:{port}\r\n"
               f"Cookie: q05_token={TOKEN}\r\n"
               f"Content-Type: application/json\r\n"
               f"Content-Length: -5\r\n\r\n").encode()
        resp = raw_request(port, neg)
        check("负 Content-Length 拒绝 400", "400" in resp.split("\r\n")[0],
              resp.split("\r\n")[0])

        # ---------- 超大 body：拒了就要关连接 ----------
        big_req = (f"POST /input HTTP/1.1\r\n"
                   f"Host: 127.0.0.1:{port}\r\n"
                   f"Origin: http://127.0.0.1:{port}\r\n"
                   f"Cookie: q05_token={TOKEN}\r\n"
                   f"Content-Type: application/json\r\n"
                   f"Content-Length: 70000\r\n\r\n").encode()
        s_big = socket.create_connection(("127.0.0.1", port), timeout=5)
        s_big.sendall(big_req)
        # 只发头、不发那 70000 字节 body：服务端按设计不读就直接关，
        # 真灌一大段 body 反而可能让对端回 RST，把刚写出的响应冲掉。
        # 但服务端回的 413 响应本身带 Content-Length，必须按声明读干净；
        # 只读到 "\r\n\r\n" 就 recv，会把残留的 JSON body 当成"没关闭"，
        # 这正是之前 flaky 的竞态点。
        status, hdr, body = read_response(s_big)
        check("超大 body 返回 413 + Connection: close",
              "413" in status and hdr.get("connection", "").lower() == "close",
              status)
        check("413 响应体完整（too_large）", err_of(body) == "too_large",
              f"{len(body)}B {body[:60]}")
        # body 已按声明读满，再 recv 只能是 EOF；超时代表服务端没关连接，
        # 是失败，不能和 EOF 混为一谈（也就不用 sleep/重试掩盖）。
        s_big.settimeout(3)
        try:
            tail = s_big.recv(16)
            closed = tail == b""
            how = "EOF" if closed else f"残留 {len(tail)}B: {tail[:24]!r}"
        except ConnectionResetError:
            closed, how = True, "RST"
        except socket.timeout:
            closed, how = False, "读超时：连接没有被关闭"
        check("413 之后连接被关闭", closed, how)
        s_big.close()

        # ---------- 不支持的方法 ----------
        for method in ("PUT", "DELETE", "OPTIONS", "PATCH"):
            st, body, hdr = http(port, "/input", headers=good(port),
                                 data=b"{}", method=method)
            check(f"{method} 明确 405（不是 501）",
                  st == 405 and hdr.get("Allow") == "GET, POST",
                  f"{st} Allow={hdr.get('Allow')}")

        # ---------- localhost 与 127.0.0.1 都要真能用 ----------
        # 服务绑在 127.0.0.1；浏览器却常用 localhost。两个名字都必须在白名单里，
        # 而且要真的走一遍，不能只写在集合里。
        st, body, hdr = http(port, "/", host="localhost")
        check("localhost 能取到引导 cookie",
              st == 200 and TOKEN in hdr.get("Set-Cookie", ""), f"{st}")

        st, body, _ = http(port, "/status", host="localhost",
                           headers={"Cookie": f"q05_token={TOKEN}",
                                    "Origin": f"http://localhost:{port}"})
        check("localhost 同源读取放行", st == 200, f"{st}")

        st, body, _ = http(port, "/input", host="localhost",
                           headers={"Cookie": f"q05_token={TOKEN}",
                                    "Origin": f"http://localhost:{port}",
                                    "Content-Type": "application/json"},
                           data=b'{"kind":"key","key":"a","down":true}')
        check("localhost 同源输入放行", st == 200, f"{st}")

        # ---------- 绑定地址 ----------
        check("--host 非回环被拒", web.check_bind_host("0.0.0.0") is not None)
        check("--host 回环放行", web.check_bind_host("127.0.0.1") is None)
    finally:
        srv.shutdown()
        srv.server_close()

    # ---------- 启动日志不得泄露令牌 ----------
    out, tok = startup_stdout()
    check("启动确实生成了令牌", bool(tok), f"len={len(tok)}")
    check("启动日志不含令牌", tok not in out, out.strip().splitlines()[:1])
    check("启动日志不出现令牌字样", "令牌" not in out, out.strip()[:80])

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败（共 {len(results)} 项）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())