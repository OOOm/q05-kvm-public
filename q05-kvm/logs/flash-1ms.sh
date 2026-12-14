#!/bin/bash
cd "$(dirname "$0")/.." || exit 1
echo "等待 ISP 模式（5 分钟内）..."
for i in $(seq 1 150); do
  if ./tools/wchisp probe 2>&1 | grep -qE "Found [1-9] USB"; then
    echo "✅ 检测到 ISP 设备，刷入 1ms 补丁固件"
    ./tools/wchisp flash firmware/KVM-Card-Mini-bInterval1ms.hex 2>&1 | tail -10
    echo "---"
    echo "自动重启服务（启动时会先断开再接入 USB 口，强制 Windows 重新枚举）"
    osascript -e "tell application \"Terminal\" to do script \"cd $(pwd) && ./kvm max\"" >/dev/null 2>&1
    exit 0
  fi
  sleep 2
done
echo "❌ 超时"
exit 1
