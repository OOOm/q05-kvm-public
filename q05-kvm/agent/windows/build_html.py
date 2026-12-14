#!/usr/bin/env python3
"""把 qrcode-generator + q5proto.js 打进一个自包含 HTML。

为什么这么做：目标机不能装 exe。一个 .html 文件双击就能开，
零安装、零依赖、零网络——这是当前约束下唯一能用的渲染方案。
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
tpl = (HERE / "render_qr.template.html").read_text(encoding="utf-8")
lib = (HERE / "node_modules/qrcode-generator/dist/qrcode.js").read_text(encoding="utf-8")
proto = (HERE / "q5proto.js").read_text(encoding="utf-8")

out = tpl.replace("/*__QRCODE_LIB__*/", lib).replace("/*__Q5PROTO__*/", proto)
dest = HERE / "render_qr.html"
dest.write_text(out, encoding="utf-8")
print(f"已生成 {dest.name}  ({len(out) / 1024:.0f} KB)")
