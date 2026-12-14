"""
TerminalLink —— 在**终端**上跑文本协议，比聊天窗口可靠一个档次。

聊天窗口是自由排版：气泡位置不固定、有头像有换行、你分不清哪段是新的。
终端是逐行追加的，于是可以做真正的帧协议：

    BEGIN 7 LINES 3 FROM 1
    L001|2cf24dba|hello
    L002|9f86d081|world
    L003|5e884898|third line
    END 7

每行三件套：
  - 行号     -> 缺了哪行、乱序了都知道
  - 哈希     -> sha256(正文)[:8]，对不上说明这个字被 OCR 读错了
  - 正文     -> 定长折行（由 Windows 侧的 kvm_repl.py 负责），避免终端自动折行

Mac 侧只认这套格式。任何一行读不出来或哈希不符，就用 GET 只重传那几行，
不用整段重来。这是聊天窗口方案做不到的。

配套的 Windows 端：`windows/kvm_repl.py`
"""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from typing import Any

from . import ocr

BEGIN_RE = re.compile(r"BEGIN\s+(\d+)\s+LINES\s+(\d+)")
END_RE = re.compile(r"END\s+(\d+)")
PAGE_RE = re.compile(r"PAGE\s+\d+")
# 允许 OCR 把分隔符 | 读成 l / I / !
LINE_RE = re.compile(
    r"L\s*(\d{1,3})\s*[|lI!]\s*([0-9a-fA-F]{8})\s*[|lI!]\s?(.{0,96})"
)

# OCR 常见误读：把 0 读成 O、把 1 读成 l/I。
# 只映射这些"本来就不是十六进制字符"的字母——B/S 是合法十六进制位，
# 一旦映射就会把正确的哈希改坏（这个 bug 是被测试抓出来的）。
_HEX_FIX = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1"})


def line_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def _alnum(text: str) -> str:
    """只留字母数字并转大写，用于"这句话有没有真的打进去"的容错比对。"""
    return "".join(ch for ch in text if ch.isalnum()).upper()


@dataclass
class ParsedFrame:
    lines: dict[int, str] = field(default_factory=dict)   # 行号 -> 正文（仅哈希通过的）
    bad: dict[int, str] = field(default_factory=dict)      # 行号 -> 失败原因
    total: int | None = None
    saw_page: bool = False
    done: bool = False

    @property
    def ok(self) -> bool:
        return (
            self.done
            and self.total is not None
            and len(self.lines) == self.total
            and not self.bad
        )


def parse_screen(raw: str, tag: int, total_hint: int | None = None) -> ParsedFrame:
    """从 OCR 出来的一屏文字里解析帧。纯函数，方便单独测试。"""
    pf = ParsedFrame()

    m = BEGIN_RE.search(raw)
    if m:
        pf.total = int(m.group(2))
    elif total_hint is not None:
        pf.total = total_hint

    pf.saw_page = bool(PAGE_RE.search(raw))
    pf.done = END_RE.search(raw) is not None

    for match in LINE_RE.finditer(raw):
        n = int(match.group(1))
        hexpart = match.group(2).translate(_HEX_FIX).lower()
        text = match.group(3).rstrip()
        if line_hash(text) == hexpart:
            pf.lines.setdefault(n, text)
        else:
            pf.bad.setdefault(n, f"哈希不符（读到 {text!r}）")
    return pf


