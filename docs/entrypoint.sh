#!/bin/sh
# Clash 容器启动脚本（全功能容器化，不依赖宿主机任何脚本/cron/iptables）
# 1) 投放配置  2) 启动 clash 主进程  3) 容器内健康巡检（30s 一次，连续 3 次异常则重启自身）
# 说明：镜像内无 iptables，因此 DNS 直接监听 53，不再需要宿主机 53->1053 重定向

set -u

mkdir -p /root/.config/clash
cp /app/config/config.yaml /root/.config/clash/config.yaml

LOG_DIR=/app/config/logs
mkdir -p "$LOG_DIR"
HEALTH_LOG="$LOG_DIR/clash-health.log"

# clash 主进程转后台，便于巡检进程守护
/usr/local/bin/clash -d /root/.config/clash -ext-ui dashboard &
CLASH_PID=$!

monitor() {
  fail=0
  while true; do
    sleep 30
    api=0
    dns=0
    curl -s --connect-timeout 3 http://127.0.0.1:9090/ >/dev/null 2>&1 && api=1
    nslookup www.gstatic.com 127.0.0.1 >/dev/null 2>&1 && dns=1
    ts=$(date '+%Y-%m-%d %H:%M:%S')

    if [ "$api" -eq 1 ] || [ "$dns" -eq 1 ]; then
      fail=0
      echo "[$ts] OK api=$api dns=$dns" >> "$HEALTH_LOG"
    else
      fail=$((fail + 1))
      echo "[$ts] UNHEALTHY api=$api dns=$dns ($fail/3)" >> "$HEALTH_LOG"
      if [ "$fail" -ge 3 ]; then
        echo "[$ts] *** restart clash (container restart policy will revive it) ***" >> "$HEALTH_LOG"
        kill -TERM "$CLASH_PID" 2>/dev/null
        exit 0
      fi
    fi

    # 日志自限 1MB，超限保留末尾 200KB
    size=$(wc -c < "$HEALTH_LOG" 2>/dev/null || echo 0)
    if [ "$size" -gt 1048576 ]; then
      tail -c 200000 "$HEALTH_LOG" > "$HEALTH_LOG.tmp" 2>/dev/null && mv "$HEALTH_LOG.tmp" "$HEALTH_LOG"
    fi
  done
}

monitor &

wait "$CLASH_PID"
