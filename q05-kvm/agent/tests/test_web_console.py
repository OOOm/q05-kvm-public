#!/usr/bin/env python3
"""控制台前端的契约测试（issue #29）：截图按钮 + 内联 JS 门禁。

不 import q05kvm.web——那条路会把 cv2/numpy 拉进来，本文件只读 HTML 文本，
所以在任何离线环境都能跑。断言全部落在「截图段」切片内：段落标记一旦丢失，
切片检查会直接 FAIL，而不是退化成"全文件里能搜到就算过"。

node 缺失时语法检查按 `test_docs_links.py` 的既有约定跳过并说明，不算失败。

    python tests/test_web_console.py
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
AGENT = os.path.dirname(HERE)
HTML_PATH = os.path.join(AGENT, "q05kvm", "web_console.html")

SHOT_MARK = "// ---------- 截图 ----------"
START_MARK = "// ---------- 启动 ----------"

results: list[bool] = []


def check(name: str, cond, detail: str = "") -> None:
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


def between(text: str, start: str, end: str):
    """取 start 之后、end 之前的切片；任一标记缺失返回 None。"""
    i = text.find(start)
    if i < 0:
        return None
    j = text.find(end, i + len(start))
    if j < 0:
        return None
    return text[i:j]


def strip_js_comments(src: str) -> str:
    """剥掉 // 行注释与 /* */ 块注释，注释里提到禁用标识符不算违规。"""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def main() -> int:
    print("控制台前端契约（截图）")

    if not os.path.exists(HTML_PATH):
        check("web_console.html 存在", False, HTML_PATH)
        print()
        print(f"❌ {results.count(False)} 项失败（共 {len(results)} 项）")
        return 1

    html = open(HTML_PATH, encoding="utf-8").read()
    raw_script = between(html, "<script>", "</script>")
    script = raw_script[len("<script>"):] if raw_script is not None else None
    check("内联脚本可切片", script is not None, HTML_PATH)
    script = script or ""

    # ---- T5：内联 JS 能过 node --check ----
    node = shutil.which("node")
    if node is None:
        check("内联 JS 语法（node 缺失时跳过）", True, "node not found, 跳过语法检查")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            js_path = os.path.join(tmp, "console.js")
            with open(js_path, "w", encoding="utf-8") as fh:
                fh.write(script)
            proc = subprocess.run([node, "--check", js_path],
                                  capture_output=True, text=True, timeout=120)
        check("内联 JS 通过 node --check", proc.returncode == 0,
              (proc.stderr or "").strip()[:200])

    # ---- T6：DOM 放置与标签 ----
    bar = between(html, '<div id="bar">', "</div>")
    panel = between(html, '<div id="panel">', "</div>")
    in_bar = bool(bar) and 'id="shot"' in bar
    in_panel = bool(panel) and 'id="shot"' in panel
    check("#shot 在 #bar 内、不在 #panel 内", in_bar and not in_panel,
          f"bar={in_bar} panel={in_panel}")
    order_ok = False
    if bar:
        try:
            order_ok = (bar.index('id="ver"') < bar.index('id="shot"')
                        < bar.index('id="btnFocus"'))
        except ValueError:
            order_ok = False
    check("#ver < #shot < #btnFocus", order_ok)
    shot_tag = '<button id="shot" type="button" title="复制采集框当前帧（源分辨率无损 PNG）">截图</button>'
    check("#shot 标签属性与文案逐字一致", bool(bar) and shot_tag in bar,
          shot_tag if bar else "缺 #bar")

    # ---- 截图段切片（T7–T17 都只在这里断言）----
    seg = between(script, SHOT_MARK, START_MARK)
    seg_ok = seg is not None and seg.strip() != ""
    check("截图段可切片（标记完整且非空）", seg_ok,
          "" if seg_ok else f"缺少 {SHOT_MARK!r} 或 {START_MARK!r}")
    seg = seg if seg is not None else ""
    code = strip_js_comments(seg)

    # T7：取图 URL 与缓存策略
    check("截图段用 /frame.jpg?fmt=png&w=0&t= + Date.now()",
          "/frame.jpg?fmt=png&w=0&t=" in seg and "Date.now()" in seg)
    check("截图段带 cache no-store",
          re.search(r"""cache:\s*['"]no-store['"]""", seg) is not None)

    # T8：不能悄悄改变服务端编码参数
    check("截图段不传 &q= 或 sharp",
          not re.search(r"&q=", code) and "sharp" not in code)

    # T9：剪贴板形态
    check("截图段用 new ClipboardItem + navigator.clipboard.write + 'image/png'",
          "new ClipboardItem" in seg and "navigator.clipboard.write" in seg
          and "'image/png'" in seg)
    check("处理器不是 async function shotCurrentFrame",
          "async function shotCurrentFrame" not in script)

    # T10：IHDR（含空/短 body 守卫：编码失败回 200 + 空 body 时文案是「不是 PNG」）
    check("截图段从 IHDR 读宽高（getUint32(16/20)、slice(0, 24)）",
          "getUint32(16)" in seg and "getUint32(20)" in seg
          and "slice(0, 24)" in seg and seg_ok
          and re.search(r"byteLength\s*<\s*24", code) is not None
          and "不是 PNG" in code)

    # T11：四类 #log 文案（断言在剥注释后的代码上，避免注释里的字样造成假阴性）
    check("截图段四类文案齐全",
          all(t in code for t in ("已复制 ", "×", " PNG", "画面无信号",
                                  "剪贴板不可用，已下载 PNG", "截图失败：")))

    # T12：下载回退（同样断言在剥注释后的代码上）
    check("截图段有下载回退（文件名 / revoke 延迟）",
          all(t in code for t in ("createObjectURL", "revokeObjectURL", ".download",
                                  "q05-shot-", "setTimeout")))

    # T13：防连点与焦点
    check("截图段有 shotBusy/disabled/finally/blur()",
          "shotBusy" in seg and re.search(r"disabled\s*=\s*true", seg) is not None
          and "finally" in seg and ".blur()" in seg)
    check("CSS 有 button:disabled", "button:disabled" in html)

    # T13b：按钮点击必须真的接到处理器上（接线丢了按钮就是死的）
    check("#shot 点击接到 shotCurrentFrame",
          seg_ok and re.search(
              r"""addEventListener\(\s*['"]click['"]\s*,\s*shotCurrentFrame\s*\)""",
              code) is not None)

    # T14：模式无关（剥注释后再断言）
    bad_modes = [t for t in ("rawMode", "jpegQ", "gcanvas", "fsrOn", "applyFit")
                 if t in code]
    if re.search(r"\bimg\b", code):
        bad_modes.append("img")
    check("截图段不引用显示通道状态（原始/FSR/JPEG）", seg_ok and not bad_modes,
          str(bad_modes))

    # T15：禁止前端重编码
    bad_enc = [t for t in ("toDataURL", "toBlob", "drawImage", "canvas") if t in code]
    check("截图段不重编码（无 canvas/toBlob/toDataURL）", seg_ok and not bad_enc,
          str(bad_enc))

    # T16：无前端依赖
    check("页面只有一个内联 <script>，无外链/依赖",
          html.count("<script") == 1 and "<script src" not in html
          and "import(" not in script and "require(" not in script)

    # T17：401 / 无信号口径
    check("截图段 401 走 reloadForAuth()",
          "reloadForAuth()" in seg and "401" in seg)
    check("poll() 记录 no_signal，lastNoSignal 声明与使用齐全",
          script.count("lastNoSignal") >= 2 and "no_signal" in script,
          f"lastNoSignal×{script.count('lastNoSignal')}")

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败（共 {len(results)} 项）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
