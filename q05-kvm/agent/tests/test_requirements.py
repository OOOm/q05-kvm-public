#!/usr/bin/env python3
"""依赖声明一致性（#5 / Q05-5-D1）。

不联网、不需要硬件：
  1. 扫 q05-kvm/agent 下的 .py（跳过 .venv/attic/node_modules），收集第三方 import；
  2. 断言每个 import 都映射到 requirements.txt 里的直接依赖；
  3. 断言 requirements.txt 的每个直接依赖都钉在 requirements.lock.txt 里；
  4. 跑 avf / qrcode 两条运行时 smoke。

    python tests/test_requirements.py
"""

from __future__ import annotations

import ast
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
AGENT = os.path.dirname(HERE)
SKIP_DIRS = {".venv", "attic", "node_modules", "__pycache__"}

# 模块 -> 发行包（都必须在 requirements.txt 里直接声明）。
MODULE_TO_DIST = {
    "usb": "pyusb",
    "libusb_package": "libusb-package",
    "cv2": "opencv-python",
    "numpy": "numpy",
    "PIL": "pillow",
    "qrcode": "qrcode",
    "objc": "pyobjc-core",
    "Foundation": "pyobjc-framework-Cocoa",
    "Quartz": "pyobjc-framework-Quartz",
    "Vision": "pyobjc-framework-Vision",
    "AVFoundation": "pyobjc-framework-AVFoundation",
    "CoreMedia": "pyobjc-framework-CoreMedia",
    "dispatch": "pyobjc-framework-libdispatch",
}

# doctor.py 的 _deps() 用 __import__(name) 做运行时探测，纯 AST 看不到这些字符串。
# 这里显式登记，新增字符串导入必须同步加进来。
STRING_IMPORT_WHITELIST = {
    "usb.core": "pyusb",
    "cv2": "opencv-python",
    "numpy": "numpy",
    "Vision": "pyobjc-framework-Vision",
    "AVFoundation": "pyobjc-framework-AVFoundation",
    "CoreMedia": "pyobjc-framework-CoreMedia",
    "PIL": "pillow",
    "qrcode": "qrcode",
}

# lock 里允许存在、但不在 requirements.txt 里的传递依赖。
LOCK_ONLY = {
    "pyobjc-framework-CoreAudio",   # AVFoundation 依赖
    "pyobjc-framework-CoreML",      # Vision 依赖
    "importlib-resources",         # libusb-package 依赖
}

results: list[bool] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_requirements(path: str) -> dict[str, str]:
    """返回 {规范化包名: 原始行}；忽略注释、空行和 -r/-c 之类的选项。"""
    out: dict[str, str] = {}
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.split("#", 1)[0].strip()
            if not line or line.startswith("-"):
                continue
            name = re.split(r"[<>=!~\[; ]", line, maxsplit=1)[0]
            out[norm(name)] = line
    return out


def source_files() -> list[str]:
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(AGENT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in sorted(filenames):
            if fn.endswith(".py"):
                files.append(os.path.join(dirpath, fn))
    return files


def imported_modules(path: str) -> set[str]:
    """ast.walk 覆盖函数体 / try 块里的 import；相对 import 不算第三方。"""
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                mods.add(node.module.split(".")[0])
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
              and node.func.id == "__import__" and node.args
              and isinstance(node.args[0], ast.Constant)
              and isinstance(node.args[0].value, str)):
            mods.add(node.args[0].value.split(".")[0])
    return mods


def doctor_probe_modules(path: str) -> set[str]:
    """从 doctor._deps() 的 [("模块", "标签"), ...] 字面量里取字符串探测名单。"""
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef) and fn.name == "_deps":
            for node in ast.walk(fn):
                if isinstance(node, ast.For) and isinstance(node.iter, ast.List):
                    mods: set[str] = set()
                    for elt in node.iter.elts:
                        try:
                            pair = ast.literal_eval(elt)
                        except (ValueError, TypeError):
                            continue
                        if (isinstance(pair, tuple) and len(pair) == 2
                                and isinstance(pair[0], str)):
                            mods.add(pair[0])
                    if mods:
                        return mods
    return set()


