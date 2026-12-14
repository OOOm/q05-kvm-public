"""
Agent 工具层：把 KVM 的底层能力包装成 LLM 可直接调用的工具。

设计要点
--------
1. **坐标空间**：模型看到的是截图。为了让 token 别太贵，截图默认缩到
   1280 宽再发给模型，但 click 收到的是"模型看到的图"里的坐标，
   这里会自动换算回原生分辨率。截图返回值里带 `scale`，方便排查。
2. **每步都截图**：动作类工具默认在执行后附一张新截图，
   模型不需要额外调 screenshot 就能看到结果。
3. **失败要响**：不支持的字符、打不开的设备一律抛异常，
   不静默降级——agent 最怕"以为做成了其实没做"。
"""

from __future__ import annotations

import base64
import os
import sys
import time
import uuid
from dataclasses import dataclass
from typing import Any

from . import vision
from .device import KVM, KVMError
from .policy import (
    ApprovalProvider,
    ApprovalRequest,
    AuditError,
    AuditLog,
    Decision,
    POLICIES,
    Risk,
    canonical_digest,
    consume_grant,
    default_approver,
    iso_now,
    redact_args,
    redact_result,
)
from .screen import Screen, ScreenError


class UnknownTool(ValueError):
    """工具名不在显式 allowlist 里。"""


@dataclass
class Shot:
    path: str
    width: int
    height: int
    scale: float  # 模型看到的图 / 原生图

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "width": self.width,
            "height": self.height,
            "scale": round(self.scale, 4),
        }

    def to_data_url(self) -> str:
        with open(self.path, "rb") as fh:
            b64 = base64.b64encode(fh.read()).decode()
        return f"data:image/png;base64,{b64}"


