#!/usr/bin/env python3
"""真机验收工具（人工触发，**不进 CI**）。

默认 dry-run：只列出检查项，不访问任何设备。

    python3 tools/hw_accept.py                      # dry-run，仅列检查项
    python3 tools/hw_accept.py --list               # 同上（显式）
    python3 tools/hw_accept.py --check usb-device
    python3 tools/hw_accept.py --check all          # 全部只读项
    python3 tools/hw_accept.py --check input-move --allow-input

安全约定：
  * 只读项只枚举/读取，不向被控端发送输入；
  * 输入项必须显式 --allow-input，且执行前要求输入 yes 确认；
  * 不点窗口、不输入文本，除非将来新增并显式确认。

本脚本只使用标准库；需要访问 USB/摄像头/AVFoundation 的部分通过调用
q05-kvm/agent/.venv 里的项目代码或 macOS 自带命令完成。退出码：
0 = 全 PASS 或全 SKIP；1 = 有 FAIL；2 = 参数/环境错误。
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT = ROOT / "q05-kvm" / "agent"

# name: (kind, 说明)
CHECKS: dict[str, tuple[str, str]] = {
    "usb-device": ("只读", "枚举 Q0.5（VID:PID 413d:2107）"),
    "usb-speed": ("只读", "读取 USB 链路速度（未压缩 60fps 需要 USB3）"),
    "firmware-status": ("只读", "读 KVM 上报的键盘指示灯/MCU 状态"),
    "camera-frame": ("只读", "打开 KVM 摄像头抓一帧，报告分辨率"),
    "fps-readback": ("只读", "读取 AVFoundation activeVideoMinFrameDuration / fps"),
    "input-move": ("输入", "把鼠标移动到屏幕中心（会真的发送 USB 输入）"),
}
ORDER = ["usb-device", "usb-speed", "firmware-status", "camera-frame",
         "fps-readback", "input-move"]
INPUT_CHECKS = {name for name, (kind, _) in CHECKS.items() if kind == "输入"}


def _agent_python() -> Path | None:
    candidate = AGENT / ".venv" / "bin" / "python"
    return candidate if candidate.exists() else None


def _run(args: list[str], timeout: float = 60.0) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=str(AGENT), capture_output=True,
                          text=True, errors="replace", timeout=timeout)


def _no_device(text: str) -> bool:
    markers = ("没找到设备", "设备未打开", "接口被占用", "打不开摄像头",
               "没有发现", "设备无响应", "没有匹配")
    return any(marker in text for marker in markers)


def _usb_info() -> tuple[dict | None, str]:
    """用 macOS 自带的 system_profiler 找 413d:2107；不打开设备。"""
    if sys.platform != "darwin" or shutil.which("system_profiler") is None:
        return None, "需要 macOS 的 system_profiler"
    try:
        proc = subprocess.run(["system_profiler", "SPUSBDataType", "-json"],
                              capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"system_profiler 不可用: {type(exc).__name__}"
    if proc.returncode != 0:
        return None, "system_profiler 返回非 0"
    try:
        tree = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return None, "system_profiler 输出不是 JSON"

    def walk(node):
        if isinstance(node, dict):
            # 只看本节点的字段，不能把整棵子树序列化后匹配——否则父节点
            # （USB 总线）会因为子孙含 413d/2107 而被误认为设备。
            vendor = str(node.get("vendor_id", "")).lower().replace("0x", "")
            product = str(node.get("product_id", "")).lower().replace("0x", "")
            name = str(node.get("_name", "")).lower()
            if ((vendor == "413d" and product == "2107")
                    or "oray" in name or "q0.5" in name):
                return node
            for value in node.values():
                found = walk(value)
                if found is not None:
                    return found
        elif isinstance(node, list):
            for value in node:
                found = walk(value)
                if found is not None:
                    return found
        return None

    info = walk(tree)
    if info is None:
        return None, "没有发现 413d:2107（设备没插/没刷固件/不在主控口）"
    return info, ""


def _usb_label(info: dict) -> str:
    name = info.get("_name") or info.get("Product Name") or "413d:2107"
    return f"{name} (413d:2107)"


def _usb_speed(info: dict) -> str:
    for key in ("Speed", "Device Speed", "speed"):
        if key in info:
            return str(info[key])
    return ""


def check_usb_device() -> tuple[str, str]:
    info, reason = _usb_info()
    if info is None:
        return "SKIP", reason
    return "PASS", _usb_label(info)


def check_usb_speed() -> tuple[str, str]:
    info, reason = _usb_info()
    if info is None:
        return "SKIP", reason
    speed = _usb_speed(info)
    if not speed:
        return "SKIP", "设备没有报告链路速度"
    label = _usb_label(info)
    if "480" in speed:
        return "FAIL", f"{label} 跑在 USB2（{speed}），未压缩 60fps 不可用"
    if "5 Gb" in speed or "10 Gb" in speed or "20 Gb" in speed:
        return "PASS", f"{label} {speed}"
    return "SKIP", f"无法判定的速度: {speed}"


def check_firmware_status() -> tuple[str, str]:
    python = _agent_python()
    if python is None:
        return "SKIP", "没有 q05-kvm/agent/.venv，跳过项目代码检查"
    try:
        proc = _run([str(python), "-m", "q05kvm.cli", "status"])
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "FAIL", f"运行 q05kvm 失败: {type(exc).__name__}"
    text = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        return ("SKIP", "没有可用设备") if _no_device(text) else (
            "FAIL", text.strip()[:200] or f"exit={proc.returncode}")
    if "设备无响应" in text or not text.strip():
        return "SKIP", "设备没有上报状态（可能没插 KVM）"
    try:
        value = ast.literal_eval(text.strip().splitlines()[-1])
    except (ValueError, SyntaxError):
        return "FAIL", f"上报格式无法解析: {text.strip()[:160]}"
    return "PASS", f"固件上报: {value}"


def check_camera_frame() -> tuple[str, str]:
    info, reason = _usb_info()
    if info is None:
        return "SKIP", f"没有 KVM 设备（{reason}）"
    python = _agent_python()
    if python is None:
        return "SKIP", "没有 q05-kvm/agent/.venv，跳过摄像头检查"
    fd, path = tempfile.mkstemp(prefix="q05-hw-", suffix=".png")
    os.close(fd)
    try:
        try:
            proc = _run([str(python), "-m", "q05kvm.cli", "shot", path])
        except (OSError, subprocess.TimeoutExpired) as exc:
            return "FAIL", f"运行摄像头失败: {type(exc).__name__}"
        text = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0 or not os.path.getsize(path):
            return ("SKIP", "没有可用摄像头") if _no_device(text) else (
                "FAIL", text.strip()[:200] or f"exit={proc.returncode}")
        detail = next((line.strip() for line in text.splitlines()
                       if "实际分辨率" in line), "已抓到一帧")
        return "PASS", detail
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def check_fps_readback() -> tuple[str, str]:
    info, reason = _usb_info()
    if info is None:
        return "SKIP", f"没有 KVM 设备（{reason}）"
    python = _agent_python()
    if python is None:
        return "SKIP", "没有 q05-kvm/agent/.venv，跳过 AVFoundation 检查"
    code = ("import json\n"
            "from q05kvm import video\n"
            "print(json.dumps(video.active_format(), ensure_ascii=False))\n")
    try:
        proc = _run([str(python), "-c", code])
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "FAIL", f"运行 AVFoundation 检查失败: {type(exc).__name__}"
    text = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        return ("SKIP", "AVFoundation 没有可用格式") if _no_device(text) else (
            "FAIL", text.strip()[:200] or f"exit={proc.returncode}")
    lines = [line for line in text.splitlines() if line.strip()]
    try:
        data = json.loads(lines[-1]) if lines else None
    except json.JSONDecodeError:
        return "FAIL", f"回读输出不是 JSON: {lines[-1][:120] if lines else ''}"
    if not data:
        return "SKIP", "active_format() 返回空（没有采集设备）"
    fps = data.get("fps_now") or 0
    detail = (f"{data.get('width')}x{data.get('height')} "
              f"{data.get('format')} {fps}fps "
              f"range={data.get('min_fps')}~{data.get('max_fps')}")
    return "PASS", detail


def check_input_move() -> tuple[str, str]:
    info, reason = _usb_info()
    if info is None:
        return "SKIP", f"没有 KVM 设备（{reason}）"
    python = _agent_python()
    if python is None:
        return "SKIP", "没有 q05-kvm/agent/.venv，跳过输入检查"
    print("⚠ 将对被控端发送真实输入：把鼠标移动到屏幕中心 (960,540)。")
    print("  这会改变被控端指针位置，可能触发悬停效果。")
    try:
        answer = input("输入 yes 继续：").strip().lower()
    except EOFError:
        return "SKIP", "没有确认（EOF）"
    if answer != "yes":
        return "SKIP", "没有确认，未发送输入"
    code = ("from q05kvm import KVM\n"
            "k = KVM()\n"
            "try:\n"
            "    k.open()\n"
            "    k.move(960, 540)\n"
            "finally:\n"
            "    k.close()\n")
    try:
        proc = _run([str(python), "-c", code])
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "FAIL", f"运行输入检查失败: {type(exc).__name__}"
    text = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        return ("SKIP", "没有可用设备") if _no_device(text) else (
            "FAIL", text.strip()[:200] or f"exit={proc.returncode}")
    return "PASS", "鼠标已移动到 (960,540)"


CHECK_FUNCS = {
    "usb-device": check_usb_device,
    "usb-speed": check_usb_speed,
    "firmware-status": check_firmware_status,
    "camera-frame": check_camera_frame,
    "fps-readback": check_fps_readback,
    "input-move": check_input_move,
}


def print_checks() -> None:
    for name in ORDER:
        kind, desc = CHECKS[name]
        print(f"  {name:<16} [{kind}] {desc}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Q05 真机验收（人工触发，不进 CI）")
    ap.add_argument("--list", action="store_true", help="列出检查项")
    ap.add_argument("--check", default=None,
                    help="跑单项，或 all（只读项）")
    ap.add_argument("--allow-input", action="store_true",
                    help="允许执行会向被控端发送真实输入的检查")
    args = ap.parse_args()

    if args.list or not args.check:
        print("真机验收检查项（当前 dry-run，不会访问设备）：")
        print_checks()
        if not args.check:
            print("\n用法：--check <name> 跑单项；--check all 跑全部只读项；"
                  "输入项需 --allow-input。")
        return 0

    if args.check == "all":
        selected = [name for name in ORDER if name not in INPUT_CHECKS]
    elif args.check in CHECK_FUNCS:
        selected = [args.check]
    else:
        print(f"错误：未知检查 {args.check!r}", file=sys.stderr)
        return 2

    if any(name in INPUT_CHECKS for name in selected) and not args.allow_input:
        print("错误：输入检查必须显式 --allow-input", file=sys.stderr)
        return 2

    counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}
    for name in selected:
        kind, desc = CHECKS[name]
        print(f"\n[{name}] {desc}")
        try:
            status, detail = CHECK_FUNCS[name]()
        except Exception as exc:  # 单项异常不拖垮整轮
            status, detail = "FAIL", f"{type(exc).__name__}: {exc}"
        counts[status] += 1
        print(f"  {status}" + (f"  {detail}" if detail else ""))

    print(f"\nPASS {counts['PASS']} / FAIL {counts['FAIL']} / "
          f"SKIP {counts['SKIP']}")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
