"""
AgentLink —— 把 KVM 当成一条**低带宽文本串口**，用来跟 Windows 上的 agent 对话。

    Mac agent ──(键盘: 打字 + 回车)──> Windows 上那个 agent 的输入框
    Mac agent <──(摄像头: 截图 + OCR)── Windows 上那个 agent 的回答

没有任何网络参与，只有 USB HID 和 HDMI。

为什么需要哨兵
--------------
屏幕是"广播式"的：你只能看到所有文字，分不清哪句是这次问的、哪句是上次的。
所以每次提问带一个唯一编号，并要求对方在回答末尾回显同一个编号：

    KVMREQ7  把这份报告总结成三点  At the end, output exactly one line: KVMDONE7

Mac 侧等到 KVMDONE7 出现、且连续两帧画面稳定，才认为回答结束。

两个踩过的坑（仿真测试逼出来的）
--------------------------------
1. **哨兵不能用 `<<< >>>`**：OCR 会把 `<<<REQ` 读成 `<<KREQ`、`>>>` 读成 `>»>`，
   精确匹配直接失效。所以哨兵改成纯大写字母+数字。
2. **请求正文里天然带着一次哨兵**（就在"请回显…"那句里），
   所以聊天记录里一开始就有 KVMDONE7。判定完成必须要求出现**两次**
   （我们打出的一次 + 对方回显的一次）。
   如果目标端的 UI 不显示用户自己发的消息，把 done_min_count 调成 1。

还有一条：匹配前会把标点和空白全部抹掉再做比较（canonicalize），
所以 OCR 把逗号读成句号、或者多塞了空格，都不影响。
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from . import ocr

_ALNUM = re.compile(r"[^A-Za-z0-9]")


def _canon(text: str) -> tuple[str, list[int]]:
    """抹掉所有非字母数字并转大写，同时保留"每个字符在原文里的下标"映射。"""
    chars: list[str] = []
    index: list[int] = []
    for i, ch in enumerate(text):
        if ch.isalnum():
            chars.append(ch.upper())
            index.append(i)
    index.append(len(text))
    return "".join(chars), index


class LinkError(RuntimeError):
    pass


class LinkTimeout(LinkError):
    def __init__(self, msg: str, last_frame: str | None = None) -> None:
        super().__init__(msg)
        self.last_frame = last_frame


@dataclass
class Layout:
    """Windows 上那个 agent 的界面坐标（像素，原生分辨率）。"""

    input_xy: tuple[int, int]
    transcript: tuple[int, int, int, int] | None = None
    pre_click: list[tuple[int, int]] = field(default_factory=list)


class AgentLink:
    def __init__(
        self,
        kvm: Any,
        screen: Any,
        layout: Layout,
        *,
        poll_interval: float = 0.8,
        settle_frames: int = 2,
        default_timeout: float = 180.0,
        type_interval: float = 0.012,
        shot_dir: str | None = None,
        instruction: str = "At the end, output exactly one line: {done}",
        done_min_count: int = 2,
    ) -> None:
        self.kvm = kvm
        self.screen = screen
        self.layout = layout
        self.poll_interval = poll_interval
        self.settle_frames = settle_frames
        self.default_timeout = default_timeout
        self.type_interval = type_interval
        self.shot_dir = shot_dir
        self.instruction = instruction
        self.done_min_count = done_min_count
        self._last_instruction = ""
        self._tag = 0

    # ------------------------------------------------------------ 协议串
    @staticmethod
    def req_marker(tag: int) -> str:
        return f"KVMREQ{tag}"

    @staticmethod
    def done_marker(tag: int) -> str:
        return f"KVMDONE{tag}"

    # ------------------------------------------------------------ 画面
    def _read(self, frame: Any) -> str:
        region = self.layout.transcript
        img = ocr.crop(frame, region) if region else frame
        return ocr.normalize(ocr.recognize_text(img))

    def _dump(self, frame: Any, reason: str) -> str | None:
        if not self.shot_dir or frame is None:
            return None
        import os

        os.makedirs(self.shot_dir, exist_ok=True)
        path = os.path.join(self.shot_dir, f"fail_{reason}_{int(time.time())}.png")
        try:
            import cv2

            cv2.imwrite(path, frame)
            return path
        except Exception:
            return None

    # ------------------------------------------------------------ 发送
    def _focus(self) -> None:
        for xy in self.layout.pre_click:
            self.kvm.click(*xy)
            time.sleep(0.3)
        self.kvm.click(*self.layout.input_xy)
        time.sleep(0.25)

    def _clear(self) -> None:
        self.kvm.combo("ctrl+a")
        time.sleep(0.15)
        self.kvm.combo("delete")
        time.sleep(0.15)

    def _verify_typed(self, tag: int, prompt: str, attempts: int = 3) -> None:
        """确认请求真的落进了输入框，再按回车。

        长 prompt 在单行输入框里会向左滚动，开头的标记可能看不见了，
        所以头部标记和尾部片段任意一个对上就算成功；比较走 canonicalize。
        """
        head = _canon(self.req_marker(tag))[0]
        tail = _canon(prompt[-30:])[0]
        frame = None
        for _ in range(attempts):
            frame = self.screen.grab()
            got = _canon(self._read(frame))[0]
            if head in got or (tail and tail in got):
                return
            time.sleep(0.3)
        path = self._dump(frame, f"typefail_{tag}")
        raise LinkError(
            f"输入框里没找到 {self.req_marker(tag)}，请求可能没打进去。\n"
            f"排查：焦点丢了？input_xy 坐标不对？输入框被弹窗挡住？\n"
            f"最后画面: {path}"
        )

    def ask(self, text: str, timeout: float | None = None) -> str:
        """把 text 发给 Windows 上的 agent，等它的回答，返回纯文本。"""
        self._tag += 1
        tag = self._tag

        # 换行在聊天框里等于"发送"，会把一句话拆成好几条，必须压平
        body = " ".join(str(text).split())
        self._last_instruction = self.instruction.format(done=self.done_marker(tag))
        prompt = f"{self.req_marker(tag)} {body} {self._last_instruction}"

        self._focus()
        self._clear()
        self.kvm.ensure_caps_off()
        self.kvm.type_text(prompt, interval=self.type_interval)
        self._verify_typed(tag, prompt)
        self.kvm.combo("enter")

        return self._wait_for(tag, timeout or self.default_timeout)

    # ------------------------------------------------------------ 接收
    def _wait_for(self, tag: int, timeout: float) -> str:
        done = _canon(self.done_marker(tag))[0]
        deadline = time.monotonic() + timeout
        stable = 0
        last_raw = ""
        frame = None

        while time.monotonic() < deadline:
            frame = self.screen.grab()
            raw = self._read(frame)
            canon = _canon(raw)[0]

            if canon.count(done) >= self.done_min_count:
                if raw == last_raw:
                    stable += 1
                    if stable >= self.settle_frames:
                        return self._extract(raw, tag)
                else:
                    stable = 0
                    last_raw = raw
            else:
                stable = 0
                last_raw = raw

            time.sleep(self.poll_interval)

        path = self._dump(frame, f"timeout_{tag}")
        raise LinkTimeout(
            f"等 {self.done_marker(tag)} 超时（{timeout:.0f}s）。\n"
            f"可能原因：对方没回、卡住了、没按格式回显哨兵。\n"
            f"如果对方其实回答了，把 done_min_count 调成 1 再试。\n"
            f"最后画面: {path}"
        )

    def _extract(self, raw: str, tag: int) -> str:
        """截出对方的回答。

        锚点是"我们追加的那句格式要求"的结尾——回答在它之后。
        找第一个 DONE 会截到自己的请求上，所以从后往前找。
        """
        canon, index = _canon(raw)
        done_c = _canon(self.done_marker(tag))[0]

        end_c = canon.rfind(done_c)
        end = index[end_c] if end_c >= 0 else len(raw)

        start = -1
        if self._last_instruction:
            pos = raw.rfind(self._last_instruction)
            if pos >= 0:
                start = pos + len(self._last_instruction)
        if start < 0:
            req_c = _canon(self.req_marker(tag))[0]
            p = canon.rfind(req_c)
            start = index[min(p + len(req_c), len(index) - 1)] if p >= 0 else 0

        answer = raw[start:end].strip()
        if self._last_instruction:
            answer = answer.replace(self._last_instruction, "").strip()
        # 去掉可能被截进来的尾部残余指令
        answer = re.sub(r"KVM\s*DONE\s*\d+\s*$", "", answer, flags=re.I).strip()
        return answer

    # ------------------------------------------------------------ 探活
    def ping(self, timeout: float = 60.0) -> bool:
        try:
            self.ask("Reply with the single word pong", timeout=timeout)
            return True
        except LinkError:
            return False
