#!/usr/bin/env python3
"""A2 安全矩阵：工具注册表、风险分级、审批、审计（#9 / Q05-09）。

全离线：FakeKVM + FakeScreen + 假 ApprovalProvider，不连真设备。

    python tests/test_tool_policy.py
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import policy as P  # noqa: E402
from q05kvm.tools import (  # noqa: E402
    HANDLERS,
    Shot,
    Toolkit,
    UnknownTool,
    tool_specs,
)

results: list[bool] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


class FakeKVM:
    def __init__(self) -> None:
        self.clicks: list[tuple] = []
        self.moves: list[tuple] = []
        self.scrolls: list[int] = []
        self.typed: list[str] = []
        self.keys: list[str] = []

    def click(self, x, y, count=1):
        self.clicks.append((x, y, count))

    def double_click(self, x, y):
        self.clicks.append((x, y, 2))

    def right_click(self, x, y):
        self.clicks.append((x, y, "right"))

    def drag(self, *xy):
        self.clicks.append(("drag", xy))

    def click_text(self, text, verify=None, timeout=15.0, button=1):
        self.clicks.append(("text", text))

    def move(self, x, y):
        self.moves.append((x, y))

    def scroll(self, amount):
        self.scrolls.append(amount)

    def type_text(self, text, interval=0.012):
        self.typed.append(text)
        return len(text)

    def ensure_caps_off(self):
        return False

    def combo(self, combo):
        self.keys.append(combo)

    def status(self):
        return {"ok": True, "caps_lock": False}


class FakeScreen:
    real_width = 1920
    real_height = 1080

    def grab_png(self, scale: float = 1.0) -> bytes:
        return b"fake-png"


class FakeApprover:
    last_reason = "denied"

    def __init__(self, decisions) -> None:
        self.decisions = list(decisions)
        self.requests: list[P.ApprovalRequest] = []

    def request(self, req):
        self.requests.append(req)
        return self.decisions.pop(0) if self.decisions else P.Decision.DENY


def catch(fn) -> BaseException | None:
    try:
        fn()
    except BaseException as exc:  # noqa: BLE001
        return exc
    return None


def audit_rows(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def make_kit(base: str, name: str, approver=None, audit=None) -> Toolkit:
    tmp = os.path.join(base, name)
    os.makedirs(tmp, exist_ok=True)
    return Toolkit(
        FakeKVM(), FakeScreen(),
        outdir=os.path.join(tmp, "shots"),
        auto_screenshot=False,
        approver=approver,
        audit=audit or P.AuditLog(os.path.join(tmp, "audit.jsonl")),
    )


def main() -> int:
    print("工具策略 / 审批 / 审计")
    base = tempfile.mkdtemp(prefix="q05-policy-")
    try:
        # A1 三张注册表一致，各 16 个。
        spec_names = {s["function"]["name"] for s in tool_specs()}
        check("A1 注册表一致",
              spec_names == set(P.POLICIES) == set(HANDLERS)
              and len(spec_names) == 16
              and len(P.POLICIES) == 16 and len(HANDLERS) == 16,
              f"spec={len(spec_names)} policy={len(P.POLICIES)} "
              f"handler={len(HANDLERS)}")

        # A2 未登记工具拒绝。
        kit = make_kit(base, "a2")
        exc = catch(lambda: kit.call("screenshot_evil", {}))
        check("A2 未登记工具 UnknownTool", isinstance(exc, UnknownTool),
              type(exc).__name__)

        # A3 反射面消失：动态属性、dunder、公开属性、私有方法都不能执行。
        kit = make_kit(base, "a3")
        kit.evil = lambda: {"ok": True}
        bad = ["evil", "__init__", "kvm", "_pt"]
        got = [type(catch(lambda n=n: kit.call(n, {}))).__name__ for n in bad]
        check("A3 反射面消失", got == ["UnknownTool"] * 4, str(got))

        # A4 无 provider + 非交互 → dangerous 直接拒绝，handler 不执行。
        old = os.environ.get("Q05_NONINTERACTIVE")
        os.environ["Q05_NONINTERACTIVE"] = "1"
        try:
            kit = make_kit(base, "a4")
            kvm = kit.kvm
            r = kit.call("click", {"x": 10, "y": 20})
            check("A4 非交互拒绝 dangerous",
                  r.get("error") == "approval_denied"
                  and r.get("reason") == "non_interactive" and not kvm.clicks,
                  str(r))
        finally:
            if old is None:
                os.environ.pop("Q05_NONINTERACTIVE", None)
            else:
                os.environ["Q05_NONINTERACTIVE"] = old

        # A5 批准后真的执行。
        appr = FakeApprover([P.Decision.APPROVE])
        kit = make_kit(base, "a5", approver=appr)
        r = kit.call("click", {"x": 1, "y": 2})
        check("A5 批准后执行", r.get("ok") is True
              and kit.kvm.clicks == [(1, 2, 1)], str(r))

        # A6 明确拒绝：不执行 + 错误码 + 提示不要重试。
        appr = FakeApprover([P.Decision.DENY])
        kit = make_kit(base, "a6", approver=appr)
        r = kit.call("type_text", {"text": "CANARY"})
        check("A6 DENY 不执行",
              r.get("error") == "approval_denied" and r.get("reason") == "denied"
              and "不要用相同参数" in r.get("message", "")
              and not kit.kvm.typed, str(r))

        # A7 超时。
        appr = FakeApprover([P.Decision.TIMEOUT])
        kit = make_kit(base, "a7", approver=appr)
        r = kit.call("click", {"x": 1, "y": 2})
        check("A7 TIMEOUT", r.get("reason") == "timeout" and not kit.kvm.clicks,
              str(r))

        # A8 授权绑定精确参数：换坐标必须重新审批。
        appr = FakeApprover([P.Decision.APPROVE, P.Decision.DENY])
        kit = make_kit(base, "a8", approver=appr)
        r1 = kit.call("click", {"x": 1, "y": 2})
        r2 = kit.call("click", {"x": 3, "y": 4})
        check("A8 参数绑定",
              r1.get("ok") is True and r2.get("error") == "approval_denied"
              and len(appr.requests) == 2 and len(kit.kvm.clicks) == 1,
              f"requests={len(appr.requests)} clicks={len(kit.kvm.clicks)}")

        # A9 TTL 过期：预置过期 grant → 必须重新审批。
        appr = FakeApprover([P.Decision.APPROVE])
        kit = make_kit(base, "a9", approver=appr)
        digest = P.canonical_digest({"x": 1, "y": 2})
        kit._grants[("click", digest)] = time.monotonic() - 1.0
        r = kit.call("click", {"x": 1, "y": 2})
        check("A9 TTL 过期重新审批",
              len(appr.requests) == 1 and r.get("ok") is True
              and ("click", digest) not in kit._grants, str(r))

        # A10 单次消费：同参数连续两次 → 审批两次。
        appr = FakeApprover([P.Decision.APPROVE, P.Decision.APPROVE])
        kit = make_kit(base, "a10", approver=appr)
        kit.call("click", {"x": 1, "y": 2})
        kit.call("click", {"x": 1, "y": 2})
        check("A10 单次消费", len(appr.requests) == 2
              and len(kit.kvm.clicks) == 2,
              f"requests={len(appr.requests)}")

        # A11 非交互：dangerous 拒绝，read/input 放行。
        os.environ["Q05_NONINTERACTIVE"] = "1"
        try:
            kit = make_kit(base, "a11")
            denied = kit.call("click", {"x": 1, "y": 1})
            moved = kit.call("move", {"x": 5, "y": 6})
            scrolled = kit.call("scroll", {"amount": 2})
            status = kit.call("status", {})
            check("A11 非交互放行 read/input",
                  denied.get("error") == "approval_denied"
                  and moved.get("ok") is True and scrolled.get("ok") is True
                  and status.get("ok") is True
                  and kit.kvm.moves == [(5, 6)] and kit.kvm.scrolls == [2],
                  f"denied={denied.get('reason')} moves={kit.kvm.moves}")
        finally:
            if old is None:
                os.environ.pop("Q05_NONINTERACTIVE", None)
            else:
                os.environ["Q05_NONINTERACTIVE"] = old

        # A12 审计落盘 + 脱敏 + 0600。
        appr = FakeApprover([P.Decision.APPROVE])
        kit = make_kit(base, "a12", approver=appr)
        kit.step = 7
        canary = "CANARY-hunter2"
        kit.call("type_text", {"text": canary, "interval": 0.01})
        audit_path = kit.audit.path
        raw = open(audit_path, encoding="utf-8").read()
        rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
        pre = next(r for r in rows if r["phase"] == "pre")
        post = next(r for r in rows if r["phase"] == "post")
        mode = stat.S_IMODE(os.stat(audit_path).st_mode)
        text_field = pre["args"]["text"]
        check("A12 审计脱敏与字段",
              len(rows) == 2 and pre["step"] == 7
              and pre["tool"] == "type_text" and pre["approval"] == "approved"
              and set(text_field) == {"len", "h"}
              and text_field["len"] == len(canary)
              and isinstance(text_field["h"], str) and len(text_field["h"]) == 8
              and len(pre["args_digest"]) == 16
              and post["call_id"] == pre["call_id"]
              and isinstance(post["duration_ms"], (int, float))
              and canary not in raw and mode == 0o600,
              f"rows={len(rows)} mode={oct(mode)} canary_in_log={canary in raw}")

        # 审批人也只能看到脱敏后的预览。
        preview = appr.requests[0].args_preview
        check("A12b 审批预览不含明文",
              isinstance(preview.get("text"), dict)
              and canary not in json.dumps(preview, ensure_ascii=False),
              str(preview))

        # A13 审计失败：dangerous 阻断，read 降级继续。
        bad_dir = os.path.join(base, "a13-bad")
        os.makedirs(bad_dir)
        kit = make_kit(base, "a13", approver=FakeApprover([P.Decision.APPROVE]),
                       audit=P.AuditLog(bad_dir))
        r = kit.call("click", {"x": 1, "y": 1})
        shot = kit.call("screenshot", {})
        check("A13 审计失败 fail-closed",
              r.get("error") == "audit_unavailable"
              and not kit.kvm.clicks
              and isinstance(shot, Shot) and os.path.exists(shot.path),
              f"click={r} shot={type(shot).__name__}")

        # A14 风险表完整 + 三档计数 + 未知等级被拒。
        counts = {risk: 0 for risk in P.Risk}
        for pol in P.POLICIES.values():
            counts[pol.risk] += 1
        bad_risk = catch(lambda: P.Risk("bogus"))
        check("A14 风险表完整",
              set(P.POLICIES) == spec_names
              and counts == {P.Risk.READ: 7, P.Risk.INPUT: 2,
                             P.Risk.DANGEROUS: 7}
              and isinstance(bad_risk, ValueError),
              f"counts={ {k.value: v for k, v in counts.items()} }")
        # A15 拒绝/超时/非交互也要落一条 pre 审计（无 post）。
        appr = FakeApprover([P.Decision.DENY])
        kit = make_kit(base, "a15a", approver=appr)
        canary = "CANARY-DENIED-SECRET"
        kit.call("type_text", {"text": canary})
        rows = audit_rows(kit.audit.path)
        raw = open(kit.audit.path, encoding="utf-8").read()
        check("A15a DENY 落 pre 审计",
              len(rows) == 1 and rows[0]["phase"] == "pre"
              and rows[0]["approval"] == "denied:denied"
              and not any(r["phase"] == "post" for r in rows)
              and canary not in raw,
              f"rows={len(rows)} approval={rows[0]['approval'] if rows else None}")

        appr = FakeApprover([P.Decision.TIMEOUT])
        kit = make_kit(base, "a15b", approver=appr)
        kit.call("click", {"x": 1, "y": 2})
        rows = audit_rows(kit.audit.path)
        check("A15b TIMEOUT 落 pre 审计",
              len(rows) == 1 and rows[0]["phase"] == "pre"
              and rows[0]["approval"] == "denied:timeout"
              and not any(r["phase"] == "post" for r in rows),
              f"rows={len(rows)} approval={rows[0]['approval'] if rows else None}")

        os.environ["Q05_NONINTERACTIVE"] = "1"
        try:
            kit = make_kit(base, "a15c")
            kit.call("click", {"x": 1, "y": 2})
            rows = audit_rows(kit.audit.path)
            check("A15c 非交互拒绝落 pre 审计",
                  len(rows) == 1 and rows[0]["phase"] == "pre"
                  and rows[0]["approval"] == "denied:non_interactive"
                  and not any(r["phase"] == "post" for r in rows),
                  f"rows={len(rows)} "
                  f"approval={rows[0]['approval'] if rows else None}")
        finally:
            if old is None:
                os.environ.pop("Q05_NONINTERACTIVE", None)
            else:
                os.environ["Q05_NONINTERACTIVE"] = old

        # A16 run_agent 的控制台输出必须脱敏。
        import contextlib
        import io

        import run_agent

        buf = io.StringIO()
        stdout_canary = "CANARY-STDOUT-LEAK"
        with contextlib.redirect_stdout(buf):
            run_agent._log_call(1, "type_text", {"text": stdout_canary})
        out = buf.getvalue()
        check("A16 控制台不泄露明文",
              stdout_canary not in out and "len" in out, out.strip())

    finally:
        shutil.rmtree(base, ignore_errors=True)

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败（共 {len(results)} 项）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
