"""Agent 工具的风险策略、审批协议与审计（纯标准库，不 import 硬件）。

`tools.py` 只做胶水：查 `POLICIES` 决定风险、查 `HANDLERS` 执行、用本模块
的审计/审批接口把关。这里不依赖 pyobjc / OpenCV，方便离线测试。
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sys
import time
from dataclasses import dataclass
from enum import Enum
from typing import Any, MutableMapping, Protocol


class Risk(str, Enum):
    READ = "read"
    INPUT = "input"
    DANGEROUS = "dangerous"


@dataclass(frozen=True)
class ToolPolicy:
    name: str
    risk: Risk
    redact: tuple[str, ...] = ()     # 审计/审批预览里要脱敏的参数字段


# 16 个工具与 tool_specs() 一一对应。scroll 归 input 是业主裁决。
POLICIES: dict[str, ToolPolicy] = {
    # read（7）：只读/等待，自动放行但仍审计
    "screenshot": ToolPolicy("screenshot", Risk.READ),
    "status": ToolPolicy("status", Risk.READ),
    "read_text": ToolPolicy("read_text", Risk.READ),
    "find_text": ToolPolicy("find_text", Risk.READ, ("text",)),
    "wait_text": ToolPolicy("wait_text", Risk.READ, ("text",)),
    "assert_text": ToolPolicy("assert_text", Risk.READ, ("text",)),
    "wait": ToolPolicy("wait", Risk.READ),
    # input（2）：只改指针/视口，不产生点击语义
    "move": ToolPolicy("move", Risk.INPUT),
    "scroll": ToolPolicy("scroll", Risk.INPUT),
    # dangerous（7）：不可逆/可执行任意操作，必须 approval
    "click": ToolPolicy("click", Risk.DANGEROUS),
    "double_click": ToolPolicy("double_click", Risk.DANGEROUS),
    "right_click": ToolPolicy("right_click", Risk.DANGEROUS),
    "drag": ToolPolicy("drag", Risk.DANGEROUS),
    "click_text": ToolPolicy("click_text", Risk.DANGEROUS, ("text", "verify")),
    "type_text": ToolPolicy("type_text", Risk.DANGEROUS, ("text",)),
    "key": ToolPolicy("key", Risk.DANGEROUS),
}


# 进程级随机 salt：只用于同一次运行内的 hash 关联，不落盘。
_SALT = secrets.token_bytes(16)


def _redact_value(value: Any) -> dict[str, Any]:
    text = str(value)
    digest = hashlib.sha256(_SALT + text.encode("utf-8")).hexdigest()[:8]
    return {"len": len(text), "h": digest}


def redact_args(tool: str, args: dict[str, Any]) -> dict[str, Any]:
    """按 POLICIES 的 redact 字段替换成 {len, h}；其它参数原样保留。"""
    policy = POLICIES.get(tool)
    fields = set(policy.redact) if policy else set()
    out: dict[str, Any] = {}
    for key, value in args.items():
        out[key] = _redact_value(value) if key in fields else value
    return out


def redact_result(result: dict[str, Any]) -> dict[str, Any]:
    """屏幕文本只留长度与哈希。"""
    if not isinstance(result, dict):
        return result
    out = dict(result)
    for key in ("text", "found"):
        if isinstance(out.get(key), str):
            out[key] = _redact_value(out[key])
    return out


def canonical_digest(args: dict[str, Any]) -> str:
    """参数规范化后的 sha256 前 16 位，用于把授权绑定到精确参数。"""
    raw = json.dumps(args, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class ApprovalRequest:
    call_id: str
    tool: str
    risk: Risk
    args_digest: str
    args_preview: dict[str, Any]
    expires_at: float
    hint: str


class Decision(str, Enum):
    APPROVE = "approve"
    DENY = "deny"
    TIMEOUT = "timeout"


class ApprovalProvider(Protocol):
    def request(self, req: ApprovalRequest) -> Decision: ...


class NonInteractiveApprover:
    """无 TTY / Q05_NONINTERACTIVE=1：危险操作恒拒绝。"""

    last_reason = "non_interactive"

    def request(self, req: ApprovalRequest) -> Decision:
        return Decision.DENY


class TTYApprover:
    """终端 y/N 审批；EOF/超时/其它输入都拒绝。"""

    def __init__(self, timeout: float = 120.0) -> None:
        self.timeout = timeout
        self.last_reason = "denied"

    def request(self, req: ApprovalRequest) -> Decision:
        self.last_reason = "denied"
        if not sys.stdin.isatty():
            self.last_reason = "non_interactive"
            return Decision.DENY
        preview = json.dumps(req.args_preview, ensure_ascii=False)
        print(f"\n[审批] {req.risk.value} 工具 {req.tool}  {req.hint}\n"
              f"       参数: {preview}\n"
              f"       call_id={req.call_id}  {self.timeout:.0f}s 内有效，"
              f"执行？[y/N] ", end="", flush=True)
        try:
            import select
            ready, _, _ = select.select([sys.stdin], [], [], self.timeout)
            if not ready:
                self.last_reason = "timeout"
                print("\n[审批] 超时，已拒绝", flush=True)
                return Decision.TIMEOUT
            answer = sys.stdin.readline()
        except (OSError, ValueError):
            self.last_reason = "timeout"
            return Decision.TIMEOUT
        if not answer:
            print("\n[审批] EOF，已拒绝", flush=True)
            return Decision.DENY
        if answer.strip().lower() in ("y", "yes"):
            self.last_reason = "approved"
            return Decision.APPROVE
        print("[审批] 已拒绝", flush=True)
        return Decision.DENY


def default_approver() -> ApprovalProvider:
    """显式 provider 由 Toolkit 参数决定；这里只处理默认优先级。"""
    if os.environ.get("Q05_NONINTERACTIVE") == "1" or not sys.stdin.isatty():
        return NonInteractiveApprover()
    return TTYApprover()


def consume_grant(grants: MutableMapping[tuple[str, str], float],
                  tool: str, digest: str, now: float | None = None) -> bool:
    """消费一个 (tool, args_digest) 授权；过期或不存在返回 False。

    无论是否过期都删除记录——保证单次使用。
    """
    key = (tool, digest)
    expires = grants.pop(key, None)
    if expires is None:
        return False
    return (time.monotonic() if now is None else now) < expires


class AuditError(RuntimeError):
    pass


class AuditLog:
    """JSONL 审计：目录 0700、文件 0600、每条 flush + fsync。"""

    def __init__(self, path: str | None = None) -> None:
        self.path = path or os.environ.get(
            "Q05_AUDIT_LOG", "./logs/agent-audit.jsonl")

    def write(self, record: dict[str, Any]) -> None:
        line = json.dumps(record, ensure_ascii=False,
                          separators=(",", ":")) + "\n"
        try:
            directory = os.path.dirname(self.path) or "."
            os.makedirs(directory, mode=0o700, exist_ok=True)
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND,
                         0o600)
            try:
                os.write(fd, line.encode("utf-8"))
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError as exc:
            raise AuditError(f"{self.path}: {exc}") from exc


def iso_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")
