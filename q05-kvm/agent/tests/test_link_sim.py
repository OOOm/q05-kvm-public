#!/usr/bin/env python3
"""
端到端仿真测试：不需要 KVM 硬件，验证「文本协议 + OCR 闭环」跑得通。

用一个假屏（cv2 画出来的聊天窗口）+ 假 KVM（记录打字/点击），
配上真的 Vision OCR，走完整的 ask() 流程。

    python tests/test_link_sim.py

它验证的是真实链路里最容易出错的那几件事：
  - 请求有没有真的"打"进输入框
  - 换行有没有被压平（否则一句请求会拆成好几条发出去）
  - 能不能从一堆历史消息里正确截出本次回答
  - 对方还在打字时会不会误判为已完成
  - 请求正文里自带的那次哨兵会不会导致提前判定完成
  - 超时能不能正常报错
"""

from __future__ import annotations

import os
import re
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm.link import AgentLink, Layout, LinkTimeout  # noqa: E402

W, H = 1280, 720
INPUT_XY = (640, 660)
INSTRUCTION = "At the end, output exactly one line: {done}"
# 哨兵预算按环境可配；CI 比本机慢约 3×，工作流里设 Q05_LINK_SIM_TIMEOUT=30。
try:
    DEFAULT_TIMEOUT = float(os.environ.get("Q05_LINK_SIM_TIMEOUT", "12"))
except ValueError:
    print("警告：Q05_LINK_SIM_TIMEOUT 不是数字，回退 12s", file=sys.stderr)
    DEFAULT_TIMEOUT = 12.0


class FakeKVM:
    """只实现 AgentLink 用到的那些方法。"""

    def __init__(self, screen: "FakeScreen") -> None:
        self.screen = screen
        self.input_text = ""
        self.selected = False

    def click(self, x: int, y: int) -> None:
        self.screen.focused = True

    def combo(self, combo: str) -> None:
        c = combo.lower()
        if c == "ctrl+a":
            self.selected = True
        elif c == "delete":
            if self.selected:
                self.input_text = ""
                self.selected = False
        elif c == "enter":
            self.screen.submit(self.input_text)
            self.input_text = ""

    def type_text(self, text: str, interval: float = 0.01) -> int:
        self.input_text += text
        return len(text)

    def ensure_caps_off(self) -> bool:
        return False

    def status(self) -> dict:
        return {"caps_lock": False, "mcu_ready": True}


class FakeScreen:
    """把状态画成一张图，让真 OCR 去读它。"""

    def __init__(self, reply_parts: list[str], delay_frames: int = 2) -> None:
        self.lines: list[str] = ["WorkBuddy ready."]
        self.focused = False
        self.pending_tag: int | None = None
        self.reply_parts = reply_parts
        self.queue: list[str] = []
        self.frames_since_submit = 0
        self.delay_frames = delay_frames
        self.kvm: FakeKVM | None = None
        self.real_width = W
        self.real_height = H

    def submit(self, text: str) -> None:
        if not text.strip():
            return
        m = re.search(r"KVMREQ(\d+)", text)
        self.pending_tag = int(m.group(1)) if m else None
        self.lines.append("User: " + self._ascii(text))
        self.queue = list(self.reply_parts)   # 每轮都重播一遍，方便测多轮
        self.frames_since_submit = 0

    @staticmethod
    def _ascii(s: str) -> str:
        # cv2 只能画 ASCII，非 ASCII 会变成方块噪点，OCR 读它没意义
        return "".join(ch if 32 <= ord(ch) < 127 else " " for ch in s).strip()

    def grab(self) -> np.ndarray:
        if self.pending_tag is not None:
            self.frames_since_submit += 1
            if self.queue:
                consumed = len(self.reply_parts) - len(self.queue)
                if self.frames_since_submit >= self.delay_frames * (consumed + 1):
                    part = self.queue.pop(0).format(tag=self.pending_tag)
                    self.lines.append("Bot: " + self._ascii(part))
                    if not self.queue:
                        self.pending_tag = None

        img = np.full((H, W, 3), 255, np.uint8)
        y = 40
        for line in self.lines[-14:]:
            cv2.putText(img, line[:95], (24, y), cv2.FONT_HERSHEY_SIMPLEX,
                        0.62, (0, 0, 0), 2, cv2.LINE_AA)
            y += 34
        cv2.rectangle(img, (24, 630), (1256, 690), (180, 180, 180), 2)
        cv2.putText(
            img,
            self._ascii(self.kvm.input_text)[-80:] if self.kvm else "",
            (36, 672), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1, cv2.LINE_AA,
        )
        return img


