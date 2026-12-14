#!/bin/bash
cd "$(dirname "$0")/.." || exit 1
echo "等待板子进入 ISP 模式（最多 5 分钟）..."
for i in $(seq 1 150); do
  out=$(./tools/wchisp probe 2>&1)
  if echo "$out" | grep -qE "4348|55e0|Found [1-9] USB"; then
    echo "✅ 检测到 ISP 设备"
    echo "$out" | sed 's/^/    /'
    echo "开始刷写 firmware/KVM-Card-Mini-bInterval1ms.hex"
    echo "----------------------------------------"
    ./tools/wchisp flash firmware/KVM-Card-Mini-bInterval1ms.hex 2>&1
    rc=$?
    echo "----------------------------------------"
    if [ $rc -eq 0 ]; then
      echo "✅ 刷写成功"
    else
      echo "❌ 刷写失败，退出码 $rc"
    fi
    exit $rc
  fi
  sleep 2
done
echo "❌ 超时：5 分钟内没检测到 ISP 设备"
exit 1
