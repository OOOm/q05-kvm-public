#!/usr/bin/env python3
"""跨语言契约测试：JS 渲染端 vs Python 解码端。

两件事必须一致，否则整条光学链路会静默失效：
  1. 协议载荷逐字节相同（crc32 / base64 / sha256 / 补零格式）
  2. JS 用 qrcode-generator 画出来的码，Python 的 cv2 解得出
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from q05kvm import qrxfer  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
WIN = os.path.join(os.path.dirname(HERE), "windows")
results: list[bool] = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if detail else ""))
    results.append(bool(cond))


def node(script: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(["node", script, *args], cwd=WIN,
                          capture_output=True, text=True, timeout=120)


def main() -> int:
    tmp = tempfile.mkdtemp()
    rnd = random.Random(99)

    print("协议一致性（JS <-> Python）")
    for size in (0, 1, 399, 400, 401, 1000, 3201):
        data = bytes(rnd.getrandbits(8) for _ in range(size))
        path = os.path.join(tmp, f"f{size}.bin")
        with open(path, "wb") as fh:
            fh.write(data)

        js = node("-e", [])
        js = subprocess.run(
            ["node", "-e", f"""
const Q5 = require('./q5proto.js');
const fs = require('fs');
Q5.buildAll(new Uint8Array(fs.readFileSync({json.dumps(path)}))).then(r => {{
  console.log(JSON.stringify({{count: r.count, manifest: r.manifest, data: r.data}}));
}});
"""], cwd=WIN, capture_output=True, text=True, timeout=120)
        if js.returncode != 0:
            check(f"{size}B JS 执行", False, js.stderr[:120])
            continue
        got = json.loads(js.stdout)

        py_manifest, py_data = qrxfer.plan_frames(data, chunk=qrxfer.CHUNK)
        check(f"{size}B 块数一致", got["count"] == len(py_data),
              f'{got["count"]} vs {len(py_data)}')
        check(f"{size}B 清单一致", got["manifest"] == py_manifest,
              f'{got["manifest"][:20]} vs {py_manifest[:20]}')
        check(f"{size}B 数据块一致", got["data"] == py_data,
              "首块不同" if (got["data"] or [""])[0] != (py_data or [""])[0] else "")

    print("\nJS 渲染 -> Python 解码")
    payloads = [qrxfer.build_data(i, bytes([i + 7]) * 400) for i in range(4)]
    png = os.path.join(tmp, "frame.png")
    r = node("render_frame.js", [png, *payloads])
    check("JS 渲染成功", r.returncode == 0, r.stderr[:100])
    check("PNG 已生成", os.path.exists(png))

    if os.path.exists(png):
        import cv2
        img = cv2.imread(png, cv2.IMREAD_GRAYSCALE)
        entries = qrxfer.decode_frame(img)
        check("Python 解出 4 个块", len(entries) == 4, f"{len(entries)} 个")
        idxs = sorted(e["idx"] for e in entries if e["kind"] == "data")
        check("序号完整 0..3", idxs == [0, 1, 2, 3], str(idxs))

        # 再加一层：模拟采集退化后仍要能解
        degraded = qrxfer.simulate_capture(cv2.cvtColor(img, cv2.COLOR_GRAY2BGR), quality=75)
        got = qrxfer.decode_frame(degraded)
        check("退化后仍能解", len(got) >= 3, f"{len(got)} 个")

    print()
    if all(results):
        print(f"✅ 全部通过（{len(results)} 项）")
        return 0
    print(f"❌ {results.count(False)} 项失败")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