def _link(screen: FakeScreen, timeout: float = DEFAULT_TIMEOUT) -> AgentLink:
    kvm = FakeKVM(screen)
    screen.kvm = kvm
    return AgentLink(
        kvm, screen, Layout(input_xy=INPUT_XY),
        poll_interval=0.15, settle_frames=2, default_timeout=timeout,
        shot_dir="/tmp/q05_fail", instruction=INSTRUCTION,
    )


def run_case(name: str, parts: list[str], expect_in: str,
             timeout: float = DEFAULT_TIMEOUT) -> bool:
    screen = FakeScreen(parts)
    link = _link(screen, timeout)
    t0 = time.time()
    try:
        answer = link.ask("summarize the Q3 report")
    except LinkTimeout as e:
        print(f"  FAIL {name}: 超时 {e}")
        return False
    dt = time.time() - t0
    ok = expect_in in answer and "KVMDONE" not in answer
    print(f"  {'ok  ' if ok else 'FAIL'} {name}  ({dt:.1f}s)  -> {answer!r}")
    return ok


def main() -> int:
    print("文本通道端到端仿真（真 OCR）")
    results: list[bool] = []

    # 1. 正常一问一答
    results.append(run_case(
        "基本问答",
        ["Revenue up 12 percent. Costs down 3 percent.", "KVMDONE{tag}"],
        "Revenue up 12",
    ))

    # 2. 分多段输出（模拟流式）：必须等全部到齐 + 两帧稳定才返回
    results.append(run_case(
        "流式分段输出",
        ["Revenue up 12", "percent. Costs down 3", "KVMDONE{tag}"],
        "Costs down 3",
    ))

    # 3. 换行压平：请求里有换行，不能拆成多条消息
    screen = FakeScreen(["ok", "KVMDONE{tag}"])
    link = _link(screen)
    link.ask("line one\nline two\nline three")
    sent = [l for l in screen.lines if l.startswith("User:")]
    flat = len(sent) == 1 and "line one line two line three" in sent[0]
    print(f"  {'ok  ' if flat else 'FAIL'} 换行压平  消息数={len(sent)}")
    results.append(flat)

    # 4. 多轮隔离：第二问不能把第一问的回答当成本次结果
    screen = FakeScreen(["ANSWER_OLD {tag}", "ANSWER_NEW {tag}", "KVMDONE{tag}"])
    link = _link(screen)
    a1 = link.ask("first question")
    a2 = link.ask("second question")
    # 用编号区分轮次：第二问的答案里只能出现 tag=2 的内容，不能混进上一轮的
    ok4 = (
        "ANSWER_OLD 1" in a1 and "ANSWER_NEW 1" in a1
        and "ANSWER_OLD 2" in a2 and "ANSWER_NEW 2" in a2
        and "KVMDONE" not in a2
    )
    print(f"  {'ok  ' if ok4 else 'FAIL'} 多轮隔离  a1={a1!r} a2={a2!r}")
    results.append(ok4)

    # 5. 请求正文自带哨兵：对方还没回答时，不能因为"看到自己的请求"就判定完成
    screen = FakeScreen(["LATE_ANSWER {tag}", "KVMDONE{tag}"], delay_frames=6)
    link = _link(screen, timeout=max(20.0, DEFAULT_TIMEOUT))
    a5 = link.ask("what is 2 plus 2")
    ok5 = "LATE_ANSWER" in a5
    print(f"  {'ok  ' if ok5 else 'FAIL'} 自带哨兵不误判  -> {a5!r}")
    results.append(ok5)

    # 6. 对方永不回答 -> 必须超时而不是挂死
    screen = FakeScreen([], delay_frames=9999)
    link = _link(screen, timeout=1.0)  # 故意 1s：测超时，不跟 env
    try:
        link.ask("never answered")
        print("  FAIL 超时处理  竟然返回了")
        results.append(False)
    except LinkTimeout:
        print("  ok   超时处理  按预期抛 LinkTimeout")
        results.append(True)

    print()
    if all(results):
        print("✅ 全部通过")
        return 0
    print(f"❌ {results.count(False)} 项失败")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
