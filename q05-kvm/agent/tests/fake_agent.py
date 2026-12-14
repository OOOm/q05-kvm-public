#!/usr/bin/env python3
"""测试用的假 CLI agent：把收到的 prompt 原样回显，方便验证 ASK 的透传与引号处理。"""
import sys

prompt = sys.argv[1] if len(sys.argv) > 1 else ""
print("AGENT ANSWER")
print(f"echo: {prompt}")
print(f"chars: {len(prompt)}")