class Toolkit:
    """一个绑定了设备与画面的工具集。"""

    def __init__(
        self,
        kvm: KVM,
        screen: Screen,
        outdir: str = "./shots",
        max_width: int = 1280,
        auto_screenshot: bool = True,
        approver: ApprovalProvider | None = None,
        audit: AuditLog | None = None,
        approval_timeout: float = 120.0,
    ) -> None:
        self.kvm = kvm
        self.screen = screen
        self.outdir = outdir
        self.max_width = max_width
        self.auto_screenshot = auto_screenshot
        self._scale = 1.0
        self._seq = 0
        self._watcher: vision.Watcher | None = None
        self.approver = approver or default_approver()
        self.audit = audit or AuditLog()
        self.approval_timeout = approval_timeout
        self.step = 0                 # run_agent 每步更新，写进审计
        self.run_id = uuid.uuid4().hex
        # 显式预授权钩子：生产路径批准后写入并立即消费（单次）；
        # 顶部 consume_grant 分支供未来的显式预授权接口使用。
        self._grants: dict[tuple[str, str], float] = {}
        os.makedirs(outdir, exist_ok=True)

    # ------------------------------------------------------------ 截图
    def screenshot(self, max_width: int | None = None) -> Shot:
        native_w = self.screen.real_width
        native_h = self.screen.real_height
        target = max_width or self.max_width
        scale = min(1.0, target / native_w) if native_w else 1.0
        self._seq += 1
        path = os.path.join(self.outdir, f"shot_{self._seq:04d}.png")
        data = self.screen.grab_png(scale=scale)
        with open(path, "wb") as fh:
            fh.write(data)
        self._scale = scale
        return Shot(
            path=path,
            width=int(round(native_w * scale)),
            height=int(round(native_h * scale)),
            scale=scale,
        )

    # ------------------------------------------------------ 基于文字的精确操作
    @property
    def watcher(self) -> vision.Watcher:
        if self._watcher is None:
            self._watcher = vision.Watcher(self.screen)
        return self._watcher

    def read_text(self, region: tuple[int, int, int, int] | None = None) -> dict[str, Any]:
        """把当前画面读成文字（只读，不动手）。"""
        frame = self.screen.grab()
        items = vision.locate_all(frame, region)
        out = "\n".join(t for t, _ in items)
        return {"ok": True, "text": out, "lines": len(items)}

    def find_text(self, text: str, region: tuple[int, int, int, int] | None = None) -> dict[str, Any]:
        """找一段文字在屏幕上的像素位置。找不到就是找不到，不猜。"""
        box = vision.locate(self.screen.grab(), text, region)
        if box is None:
            return {"ok": False, "error": f"画面里没有 {text!r}"}
        return {"ok": True, "box": [box.x0, box.y0, box.x1, box.y1], "center": list(box.center)}

    def wait_text(self, text: str, timeout: float = 20.0,
                  region: tuple[int, int, int, int] | None = None) -> dict[str, Any]:
        """等某段文字出现（加载完成、提示弹出）。"""
        try:
            box = self.watcher.wait_text(text, region, timeout)
        except TimeoutError as e:
            return {"ok": False, "error": str(e), **self._after()}
        return {"ok": True, "center": list(box.center), **self._after()}

    def click_text(self, text: str, verify: str | None = None,
                   timeout: float = 15.0, button: int = 1) -> dict[str, Any]:
        """找到文字 → 点它的中心 → 可选验证结果。

        比"让模型看截图估坐标再 click(x,y)"可靠得多：坐标来自 OCR 的真实
        文字框，不是模型的估计。
        """
        try:
            box = self.watcher.click_text(text, self.kvm, timeout=timeout,
                                          button=button, verify=verify)
        except TimeoutError as e:
            return {"ok": False, "error": str(e), **self._after()}
        return {"ok": True, "clicked_at": list(box.center),
                "verified": bool(verify), **self._after()}

    def assert_text(self, text: str, timeout: float = 5.0) -> dict[str, Any]:
        """断言画面里应当出现某段文字。让 agent 有"验证"这个原语。"""
        try:
            self.watcher.wait_text(text, timeout=timeout)
            return {"ok": True, "found": text}
        except TimeoutError:
            return {"ok": False, "error": f"断言失败：没有看到 {text!r}", **self._after()}

    # ------------------------------------------------------------ 坐标换算
    def _pt(self, x: float, y: float) -> tuple[int, int]:
        s = self._scale if self._scale > 0 else 1.0
        return int(round(x / s)), int(round(y / s))

    def _after(self) -> dict[str, Any]:
        if not self.auto_screenshot:
            return {}
        time.sleep(0.12)  # 让画面有时间更新
        return {"shot": self.screenshot().to_dict()}

    # ------------------------------------------------------------ 动作
    def click(self, x: float, y: float, count: int = 1) -> dict[str, Any]:
        px, py = self._pt(x, y)
        self.kvm.click(px, py, count=count)
        return {"ok": True, "clicked_at_native": [px, py], **self._after()}

    def right_click(self, x: float, y: float) -> dict[str, Any]:
        px, py = self._pt(x, y)
        self.kvm.right_click(px, py)
        return {"ok": True, "clicked_at_native": [px, py], **self._after()}

    def double_click(self, x: float, y: float) -> dict[str, Any]:
        px, py = self._pt(x, y)
        self.kvm.double_click(px, py)
        return {"ok": True, "clicked_at_native": [px, py], **self._after()}

    def drag(
        self, x1: float, y1: float, x2: float, y2: float
    ) -> dict[str, Any]:
        a = self._pt(x1, y1)
        b = self._pt(x2, y2)
        self.kvm.drag(*a, *b)
        return {"ok": True, "from": list(a), "to": list(b), **self._after()}

    def type_text(self, text: str, interval: float = 0.012) -> dict[str, Any]:
        self.kvm.ensure_caps_off()
        n = self.kvm.type_text(text, interval=interval)
        return {"ok": True, "chars": n, **self._after()}

    def key(self, combo: str) -> dict[str, Any]:
        self.kvm.combo(combo)
        return {"ok": True, "combo": combo, **self._after()}

    def scroll(self, amount: int) -> dict[str, Any]:
        self.kvm.scroll(amount)
        return {"ok": True, "amount": amount, **self._after()}

    def move(self, x: float, y: float) -> dict[str, Any]:
        px, py = self._pt(x, y)
        self.kvm.move(px, py)
        return {"ok": True, "at_native": [px, py]}

    def status(self) -> dict[str, Any]:
        st = self.kvm.status()
        return st or {"ok": False, "reason": "设备无响应"}

    def wait(self, seconds: float) -> dict[str, Any]:
        time.sleep(max(0.0, min(30.0, seconds)))
        return {"ok": True, "waited": seconds, **self._after()}

    # ------------------------------------------------------------ 分发
    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """查显式注册表执行工具；危险工具先审批、全程审计。"""
        handler = HANDLERS.get(name)
        policy = POLICIES.get(name)
        if handler is None or policy is None:
            raise UnknownTool(f"未知工具: {name}")

        args = dict(args or {})
        call_id = uuid.uuid4().hex
        digest = canonical_digest(args)
        now = time.monotonic()
        approval = "not_required"
        latency_ms: float | None = None
        expires_at: float | None = None

        if policy.risk is Risk.DANGEROUS:
            # 预授权 grant：当前生产不会留下跨调用状态，分支保留给
            # 显式预授权接口；A9 直接构造该状态验证 TTL/消费语义。
            if consume_grant(self._grants, name, digest, now):
                approval = "grant"
            else:
                request = ApprovalRequest(
                    call_id=call_id,
                    tool=name,
                    risk=policy.risk,
                    args_digest=digest,
                    args_preview=redact_args(name, args),
                    expires_at=now + self.approval_timeout,
                    hint=_approval_hint(name, args),
                )
                started = time.monotonic()
                decision = self.approver.request(request)
                latency_ms = (time.monotonic() - started) * 1000.0
                if decision is not Decision.APPROVE:
                    reason = "timeout" if decision is Decision.TIMEOUT else (
                        "non_interactive"
                        if _approver_reason(self.approver)
                        == "non_interactive" else "denied")
                    # 拒绝也要留证：记录意图与 approval outcome，但没有 post
                    # （动作从未执行）。审计写失败不改变“拒绝”结论。
                    try:
                        self._audit_pre(call_id, name, policy, args, digest,
                                        f"denied:{reason}", latency_ms, None)
                    except AuditError as exc:
                        print(f"[审计] 拒绝记录写入失败: {exc}",
                              file=sys.stderr)
                    return {
                        "ok": False,
                        "error": "approval_denied",
                        "tool": name,
                        "risk": policy.risk.value,
                        "reason": reason,
                        "message": ("危险操作未获人工批准，未执行。不要用相同参数"
                                    "重试；请先向用户说明需要人工确认，或改用"
                                    "只读工具确认当前界面。"),
                        "call_id": call_id,
                    }
                approval = "approved"
                expires_at = request.expires_at
                # 授权绑定 (tool, args_digest)，记录后立即消费：只生效一次。
                self._grants[(name, digest)] = request.expires_at
                consume_grant(self._grants, name, digest, now)

        try:
            self._audit_pre(call_id, name, policy, args, digest,
                            approval, latency_ms, expires_at)
        except AuditError as exc:
            if policy.risk is Risk.DANGEROUS:
                # fail-closed：没有证据链的危险操作不执行。
                return {"ok": False, "error": "audit_unavailable",
                        "tool": name, "call_id": call_id, "detail": str(exc)}
            print(f"[审计] 写入失败，已降级: {exc}", file=sys.stderr)

        started = time.monotonic()
        try:
            result = handler(self, **args)
        except BaseException as exc:
            self._audit_post(call_id, (time.monotonic() - started) * 1000.0,
                             False, None, f"{type(exc).__name__}: {exc}")
            raise
        duration_ms = (time.monotonic() - started) * 1000.0
        ok = bool(result.get("ok", True)) if isinstance(result, dict) else True
        self._audit_post(call_id, duration_ms, ok, result, None)
        return result

    # ------------------------------------------------------------ 审计
    def _audit_pre(self, call_id, name, policy, args, digest,
                   approval, latency_ms, expires_at) -> None:
        self.audit.write({
            "ts": iso_now(),
            "phase": "pre",
            "run_id": self.run_id,
            "step": self.step,
            "call_id": call_id,
            "tool": name,
            "risk": policy.risk.value,
            "args": redact_args(name, args),
            "args_digest": digest,
            "approval": approval,
            "approval_latency_ms": round(latency_ms, 1)
            if latency_ms is not None else None,
            "expires_at": expires_at,
        })

    def _audit_post(self, call_id, duration_ms, ok, result, error) -> None:
        payload = result.to_dict() if hasattr(result, "to_dict") else result
        try:
            self.audit.write({
                "ts": iso_now(),
                "phase": "post",
                "call_id": call_id,
                "duration_ms": round(duration_ms, 1),
                "ok": ok,
                "result": redact_result(payload) if isinstance(payload, dict)
                else payload,
                "error": error,
            })
        except AuditError as exc:
            # 动作已经发生，不能回滚；但必须告警。
            print(f"[审计] post 写入失败: {exc}", file=sys.stderr)


