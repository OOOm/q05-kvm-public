#!/bin/bash
cd "$(dirname "$0")/.." || exit 1
echo "等待 ISP 模式（最多 5 分钟）..."
for i in $(seq 1 150); do
  out=$(./tools/wchisp probe 2>&1)
  if echo "$out" | grep -qE "Found [1-9] USB"; then
    echo "✅ 检测到 ISP 设备，开始刷回原版固件"
    ./tools/wchisp flash firmware/KVM-Card-Mini-HIDpatch.hex 2>&1 | tail -12
    echo "---"
    echo "✅ 已刷回原版（鼠标恢复 10ms 轮询，但输入应该恢复正常）"
    exit 0
  fi
  sleep 2
done
echo "❌ 超时"
exit 1