def main() -> int:
    print("依赖声明一致性")

    req_path = os.path.join(AGENT, "requirements.txt")
    lock_path = os.path.join(AGENT, "requirements.lock.txt")
    reqs = parse_requirements(req_path)
    lock = parse_requirements(lock_path)
    print(f"  requirements.txt: {len(reqs)} 个直接依赖；"
          f"requirements.lock.txt: {len(lock)} 行")

    files = source_files()
    local = {"q05kvm"} | {os.path.splitext(os.path.basename(f))[0] for f in files}
    third_party: set[str] = set()
    for f in files:
        third_party |= imported_modules(f)
    third_party -= local
    third_party -= set(sys.stdlib_module_names)

    unknown = sorted(third_party - set(MODULE_TO_DIST))
    check("所有第三方 import 都已登记映射", not unknown, str(unknown))

    declared = {norm(d) for d in MODULE_TO_DIST.values()}
    found = {norm(MODULE_TO_DIST[m]) for m in third_party if m in MODULE_TO_DIST}
    check("第三方 import 全部在 requirements.txt 里", found <= set(reqs),
          str(sorted(found - set(reqs))))
    check("requirements.txt 没有多余的直接依赖", set(reqs) <= declared,
          str(sorted(set(reqs) - declared)))
    check("requirements.txt 恰好 13 个直接依赖", len(reqs) == 13,
          f"{len(reqs)}: {sorted(set(reqs) - declared)}")

    # doctor.py 的 _deps() 用 __import__(name)，AST 看不到字符串；直接解析它的
    # 探测名单，要求与白名单一致，且每个模块都能落到直接依赖上。
    probes = doctor_probe_modules(os.path.join(AGENT, "q05kvm", "doctor.py"))
    check("doctor 的 __import__ 探测名单与白名单一致",
          probes == set(STRING_IMPORT_WHITELIST),
          f"实现: {sorted(probes)} 白名单: {sorted(STRING_IMPORT_WHITELIST)}")
    probe_dists = {norm(MODULE_TO_DIST[m.split(".")[0]])
                   for m in probes if m.split(".")[0] in MODULE_TO_DIST}
    bad_probes = sorted(m for m in probes if m.split(".")[0] not in MODULE_TO_DIST)
    check("doctor 探测的模块都能映射到直接依赖",
          not bad_probes and probe_dists <= set(reqs),
          f"未映射: {bad_probes} 缺声明: {sorted(probe_dists - set(reqs))}")

    check("lock 覆盖 requirements.txt 的每个直接依赖", set(reqs) <= set(lock),
          str(sorted(set(reqs) - set(lock))))
    expected_lock = set(reqs) | {norm(n) for n in LOCK_ONLY}
    check("lock 是 requirements + 传递依赖的闭包（16 行）",
          set(lock) == expected_lock,
          f"多: {sorted(set(lock) - expected_lock)} 少: {sorted(expected_lock - set(lock))}")
    check("lock 不含已清理的 orphan hidapi", "hidapi" not in lock)

    # ---------- 运行时 smoke ----------
    check("Python >= 3.12（lock 里 numpy 的下限）",
          sys.version_info >= (3, 12), sys.version.split()[0])

    sys.path.insert(0, AGENT)
    from q05kvm import avf, qrxfer

    if sys.platform == "darwin":
        check("q05kvm.avf 可用（AVFoundation/CoreMedia/objc/dispatch）",
              avf.AVAILABLE, f"AVAILABLE={avf.AVAILABLE}")
    else:
        print("  skip q05kvm.avf（非 darwin，平台不支持 native 采集）")

    img = qrxfer.render_frame(["Q5M00001"], size=(320, 180), grid=2)
    check("qrxfer 能生成二维码画面（qrcode + Pillow）",
          img.shape == (180, 320) and img.dtype.name == "uint8"
          and int(img.min()) < int(img.max()),
          f"shape={img.shape} dtype={img.dtype}")

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败（共 {len(results)} 项）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