def _approver_reason(approver) -> str:
    """provider 的自报拒绝原因；没有就按普通 denied 处理。"""
    return getattr(approver, "last_reason", "")


def _approval_hint(name: str, args: dict[str, Any]) -> str:
    if name in ("click", "double_click", "right_click"):
        return f"在 ({args.get('x')}, {args.get('y')}) 执行 {name}"
    if name == "drag":
        return (f"从 ({args.get('x1')}, {args.get('y1')}) 拖到 "
                f"({args.get('x2')}, {args.get('y2')})")
    if name == "type_text":
        return f"输入 {len(str(args.get('text', '')))} 个字符（内容已脱敏）"
    if name == "key":
        return f"按组合键 {args.get('combo')!r}"
    if name == "click_text":
        return "点击屏幕上的一段文字（内容已脱敏）"
    return name


HANDLERS = {
    "screenshot": Toolkit.screenshot,
    "status": Toolkit.status,
    "read_text": Toolkit.read_text,
    "find_text": Toolkit.find_text,
    "wait_text": Toolkit.wait_text,
    "assert_text": Toolkit.assert_text,
    "wait": Toolkit.wait,
    "move": Toolkit.move,
    "scroll": Toolkit.scroll,
    "click": Toolkit.click,
    "double_click": Toolkit.double_click,
    "right_click": Toolkit.right_click,
    "drag": Toolkit.drag,
    "click_text": Toolkit.click_text,
    "type_text": Toolkit.type_text,
    "key": Toolkit.key,
}