class TerminalLink:
    """在 Windows 终端里驱动 kvm_repl.py。"""

    def __init__(
        self,
        kvm: Any,
        screen: Any,
        *,
        click_xy: tuple[int, int] | None = None,
        poll_interval: float = 0.6,
        default_timeout: float = 120.0,
        type_interval: float = 0.008,
        shot_dir: str | None = "./shots",
    ) -> None:
        self.kvm = kvm
        self.screen = screen
        self.click_xy = click_xy
        self.poll_interval = poll_interval
        self.default_timeout = default_timeout
        self.type_interval = type_interval
        self.shot_dir = shot_dir
        self._tag = 0

    # ------------------------------------------------------------ 发送
    def _focus(self) -> None:
        if self.click_xy:
            self.kvm.click(*self.click_xy)
            time.sleep(0.2)
        # 清掉可能残留的半行（readline 风格的行编辑器认 ctrl+u）
        self.kvm.combo("ctrl+u")
        time.sleep(0.05)

    def _send_line(self, text: str, verify: bool = True) -> None:
        """打字 -> 校验 -> 回车。

        校验这一步很重要：如果焦点没抢到（点到了别的窗口），
        这些字符会被打进别处，而回车可能触发别的窗口里的"确认/删除"。
        宁可在回车之前就报错。
        """
        self.kvm.ensure_caps_off()
        self.kvm.type_text(text, interval=self.type_interval)
        time.sleep(0.1)
        if verify:
            self._verify_line(text)
        self.kvm.combo("enter")

    def _verify_line(self, text: str, attempts: int = 2) -> None:
        needle = _alnum(text[-32:])
        if not needle:
            return
        for _ in range(attempts):
            if needle in _alnum(self._read()):
                return
            time.sleep(0.2)
        raise FrameError(
            f"输入没落到终端里（找不到 {text[-32:]!r}）。焦点没抢到？"
            f"终端被挡住？已拦下回车，没有发出任何命令。"
        )

    def _read(self) -> str:
        return ocr.normalize(ocr.recognize_text(self.screen.grab()))

    # ------------------------------------------------------------ 主流程
    def run(self, command: str, timeout: float | None = None) -> str:
        """执行一条命令，返回它的完整输出（多行）。"""
        self._tag += 1
        tag = self._tag
        self._focus()
        self._send_line(f"RUN {tag} {command}")
        lines = self._collect(tag, timeout or self.default_timeout)
        return "\n".join(lines[i] for i in sorted(lines))

    def ask(self, text: str, timeout: float | None = None) -> str:
        """把任务交给 Windows 上的 CLI agent，返回它的输出。

        走的是 REPL 的 ASK 命令：Mac 侧不需要知道对方命令行的语法，
        语法由 Windows 侧的 --agent-cmd 模板决定。
        """
        self._tag += 1
        tag = self._tag
        body = " ".join(str(text).split())   # 换行会把一条命令拆成两条
        self._focus()
        self._send_line(f"ASK {tag} {body}")
        lines = self._collect(tag, timeout or self.default_timeout)
        return "\n".join(lines[i] for i in sorted(lines))

    def get_range(self, tag: int, start: int, end: int) -> None:
        """重传某帧的第 start..end 行（用于补读错的行）。"""
        self._focus()
        self._send_line(f"GET {tag} {start} {end}")

    def _collect(self, tag: int, timeout: float) -> dict[int, str]:
        deadline = time.monotonic() + timeout
        got: dict[int, str] = {}
        total: int | None = None
        last_page_text = ""
        retried = False

        while time.monotonic() < deadline:
            raw = self._read()
            pf = parse_screen(raw, tag, total_hint=total)
            if pf.total is not None:
                total = pf.total
            got.update(pf.lines)

            # 到页尾了：按一个回车翻页（同一屏只按一次）
            if pf.saw_page and not pf.done and raw != last_page_text:
                last_page_text = raw
                self.kvm.combo("enter")

            if pf.done and total is not None:
                missing = [n for n in range(1, total + 1) if n not in got]
                if not missing:
                    return got

                if not retried:
                    # 只重传坏的那几行，而不是整段重来
                    retried = True
                    lo, hi = min(missing), max(missing)
                    self.get_range(tag, lo, hi)
                    time.sleep(self.poll_interval)
                    continue

                raise FrameError(
                    f"帧 {tag} 有 {len(missing)} 行读不出来：{missing[:10]}"
                    f"(共 {total} 行)"
                )

            time.sleep(self.poll_interval)

        raise FrameError(f"帧 {tag} 超时（{timeout:.0f}s），已收到 {len(got)} 行")

    # ------------------------------------------------------------ 探活
    def handshake(self, timeout: float = 30.0) -> bool:
        """确认对端 REPL 活着且能正常回帧。"""
        self._focus()
        self._send_line("PING")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if "PONG" in self._read():
                return True
            time.sleep(self.poll_interval)
        return False


class FrameError(RuntimeError):
    pass
