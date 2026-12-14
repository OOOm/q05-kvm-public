#!/usr/bin/env bash
# 兼容旧习惯：./start.sh [模式] 等同 ./kvm [模式]
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/kvm" "$@"