# ---------------------------------------------------------------- JSON Schema
def tool_specs() -> list[dict[str, Any]]:
    """OpenAI / DeepSeek 兼容的 function-calling 定义。"""
    def f(name: str, desc: str, props: dict, required: list[str]) -> dict:
        return {
            "type": "function",
            "function": {
                "name": name,
                "description": desc,
                "parameters": {
                    "type": "object",
                    "properties": props,
                    "required": required,
                },
            },
        }

    xy = {
        "x": {"type": "number", "description": "截图坐标系里的 x（左上角为 0）"},
        "y": {"type": "number", "description": "截图坐标系里的 y"},
    }

    return [
        f("screenshot", "抓一张被控机当前画面。所有坐标都基于这张图的尺寸。",
          {}, []),
        f("click", "在指定位置点击左键。", {**xy}, ["x", "y"]),
        f("double_click", "双击。", {**xy}, ["x", "y"]),
        f("right_click", "右键点击（常用于打开上下文菜单）。", {**xy}, ["x", "y"]),
        f("move", "只移动鼠标不点击（用于悬停展开菜单）。", {**xy}, ["x", "y"]),
        f("drag", "按住左键从起点拖到终点（框选、拖文件、拖滚动条）。",
          {
              "x1": {"type": "number"}, "y1": {"type": "number"},
              "x2": {"type": "number"}, "y2": {"type": "number"},
          }, ["x1", "y1", "x2", "y2"]),
        f("type_text", "输入一段文本（仅 US 布局 ASCII，不支持中文）。",
          {"text": {"type": "string"},
           "interval": {"type": "number", "description": "字符间隔秒，默认 0.012"}},
          ["text"]),
        f("key", "按组合键，如 'enter' / 'tab' / 'ctrl+c' / 'alt+f4' / 'win+r' / 'ctrl+alt+delete'。",
          {"combo": {"type": "string"}}, ["combo"]),
        f("scroll", "滚动滚轮，正数向上，负数向下。",
          {"amount": {"type": "integer"}}, ["amount"]),
        f("status", "查询被控机键盘指示灯与 KVM 的 USB 连接状态。", {}, []),
        f("wait", "等待若干秒（等加载、等动画结束）。",
          {"seconds": {"type": "number"}}, ["seconds"]),
        f("read_text", "把当前画面读成文字（只读，不点任何东西）。",
          {"region": {"type": "array", "items": {"type": "number"},
                      "description": "可选 [x,y,w,h]，只看这一块会快很多"}}, []),
        f("find_text", "找一段文字在屏幕上出现的位置，返回像素坐标。",
          {"text": {"type": "string"},
           "region": {"type": "array", "items": {"type": "number"}}}, ["text"]),
        f("wait_text", "等某段文字出现（加载完成、弹窗、报错）。",
          {"text": {"type": "string"}, "timeout": {"type": "number"}}, ["text"]),
        f("click_text", "找到这段文字并点它的中心；可指定 verify 验证点击后的结果。"
                        "**优先用这个，而不是估算坐标再 click。**",
          {"text": {"type": "string"},
           "verify": {"type": "string", "description": "点击后应当出现的文字"},
           "timeout": {"type": "number"}, "button": {"type": "integer"}}, ["text"]),
        f("assert_text", "断言画面里出现了某段文字；没出现就返回失败。",
          {"text": {"type": "string"}, "timeout": {"type": "number"}}, ["text"]),
    ]


# ---------------------------------------------------------------- 注册表一致性
# 导入即断言：POLICIES / HANDLERS / tool_specs 必须一一对应，防止未来加工具
# 只改一处就静默降级或出现"有 spec 没实现"。
_SPEC_NAMES = {spec["function"]["name"] for spec in tool_specs()}
if not (_SPEC_NAMES == set(POLICIES) == set(HANDLERS)):
    raise RuntimeError(
        "tool 注册表不一致: "
        f"spec-only={sorted(_SPEC_NAMES - set(HANDLERS))} "
        f"handler-only={sorted(set(HANDLERS) - _SPEC_NAMES)} "
        f"policy-only={sorted(set(POLICIES) - _SPEC_NAMES)}")
